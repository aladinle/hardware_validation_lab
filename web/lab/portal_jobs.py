import uuid
from datetime import timedelta
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe
from django.contrib import messages
from django.conf import settings
from contracts.plugins import validate_manifest
from contracts.v1 import ContractError
from .api import batch_jobs, job_data, visible_jobs
from .forms import DraftForm, InputForm, QueueForm
from .models import Cancellation, Job, Membership, Role, TestDefinition, TestVersion
from .evidence import attempt_history, result_data
from .simulation import cancel_data, request_cancel
from .submissions import Actor, Rejected, approval, edit_draft, locked_scope, publish, submit, upload, version_grant
from .views import context


@login_required
@transaction.atomic
def queue(request, project_id, version_id=None):
    ctx = context(request, project_id, "Test Runs")
    if ctx["role"] == Role.VIEWER:
        return HttpResponse("Read-only access: you cannot submit runs.", status=403)
    simulator_version = None
    if version_id is not None:
        if request.method == "POST":
            try:
                locked_scope(Actor(request.user.pk), project_id)
            except Rejected as exc:
                return HttpResponse(exc.message, status=exc.status)
        simulator_version = executable_versions(request.user, ctx["project"]).filter(pk=version_id).first()
        if simulator_version is None:
            raise Http404
        try:
            validate_manifest(simulator_version.manifest, executable=True)
        except ContractError as exc:
            raise Http404 from exc
    form = QueueForm(
        request.POST if request.method == "POST" else None, user=request.user, project=ctx["project"],
        simulator_version=simulator_version, initial={"idempotency_key": str(uuid.uuid4())},
    )
    simulator_enabled = settings.SIMULATOR_DISPATCH and connection.vendor == "postgresql"
    if simulator_version is not None and not simulator_enabled and request.method == "POST":
        return HttpResponse("Simulator dispatch is disabled.", status=409)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        payload = {"project_id": str(project_id), "queue_seconds": data["queue_seconds"], "items": [{"version_id": str(data["version"].pk), "device_id": str(data["device"].pk),
                   "expected_artifact_id": str(data["expected"].pk), "actual_artifact_id": str(data["actual"].pk), "parameters": {"header_bytes": data["header_bytes"]}}]}
        if data.get("additional_devices"):
            payload["coordinated_device_ids"] = [str(data["device"].pk)] + [
                str(device.pk) for device in data["additional_devices"]
            ]
        try:
            batch, created = submit(Actor(request.user.pk), data["idempotency_key"], payload)
        except (Rejected, ContractError) as exc:
            form.add_error(None, exc.message if isinstance(exc, Rejected) else str(exc))
        else:
            return redirect("job_page", project_id=project_id, job_id=batch.jobs.first().pk)
    return render(request, "queue.html", {
        **ctx, "form": form, "simulator_version": simulator_version, "simulator_enabled": simulator_enabled,
        "stations": station_rows(form.fields["device"].queryset) if simulator_version else [],
        "versions": executable_versions(request.user, ctx["project"]) if simulator_version is None else [],
    })


def executable_versions(user, project):
    member = Membership.objects.filter(user=user, project=project, active=True).first()
    if member is None:
        return TestVersion.objects.none()
    return TestVersion.objects.filter(
        definition__project=project, testgrant__membership=member,
        approvals__revoked_at=None, approvals__isnull=False, manifest__execution_available=True,
    ).select_related("definition").distinct().order_by("definition__name", "number")


def station_rows(devices):
    from .dispatch import agent_ready, slot_keys
    from .models import AgentDevice, DispatchPolicy, Lease, Resource, StorageDirectory
    from .simulation import require_ready
    rows = []
    devices = list(devices)
    policies = {policy.device_id: policy for policy in DispatchPolicy.objects.filter(
        device_id__in=[device.pk for device in devices], enabled=True,
    ).select_related("agent", "version__definition")}
    registered_directories = set(StorageDirectory.objects.filter(
        device_id__in=[device.pk for device in devices if device.source == "actual" and device.enabled],
        enabled=True,
    ).values_list("device_id", flat=True))
    capacity = settings.SIMULATOR_WORKER_SLOTS
    held_slots = Lease.objects.filter(resource__kind='global', resource__project=None, released_at=None)
    global_held = held_slots.count()
    disabled_slots = Resource.objects.filter(
        project=None, kind='global', key__in=slot_keys(capacity), quarantined=True,
    ).exclude(pk__in=held_slots.values('resource_id')).count()
    for device in devices:
        policy = policies.get(device.pk)
        if device.source != "simulated" or not device.enabled:
            label = "Disabled" if not device.enabled else "Catalog inventory · Not registered"
            if device.pk in registered_directories:
                label = "Directory registered · Readiness not evaluated"
        elif policy is None or policy.agent.project_id != device.project_id or policy.version.definition.project_id != device.project_id:
            label = "Not registered for simulator dispatch"
        elif not settings.SIMULATOR_DISPATCH or connection.vendor != "postgresql":
            label = "Simulator dispatch disabled"
        else:
            resources = Resource.objects.filter(
                Q(project_id=device.project_id, kind="device", key=str(device.pk))
                | Q(project_id=device.project_id, kind="agent", key=str(policy.agent_id))
                | Q(pk__in=policy.shared_resources.values("pk"))
            )
            if resources.filter(quarantined=True).exists() or resources.filter(
                lease__released_at=None, lease__attempt__state='quarantined',
            ).exists():
                label = "Simulator unavailable due to quarantine"
            elif resources.filter(lease__isnull=False, lease__released_at=None).exists():
                label = "Simulator slot held"
            else:
                try:
                    agent_ready(policy.agent)
                    require_ready(policy.agent, device)
                    validate_manifest(policy.version.manifest, executable=True)
                    if (not AgentDevice.objects.filter(agent=policy.agent, device=device, active=True).exists()
                            or policy.agent.execution_package_sha256 != policy.version.manifest["plugin_package_sha256"]):
                        label = "Simulator setup required"
                    elif global_held + disabled_slots >= capacity:
                        label = "Simulator worker capacity occupied"
                    else:
                        label = "Fresh simulator readiness observed"
                except (Rejected, ContractError):
                    label = "Simulator offline or readiness stale"
        rows.append({"device": device, "label": label})
    return rows


