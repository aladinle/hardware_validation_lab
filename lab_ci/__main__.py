import argparse
import json
import os
from pathlib import Path
import sys

from agent.transport import AgentError
from contracts.runner_v1 import strict_json
from contracts.v1 import ContractError
from .client import Client, ClientError, outcome
from .report import collect


def wait_options(command):
    command.add_argument("--timeout", type=int, default=120)
    command.add_argument("--interval", type=int, default=2)


def parser():
    root = argparse.ArgumentParser(description="Submit and collect scoped simulator jobs from CI.")
    commands = root.add_subparsers(dest="command", required=True)
    upload = commands.add_parser("upload")
    upload.add_argument("--project", required=True)
    upload.add_argument("--file", type=Path, required=True)
    submit = commands.add_parser("submit")
    submit.add_argument("--request", type=Path, required=True)
    submit.add_argument("--key", required=True)
    for name in ("wait", "cancel", "outcome", "collect"):
        command = commands.add_parser(name)
        command.add_argument("--job", required=True)
        if name == "collect":
            command.add_argument("--output", type=Path, required=True)
        if name == "wait":
            wait_options(command)
    run = commands.add_parser("run", help="Upload inputs, submit one job, wait and collect.")
    for option in ("project", "version", "device", "key"):
        run.add_argument("--" + option, required=True)
    for option in ("expected", "actual", "output"):
        run.add_argument("--" + option, type=Path, required=True)
    run.add_argument("--header-bytes", type=int, default=0)
    run.add_argument("--software-commit")
    run.add_argument("--pipeline-id")
    run.add_argument("--rerun-of")
    wait_options(run)
    return root


def failed(job_id=None):
    return {"schema_version": 1, "job_id": job_id, "state": "unknown", "outcome": "ERROR",
            "reason": "CLIENT_ERROR", "exit_code": 2}


def report_error(exc):
    detail = str(exc) if isinstance(exc, (ClientError, AgentError, ContractError)) else "Local file or response unavailable."
    print(detail, file=sys.stderr)


def run(client, args):
    args.output.mkdir()
    job_id = None
    try:
        expected = client.upload(args.project, args.expected)
        actual = client.upload(args.project, args.actual)
        payload = {
            "project_id": args.project, "software_commit": args.software_commit,
            "items": [{"version_id": args.version, "device_id": args.device, "expected_artifact_id": expected["id"],
                       "actual_artifact_id": actual["id"], "parameters": {"header_bytes": args.header_bytes}}],
        }
        if args.pipeline_id:
            payload["pipeline_id"] = args.pipeline_id
        if args.rerun_of:
            payload["rerun_of"] = args.rerun_of
        job_id = client.submit(payload, args.key)["jobs"][0]["id"]
        status = client.wait(job_id, args.timeout, args.interval)
    except (ClientError, AgentError, ContractError, KeyError, TypeError, OSError) as exc:
        report_error(exc)
        status = failed(job_id)
    return collect(client, args.output, status)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command in {"run", "wait"} and not (1 <= args.timeout <= 86400 and 1 <= args.interval <= 60):
            raise ClientError("Use a bounded wait of 1–86400 seconds and an interval of 1–60 seconds.")
        client = Client(os.environ.get("LAB_CI_URL"), os.environ.get("LAB_CI_TOKEN"))
        if args.command == "upload":
            result = client.upload(args.project, args.file)
        elif args.command == "submit":
            with args.request.open("rb") as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                raise ClientError("Request file exceeds the API size limit.")
            result = client.submit(strict_json(raw), args.key)
        elif args.command == "wait":
            result = client.wait(args.job, args.timeout, args.interval)
        elif args.command == "cancel":
            result = client.cancel(args.job)
        elif args.command == "outcome":
            result = outcome(client.job(args.job))
        elif args.command == "collect":
            args.output.mkdir()
            try:
                status = outcome(client.job(args.job))
            except (ClientError, AgentError, ContractError, KeyError, TypeError, OSError) as exc:
                report_error(exc)
                status = failed(args.job)
            result = collect(client, args.output, status)
        else:
            result = run(client, args)
    except (ClientError, AgentError, ContractError, KeyError, TypeError, OSError) as exc:
        report_error(exc)
        result = failed(getattr(args, "job", None))
    print(json.dumps(result, sort_keys=True))
    return result.get("exit_code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
