"""Handle-based operations for bounded writes in a dedicated Windows directory."""
from contextlib import contextmanager
import ctypes
import ntpath
from pathlib import PureWindowsPath
import re

from scripts.windows_inventory import volume_identity

READ = 0x80000000
WRITE = 0x40000000
DELETE = 0x00010000
SHARE_READ = 0x0001
CREATE_NEW = 1
OPEN_EXISTING = 3
DIRECTORY = 0x0010
REPARSE_POINT = 0x0400
OPEN_REPARSE_POINT = 0x00200000
BACKUP_SEMANTICS = 0x02000000
DELETE_ON_CLOSE = 0x04000000
WRITE_THROUGH = 0x80000000


class StorageRejected(ValueError):
    """The requested operation cannot satisfy the storage containment policy."""


def directory_path(value):
    text = str(value)
    if not re.match(r"^[a-zA-Z]:[\\/]", text) or text.startswith("\\\\"):
        raise StorageRejected("An absolute local drive directory is required.")
    parts = re.split(r"[\\/]", text[3:])
    if any(part in (".", "..") or re.search(r'[<>:"|?*\x00-\x1f]', part) or part.endswith((" ", ".")) for part in parts):
        raise StorageRejected("Directory traversal, streams and ambiguous names are rejected.")
    reserved = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    reserved.update(f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10))
    if any(part.split(".")[0].upper() in reserved for part in parts):
        raise StorageRejected("Windows device names are rejected.")
    path = PureWindowsPath(text)
    if len(path.parts) < 2:
        raise StorageRejected("Choose a dedicated directory below the drive root.")
    return str(path)


class FileInfo(ctypes.Structure):
    _fields_ = [("attributes", ctypes.c_uint32),
                ("created", ctypes.c_uint32 * 2), ("accessed", ctypes.c_uint32 * 2),
                ("written", ctypes.c_uint32 * 2), ("volume_serial", ctypes.c_uint32),
                ("size_high", ctypes.c_uint32), ("size_low", ctypes.c_uint32),
                ("links", ctypes.c_uint32), ("index_high", ctypes.c_uint32), ("index_low", ctypes.c_uint32)]


