"""Use scoped CI credentials over the same verified origin policy as the agent."""
import hashlib
from http.client import HTTPException
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request

from agent.transport import AgentError, Transport
from contracts.runner_v1 import strict_json
from contracts.v1 import ContractError, identifier

JSON_LIMIT = 1024 * 1024
TERMINAL = {"completed", "quarantined", "cancelled", "blocked", "expired"}
STATES = TERMINAL | {"queued", "reserved", "running"}
OUTCOMES = {"PASS", "FAIL", "ERROR", "TIMEOUT", "CANCELLED"}
EXIT = {"PASS": 0, "FAIL": 1}


class ClientError(Exception):
    """A fixed diagnostic that is safe to print in CI logs."""


class Client:
    def __init__(self, origin, token):
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
            raise ClientError("Configure a scoped LAB_CI_TOKEN.")
        self.transport = Transport(origin, timeout=5)
        self.token = token

    def request(self, path, *, data=None, headers=None, maximum=JSON_LIMIT, binary=False, deadline=None):
        # Public methods construct paths from fixed routes and parsed UUIDs.
        request = Request(
            self.transport.base_url + path, data=data,
            headers={"Authorization": f"Bearer {self.token}", **(headers or {})},
        )
        for retry in range(2):
            remaining = self.transport.timeout if deadline is None else deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            try:
                with self.transport.opener.open(request, timeout=min(remaining, self.transport.timeout)) as response:
                    kind = "application/octet-stream" if binary else "application/json"
                    raw = response.read(maximum + 1)
                    if len(raw) > maximum or response.headers.get_content_type() != kind:
                        raise ClientError("Backend response exceeded its type or size contract.")
                    if binary:
                        return raw
                    decoded = strict_json(raw)
                    if not isinstance(decoded, dict):
                        raise ClientError("Backend returned an invalid JSON object.")
                    return decoded
            except HTTPError as exc:
                status = exc.code
                exc.close()
                if status in (401, 403):
                    raise ClientError("Backend denied the CI credential or scope.") from None
                if status == 409:
                    raise ClientError("Backend rejected conflicting request or state.") from None
                if status not in (502, 503, 504):
                    raise ClientError(f"Backend rejected the request (HTTP {status}).") from None
            except (URLError, OSError, HTTPException):
                pass
            if retry == 0:
                time.sleep(0.1)
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError
        raise ClientError("Backend unavailable. Preserve the same idempotency key when retrying.")

    def post(self, path, payload, *, key=None):
        headers = {"Content-Type": "application/json"}
        if key is not None:
            if not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", key):
                raise ClientError("Provide a valid stable idempotency key.")
            headers["Idempotency-Key"] = key
        raw = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode()
        if len(raw) > 65536:
            raise ClientError("JSON request exceeds the API size limit.")
        return self.request(path, data=raw, headers=headers)

    def upload(self, project, file):
        project = identifier(project)
        if not file.is_file() or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}", file.name):
            raise ClientError("Use a regular input file with a simple filename.")
        with file.open("rb") as stream:
            raw = stream.read(JSON_LIMIT + 1)
        if not 1 <= len(raw) <= JSON_LIMIT:
            raise ClientError("Input must contain 1 byte to 1 MiB.")
        digest = hashlib.sha256(raw).hexdigest()
        reply = self.request(f"/api/v1/projects/{project}/inputs", data=raw, headers={
            "Content-Type": "application/octet-stream", "X-Input-Name": file.name, "X-Content-SHA256": digest,
        })
        identifier(reply.get("id"))
        if reply.get("sha256") != digest or reply.get("size") != len(raw):
            raise ClientError("Upload receipt disagrees with the input digest or size.")
        return reply

    def submit(self, payload, key):
        reply = self.post("/api/v1/jobs", payload, key=key)
        identifier(reply.get("batch_id"))
        jobs = reply.get("jobs")
        if not isinstance(jobs, list) or not 1 <= len(jobs) <= 20:
            raise ClientError("Submission receipt has no valid job list.")
        for job in jobs:
            if not isinstance(job, dict):
                raise ClientError("Submission receipt has an invalid job.")
            identifier(job.get("id"))
        return reply

    def job(self, job_id, *, deadline=None):
        job_id = identifier(job_id)
        job = self.request(f"/api/v1/jobs/{job_id}", deadline=deadline)
        if job.get("schema_version") != 1 or job.get("id") != job_id:
            raise ClientError("Job response identity or schema changed.")
        attempts = job.get("attempts")
        if (job.get("state") not in STATES or not isinstance(attempts, list)
                or any(not isinstance(attempt, dict) for attempt in attempts)):
            raise ClientError("Job response has invalid lifecycle or attempt data.")
        return job

    def cancel(self, job_id):
        return self.post(f"/api/v1/jobs/{identifier(job_id)}/cancel", {})

    def report(self, job_id, execution_id):
        return self.request(f"/api/v1/jobs/{identifier(job_id)}/attempts/{identifier(execution_id)}/result")

    def output(self, output_id, maximum):
        return self.request(f"/api/v1/outputs/{identifier(output_id)}", maximum=maximum, binary=True)

    def wait(self, job_id, timeout, interval):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                job = self.job(job_id, deadline=deadline)
            except TimeoutError:
                break
            if job["state"] in TERMINAL:
                return outcome(job)
            time.sleep(min(interval, max(0, deadline - time.monotonic())))
        try:
            cancellation = self.cancel(job_id)
        except (AgentError, ClientError, ContractError):
            cancellation = None
        return {"schema_version": 1, "job_id": job_id, "state": "unknown", "outcome": "UNKNOWN",
                "reason": "WAIT_TIMEOUT", "cancellation": cancellation, "exit_code": 2}


def outcome(job):
    value = job.get("outcome") if job["state"] in TERMINAL else None
    if value not in OUTCOMES:
        value = "UNKNOWN"
    attempts = job.get("attempts") or []
    attempt = attempts[-1] if attempts else {}
    execution_id = attempt.get("id") if attempt.get("execution_result__outcome") == value else None
    return {"schema_version": 1, "job_id": job["id"], "execution_id": execution_id, "state": job["state"], "outcome": value,
            "cancellation": job.get("cancellation"), "exit_code": EXIT.get(value, 2)}
