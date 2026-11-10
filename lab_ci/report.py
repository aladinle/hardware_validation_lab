"""Export immutable evidence and JUnit with explicit evaluation semantics."""
import hashlib
import json
import xml.etree.ElementTree as ET

from agent.transport import AgentError
from contracts.evidence_v1 import MAX_OUTPUT_TOTAL, OUTPUT_LIMITS, output_name
from contracts.journal_v1 import sha
from contracts.v1 import ContractError
from .client import ClientError


def junit(status, detail):
    value = status["outcome"]
    failures = int(value == "FAIL")
    skipped = int(value == "CANCELLED")
    errors = int(value not in {"PASS", "FAIL", "CANCELLED"})
    suite = ET.Element("testsuite", name="hardware-validation-lab", tests="1",
                       failures=str(failures), errors=str(errors), skipped=str(skipped))
    case = ET.SubElement(suite, "testcase", classname="lab.simulator", name=status.get("job_id") or "validation")
    if failures:
        ET.SubElement(case, "failure", message="Evaluated validation failed").text = detail
    elif skipped:
        ET.SubElement(case, "skipped", message="Cancelled before a completed evaluation")
    elif errors:
        ET.SubElement(case, "error", message=f"{value}: no completed assertion result")
    return ET.tostring(suite, encoding="utf-8", xml_declaration=True)


def xml_safe(text):
    return "".join(ch for ch in text if ch in "\t\r\n" or 32 <= ord(ch) <= 0xD7FF
                   or 0xE000 <= ord(ch) <= 0xFFFD or 0x10000 <= ord(ch) <= 0x10FFFF)


def collect(client, directory, status):
    """Write an inventory even when authorized evidence cannot be fully collected."""
    inventory = []
    error = None
    detail = f"Outcome: {status['outcome']}"
    execution_id = status.get("execution_id")
    if execution_id:
        try:
            report = client.report(status["job_id"], execution_id)
            if (report.get("schema_version"), report.get("job_id"), report.get("execution_id"),
                    report["runner"]["outcome"]) != (1, status["job_id"], execution_id, status["outcome"]):
                raise ClientError("Stored report does not match the selected attempt.")
            entries = report["outputs"]
            if not isinstance(entries, list) or len(entries) > len(OUTPUT_LIMITS):
                raise ClientError("Stored evidence inventory exceeds its bound.")
            names = set()
            total = 0
            for entry in entries:
                name = output_name(entry["name"])
                size, digest = entry["size"], sha(entry["sha256"])
                if name in names or type(size) is not int or not 0 <= size <= OUTPUT_LIMITS[name]:
                    raise ClientError("Stored evidence inventory is invalid.")
                names.add(name)
                total += size
                if total > MAX_OUTPUT_TOTAL:
                    raise ClientError("Stored evidence inventory exceeds its byte bound.")
                data = client.output(entry["id"], size)
                if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
                    raise ClientError("Downloaded evidence disagrees with the stored digest or size.")
                filename = name.replace("/", "-")
                with (directory / filename).open("xb") as stream:
                    stream.write(data)
                inventory.append({"file": filename, "sha256": digest, "size": size})
                if name == "run/report.txt":
                    detail = xml_safe(data.decode("utf-8"))
            (directory / "execution.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        except (ClientError, AgentError, ContractError, KeyError, TypeError, UnicodeError, OSError):
            error = "Evidence collection was incomplete. The backend outcome is recorded separately."
    elif status["outcome"] != "CANCELLED":
        error = "There is no matching stored attempt to collect."

    collected = {**status, "collection_complete": error is None, "collection_error": error, "files": inventory}
    if error and status["exit_code"] == 0:
        collected["exit_code"] = 2
    try:
        (directory / "junit.xml").write_bytes(junit(status, detail))
        (directory / "summary.txt").write_text(detail + "\n" + (error + "\n" if error else ""), encoding="utf-8")
        (directory / "result.json").write_text(json.dumps(collected, indent=2) + "\n", encoding="utf-8")
    except OSError:
        collected.update(collection_complete=False, collection_error="Could not write the complete local report.")
        if collected["exit_code"] == 0:
            collected["exit_code"] = 2
    return collected