@login_required
@require_safe
@never_cache
@transaction.atomic
def job_page(request, project_id, job_id):
    ctx = context(request, project_id, "Test Runs")
    try:
        user, project, role, member, _ = locked_scope(Actor(request.user.pk), project_id)
    except Rejected as exc:
        return HttpResponse(exc.message, status=exc.status)
    job = visible_jobs(Actor(user.pk), user, project, role, member).filter(pk=job_id).first()
    if job is None:
        raise Http404
    cancellation = cancel_data(Cancellation.objects.filter(job=job).first())
    attempt = job.attempts.select_related("agent").order_by("-epoch").first()
    now = timezone.now()
    stale_contact = (
        attempt is not None and job.state in ("reserved", "running")
        and (attempt.agent.execution_contact_at is None or attempt.agent.execution_contact_at < now - timedelta(seconds=30))
    )
    can_cancel = role in (Role.ADMIN, Role.ENGINEER, Role.OPERATOR) and not cancellation and job.state in (
        "queued", "reserved", "running",
    )
    template = "job_status.html" if request.GET.get("status") == "1" else "job.html"
    return render(request, template, {
        **ctx, "job": job,
        "result": result_data(job, attempt.pk) if attempt and job.state in ("completed", "quarantined", "cancelled") else None,
        "history": list(attempt_history(job)), "cancellation": cancellation,
        "attempt": attempt, "can_cancel": can_cancel, "now": now, "stale_contact": stale_contact,
    })


@login_required
@require_safe
@never_cache
@transaction.atomic
def batch_page(request, project_id, batch_id):
    ctx = context(request, project_id, "Test Runs")
    try:
        jobs = batch_jobs(Actor(request.user.pk), project_id, batch_id)
    except Rejected as exc:
        return HttpResponse(exc.message, status=exc.status)
    return render(request, "batch.html", {
        **ctx, "batch_id": batch_id, "jobs": [job_data(job) for job in jobs],
    })


@login_required
@require_POST
@transaction.atomic
def cancel_job(request, project_id, job_id):
    if not Job.objects.filter(pk=job_id, batch__project_id=project_id).exists():
        raise Http404
    try:
        request_cancel(Actor(request.user.pk), job_id)
    except Rejected as exc:
        return HttpResponse("Cancellation requires current access to this job.", status=exc.status)
    messages.success(request, "Cancellation recorded. Check the status for termination confirmation.")
    return redirect("job_page", project_id=project_id, job_id=job_id)


@login_required
def input_upload(request, project_id):
    ctx = context(request, project_id, "Test Runs")
    if ctx["role"] == Role.VIEWER:
        return HttpResponse("Read-only access.", status=403)
    form = InputForm(request.POST if request.method == "POST" else None, request.FILES or None)
    artifact = None
    if request.method == "POST" and form.is_valid():
        file = form.cleaned_data["file"]
        try:
            artifact, created = upload(Actor(request.user.pk), project_id, file.name, form.cleaned_data["sha256"], file.read(1024 * 1024 + 1))
        except (Rejected, ContractError) as exc:
            form.add_error(None, exc.message if isinstance(exc, Rejected) else str(exc))
    return render(request, "input_upload.html", {**ctx, "form": form, "artifact": artifact})


@login_required
def workbench(request, project_id):
    ctx = context(request, project_id, "Test Catalog")
    if ctx["role"] not in {Role.ADMIN, Role.ENGINEER}:
        raise Http404
    action = request.POST.get("action") if request.method == "POST" else None
    form = DraftForm(request.POST if action == "save" else None)
    notice = ""
    if request.method == "POST":
        try:
            if action == "save" and form.is_valid():
                definition = edit_draft(Actor(request.user.pk), project_id, {"name": form.cleaned_data["name"], "header_bytes": form.cleaned_data["header_bytes"]}, form.cleaned_data["definition_id"])
                notice = f"Draft saved: {definition.pk}"
            elif action == "publish":
                version = publish(Actor(request.user.pk), project_id, uuid.UUID(request.POST.get("definition_id", "")))
                notice = f"Immutable version {version.number} published; administrator approval is required."
            elif action in {"approve", "revoke"}:
                approval(Actor(request.user.pk), project_id, uuid.UUID(request.POST.get("version_id", "")), action == "approve")
                notice = "Approval updated."
            elif action in {"grant", "ungrant"}:
                version_grant(Actor(request.user.pk), project_id, int(request.POST.get("member_id", "")), uuid.UUID(request.POST.get("version_id", "")), action == "grant")
                notice = "Version grant updated. Device access must be granted separately in Users & Roles."
            elif action != "save":
                raise ContractError("Unsupported action.")
        except (Rejected, ContractError, ValueError) as exc:
            notice = exc.message if isinstance(exc, Rejected) else "Invalid action or identifier."
    drafts = TestDefinition.objects.filter(project=ctx["project"]).prefetch_related("versions__approvals")
    if ctx["role"] == Role.ENGINEER:
        drafts = drafts.filter(created_by=request.user)
    return render(request, "workbench.html", {**ctx, "form": form, "drafts": drafts, "notice": notice,
                   "members": Membership.objects.filter(project=ctx["project"], active=True).select_related("user") if ctx["is_manager"] else []})