class WindowsStorage:
    def __init__(self):
        from ctypes import wintypes

        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.api.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                         wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        self.api.CreateFileW.restype = wintypes.HANDLE
        self.api.CloseHandle.argtypes = [wintypes.HANDLE]
        self.api.CloseHandle.restype = wintypes.BOOL
        self.api.GetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.POINTER(FileInfo)]
        self.api.GetFileInformationByHandle.restype = wintypes.BOOL
        self.api.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
        self.api.GetFinalPathNameByHandleW.restype = wintypes.DWORD
        self.api.CreateDirectoryW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p]
        self.api.CreateDirectoryW.restype = wintypes.BOOL
        for name in ("ReadFile", "WriteFile"):
            function = getattr(self.api, name)
            function.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                 ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
            function.restype = wintypes.BOOL
        self.api.FlushFileBuffers.argtypes = [wintypes.HANDLE]
        self.api.FlushFileBuffers.restype = wintypes.BOOL
        self.api.SetFilePointerEx.argtypes = [wintypes.HANDLE, ctypes.c_longlong,
                                             ctypes.POINTER(ctypes.c_longlong), wintypes.DWORD]
        self.api.SetFilePointerEx.restype = wintypes.BOOL
        self.api.GetFileSizeEx.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_longlong)]
        self.api.GetFileSizeEx.restype = wintypes.BOOL
        self.api.GetDiskFreeSpaceExW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_ulonglong),
                                                ctypes.POINTER(ctypes.c_ulonglong), ctypes.POINTER(ctypes.c_ulonglong)]
        self.api.GetDiskFreeSpaceExW.restype = wintypes.BOOL
        self.api.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
        self.api.GetDriveTypeW.restype = wintypes.UINT
        self.api.GetVolumeNameForVolumeMountPointW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
        self.api.GetVolumeNameForVolumeMountPointW.restype = wintypes.BOOL
        self.api.SetErrorMode.argtypes = [wintypes.UINT]
        self.api.SetErrorMode.restype = wintypes.UINT
        self.api.SetErrorMode(0x0001 | 0x8000)

    @staticmethod
    def require(success):
        if not success:
            raise ctypes.WinError(ctypes.get_last_error())

    def open(self, path, access, sharing, creation, flags):
        handle = self.api.CreateFileW(path, access, sharing, None, creation, flags, None)
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        return handle

    def close(self, handle):
        self.require(self.api.CloseHandle(handle))

    def verify_handle(self, handle, path, *, directory):
        # FileAttributeTagInfo fails on FAT32. We only need attributes, not the tag;
        # read them from the same pinned handle using the FAT-compatible API.
        attributes = FileInfo()
        self.require(self.api.GetFileInformationByHandle(handle, ctypes.byref(attributes)))
        if attributes.attributes & REPARSE_POINT or bool(attributes.attributes & DIRECTORY) != directory:
            raise StorageRejected("Reparse points and unexpected file types are rejected.")
        final_path = ctypes.create_unicode_buffer(32768)
        length = self.api.GetFinalPathNameByHandleW(handle, final_path, len(final_path), 0)
        if not length or length >= len(final_path):
            raise StorageRejected("The opened directory identity could not be verified.")
        actual = final_path.value
        if actual.startswith("\\\\?\\"):
            actual = actual[4:]
        if ntpath.normcase(ntpath.normpath(actual)) != ntpath.normcase(ntpath.normpath(path)):
            raise StorageRejected("Redirected filesystem paths are rejected.")

    @contextmanager
    def pinned_directory(self, directory, *, create=False):
        path = PureWindowsPath(directory_path(directory))
        if self.api.GetDriveTypeW(path.anchor) not in (2, 3):
            raise StorageRejected("Use a fixed or removable local volume.")
        handles = []
        try:
            current = PureWindowsPath(path.anchor)
            prefixes = [str(current)]
            for part in path.parts[1:]:
                current /= part
                prefixes.append(str(current))
            for index, prefix in enumerate(prefixes):
                if create and index == len(prefixes) - 1:
                    self.require(self.api.CreateDirectoryW(prefix, None))
                # Deny write/delete handles that could reparse, rename or replace an ancestor.
                handle = self.open(prefix, READ, SHARE_READ, OPEN_EXISTING,
                                   BACKUP_SEMANTICS | OPEN_REPARSE_POINT)
                handles.append(handle)
                self.verify_handle(handle, prefix, directory=True)
            yield str(path)
        finally:
            for handle in reversed(handles):
                self.close(handle)

    @contextmanager
    def file(self, path, *, create=False, temporary=False, closed=None):
        access = READ | WRITE | DELETE if create else READ
        flags = OPEN_REPARSE_POINT
        if create:
            flags |= WRITE_THROUGH
        if temporary:
            flags |= DELETE_ON_CLOSE
        handle = self.open(path, access, 0 if create else SHARE_READ, CREATE_NEW if create else OPEN_EXISTING, flags)
        try:
            self.verify_handle(handle, path, directory=False)
            yield handle
        finally:
            # Temporary files are removed by Windows through this owned handle.
            self.close(handle)
            if closed is not None:
                closed.append(True)

    def write(self, handle, data):
        buffer = ctypes.create_string_buffer(data, len(data))
        written = ctypes.c_uint32()
        self.require(self.api.WriteFile(handle, buffer, len(data), ctypes.byref(written), None))
        if written.value != len(data):
            raise OSError("Incomplete bounded file write.")

    def read(self, handle, limit):
        buffer = ctypes.create_string_buffer(limit)
        count = ctypes.c_uint32()
        self.require(self.api.ReadFile(handle, buffer, limit, ctypes.byref(count), None))
        return buffer.raw[:count.value]

    def rewind(self, handle):
        self.require(self.api.SetFilePointerEx(handle, 0, None, 0))

    def flush(self, handle):
        self.require(self.api.FlushFileBuffers(handle))

    def size(self, handle):
        size = ctypes.c_longlong()
        self.require(self.api.GetFileSizeEx(handle, ctypes.byref(size)))
        return size.value

    def volume(self, directory):
        anchor = PureWindowsPath(directory).anchor
        guid = ctypes.create_unicode_buffer(64)
        self.require(self.api.GetVolumeNameForVolumeMountPointW(anchor, guid, len(guid)))
        available, total, free = (ctypes.c_ulonglong() for _ in range(3))
        self.require(self.api.GetDiskFreeSpaceExW(directory, ctypes.byref(available), ctypes.byref(total), ctypes.byref(free)))
        return {"volume_id": volume_identity(guid.value), "total_bytes": total.value, "available_bytes": available.value}
