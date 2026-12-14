"""Bounded history and comparisons from the currently permitted job queryset."""
import re

from django.db.models import Count, OuterRef, Q, Subquery
from django.http import Http404

from contracts.v1 import ContractError, identifier
from .models import ExecutionResult, Job

PAGE_SIZE = 25


def history_jobs(permitted):
    # Keep authorization in a live subquery; don't join its fetch graph into reports.
    return Job.objects.filter(pk__in=permitted.order_by().values("pk")).select_related("cancellation")


def history(query, params):
    query = history_jobs(query)
    stored = ExecutionResult.objects.filter(attempt__job_id=OuterRef("pk"))
    query = query.annotate(
        recorded_outcome=Subquery(stored.order_by("-attempt__epoch").values("outcome")[:1]),
        first_outcome=Subquery(stored.order_by("attempt__epoch").values("outcome")[:1]),
        reported_execution=Subquery(stored.order_by("-attempt__epoch").values("attempt_id")[:1]),
    ).filter(recorded_outcome__isnull=False)
    try:
        page = int(params.get("page", 1))
        if not 1 <= page <= 401:
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise ContractError("Page must be from 1 to 401.") from exc
    comparison = []
    if params.get("left") or params.get("right"):
        left, right = identifier(params.get("left")), identifier(params.get("right"))
        if left == right:
            raise ContractError("Choose two distinct job IDs to compare.")
        found = {str(job.pk): job for job in query.filter(pk__in=[left, right])}
        if len(found) != 2:
            raise Http404
        comparison = [found[left], found[right]]
    filters = {name: params.get(name, "") for name in ("device", "version", "commit", "firmware", "lineage")}
    for name, field in (("device", "device_id"), ("version", "version_id")):
        if filters[name]:
            query = query.filter(**{field: identifier(filters[name])})
    if filters["commit"]:
        if not re.fullmatch(r"[0-9a-f]{7,64}|unknown", filters["commit"]):
            raise ContractError("Use a software commit or unknown.")
        query = query.filter(snapshot__software_commit=None if filters["commit"] == "unknown" else filters["commit"])
    if filters["firmware"]:
        if len(filters["firmware"]) > 80:
            raise ContractError("Firmware filter exceeds 80 characters.")
        query = query.filter(snapshot__firmware=None if filters["firmware"] == "unknown" else filters["firmware"])
    if filters["lineage"]:
        if filters["lineage"] not in {"first", "rerun"}:
            raise ContractError("Use first or rerun for lineage.")
        query = query.filter(snapshot__rerun_of__isnull=filters["lineage"] == "first")
    counts = query.aggregate(
        total=Count("pk"),
        passed=Count("pk", filter=Q(recorded_outcome="PASS")),
        failed=Count("pk", filter=Q(recorded_outcome="FAIL")),
        infrastructure=Count("pk", filter=Q(recorded_outcome__in=["ERROR", "TIMEOUT"])),
        cancelled=Count("pk", filter=Q(recorded_outcome="CANCELLED")),
    )
    offset = (page - 1) * PAGE_SIZE
    rows = list(query.select_related("cancellation").order_by("-created_at", "-pk")[offset:offset + PAGE_SIZE])
    return {"jobs": rows, "filters": filters, "counts": counts, "comparison": comparison, "page_number": page,
            "previous_page": page - 1 if page > 1 else None,
            "next_page": page + 1 if page < 401 and offset + PAGE_SIZE < counts["total"] else None}


def history_entry(job):
    return {
        "job_id": str(job.pk), "execution_id": str(job.reported_execution), "created_at": job.created_at.isoformat(),
        "state": job.state, "first_outcome": job.first_outcome, "latest_outcome": job.recorded_outcome,
        "device_id": str(job.device_id), "device_name": job.snapshot["device_name"],
        "test_version_id": str(job.version_id), "software_commit": job.snapshot.get("software_commit"),
        "firmware": job.snapshot.get("firmware"), "pipeline_id": job.snapshot.get("pipeline_id"),
        "rerun_of": job.snapshot.get("rerun_of"),
    }
