import uuid
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    email = models.EmailField(unique=True)
    session_epoch = models.PositiveIntegerField(default=0)


class Project(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)

    def __str__(self):
        return self.name


class Role(models.TextChoices):
    ADMIN = "admin", "Administrator"
    ENGINEER = "engineer", "Test Engineer"
    OPERATOR = "operator", "Operator"
    VIEWER = "viewer", "Viewer"


class Membership(models.Model):
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    role = models.CharField(max_length=12, choices=Role.choices)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "user"], name="unique_membership")]


class Device(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    # M1 inventory records are unregistered, never reported as connected.
    source = models.CharField(max_length=12, choices=[("unknown", "Unknown"), ("simulated", "Simulated"), ("actual", "Actual")], default="unknown")
    capabilities = models.JSONField(default=list)
    enabled = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} · {self.get_source_display()} · Not connected"


class TestDefinition(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    draft_header_bytes = models.PositiveIntegerField(default=0)


class DeviceGrant(models.Model):
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE)
    device = models.ForeignKey(Device, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["membership", "device"], name="unique_device_grant")]


class TestGrant(models.Model):
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE)
    test = models.ForeignKey(TestDefinition, on_delete=models.PROTECT)
    version = models.ForeignKey("TestVersion", on_delete=models.PROTECT, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["membership", "test"], condition=models.Q(version__isnull=True), name="unique_catalog_grant"),
            models.UniqueConstraint(fields=["membership", "version"], condition=models.Q(version__isnull=False), name="unique_version_grant"),
        ]


class Invitation(models.Model):
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    email = models.EmailField()
    role = models.CharField(max_length=12, choices=Role.choices)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)


class AuditEvent(models.Model):
    project = models.ForeignKey(Project, on_delete=models.PROTECT, null=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    action = models.CharField(max_length=80)
    target = models.CharField(max_length=160, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # No update/delete interface is exposed. Database administrators remain trusted.


class LoginBucket(models.Model):
    key = models.CharField(max_length=64, unique=True)
    started_at = models.DateTimeField()
    count = models.PositiveIntegerField(default=0)


class TestVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    definition = models.ForeignKey(TestDefinition, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField()
    manifest = models.JSONField()
    manifest_sha256 = models.CharField(max_length=64)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Published version snapshots are immutable; publish a new version.")
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.definition.name} v{self.number} ({self.pk})"

    class Meta:
        constraints = [models.UniqueConstraint(fields=["definition", "number"], name="unique_test_version_number")]


class TestApproval(models.Model):
    version = models.ForeignKey(TestVersion, on_delete=models.PROTECT, related_name="approvals")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    approved_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["version"], condition=models.Q(revoked_at__isnull=True), name="one_active_approval")]


class ServicePrincipal(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=80)
    active = models.BooleanField(default=True)
    versions = models.ManyToManyField(TestVersion)
    devices = models.ManyToManyField(Device)


class ServiceToken(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    principal = models.ForeignKey(ServicePrincipal, on_delete=models.PROTECT)
    digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Artifact(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    principal = models.ForeignKey(ServicePrincipal, on_delete=models.PROTECT, null=True)
    name = models.CharField(max_length=120)
    sha256 = models.CharField(max_length=64)
    size = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} · {self.size} bytes · {str(self.pk)[:8]}"


class Batch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    principal = models.ForeignKey(ServicePrincipal, on_delete=models.PROTECT, null=True)
    requester_key = models.CharField(max_length=80)
    idempotency_key = models.CharField(max_length=128)
    request_sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["requester_key", "idempotency_key"], name="requester_idempotency")]


class Job(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(Batch, on_delete=models.PROTECT, related_name="jobs")
    version = models.ForeignKey(TestVersion, on_delete=models.PROTECT)
    device = models.ForeignKey(Device, on_delete=models.PROTECT)
    expected = models.ForeignKey(Artifact, on_delete=models.PROTECT, related_name="expected_jobs", null=True)
    actual = models.ForeignKey(Artifact, on_delete=models.PROTECT, related_name="actual_jobs", null=True)
    parameters = models.JSONField()
    snapshot = models.JSONField()
    queue_deadline = models.DateTimeField()
    state = models.CharField(max_length=20, default="queued", choices=[(s,s.title()) for s in ("queued","reserved","running","completed","cancelled","quarantined","blocked","expired")])
    dispatch_reason = models.CharField(max_length=80, blank=True)
    retry_not_before = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["state", "created_at"], name="job_queue_idx")]
        constraints = [models.CheckConstraint(condition=(
            models.Q(expected__isnull=False, actual__isnull=False) & ~models.Q(snapshot__has_key='native_storage') & ~models.Q(snapshot__has_key='native_network')
        ) | (models.Q(expected__isnull=True, actual__isnull=True, snapshot__device_source='actual', snapshot__has_key='device_source') & (
            (models.Q(snapshot__has_key='native_storage') & ~models.Q(snapshot__has_key='native_network'))
            | (models.Q(snapshot__has_key='native_network') & ~models.Q(snapshot__has_key='native_storage')))),
            name='job_inputs_match_execution_kind')]


class Run(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.OneToOneField(Job, on_delete=models.PROTECT, related_name="run")
    # No outcome/attempt/execution is created in M2A. These are queued logical runs only.


class JobRequiredDevice(models.Model):
    """Immutable membership of a coordinated simulator reservation."""
    job = models.ForeignKey(Job, on_delete=models.PROTECT, related_name="required_devices")
    device = models.ForeignKey(Device, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["job", "device"], name="unique_job_required_device")]


class Agent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    name = models.CharField(max_length=80)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    execution_enabled = models.BooleanField(default=False)
    execution_package_sha256 = models.CharField(max_length=64, blank=True)
    execution_contact_at = models.DateTimeField(null=True)
    execution_platform = models.CharField(max_length=12, blank=True)
    journal_id = models.UUIDField(null=True)
    readiness = models.JSONField(default=dict)
    readiness_at = models.DateTimeField(null=True)
    enabled = models.BooleanField(default=True)
    enrolled_at = models.DateTimeField(null=True)
    last_contact_at = models.DateTimeField(null=True)
    reported_platform = models.CharField(max_length=16, blank=True)
    reported_version = models.CharField(max_length=40, blank=True)
    devices = models.ManyToManyField(Device, through="AgentDevice")


class AgentDevice(models.Model):
    agent = models.ForeignKey(Agent, on_delete=models.PROTECT)
    device = models.ForeignKey(Device, on_delete=models.PROTECT)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["agent", "device"], name="unique_agent_device"),
            models.UniqueConstraint(fields=["device"], condition=models.Q(active=True), name="one_active_agent_per_device"),
        ]


class AgentEnrollment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agent = models.ForeignKey(Agent, on_delete=models.PROTECT)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)


class AgentCredential(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agent = models.ForeignKey(Agent, on_delete=models.PROTECT)
    digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AgentHeartbeat(models.Model):
    agent = models.ForeignKey(Agent, on_delete=models.PROTECT)
    heartbeat_id = models.UUIDField()
    body_sha256 = models.CharField(max_length=64)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["agent", "heartbeat_id"], name="unique_agent_heartbeat")]
        indexes = [models.Index(fields=["agent", "received_at"], name="agent_contact_idx")]


class Resource(models.Model):
    """SQL allocation state, never physical hardware readiness."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT, null=True)
    kind = models.CharField(max_length=12, choices=[(s,s) for s in ('global','agent','device','shared')])
    key = models.CharField(max_length=100)
    quarantined = models.BooleanField(default=False)
    fencing_epoch = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['project','kind','key'], name='unique_project_resource'),
                       models.UniqueConstraint(fields=['kind','key'], condition=models.Q(project__isnull=True), name='unique_global_resource')]


class DispatchPolicy(models.Model):
    device = models.OneToOneField(Device, on_delete=models.PROTECT, related_name='dispatch_policy')
    agent = models.ForeignKey(Agent, on_delete=models.PROTECT)
    version = models.ForeignKey(TestVersion, on_delete=models.PROTECT)
    enabled = models.BooleanField(default=False)
    shared_resources = models.ManyToManyField(Resource)


class StorageDirectory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    device = models.OneToOneField(Device, on_delete=models.PROTECT, related_name='storage_directory')
    agent = models.ForeignKey(Agent, on_delete=models.PROTECT)
    resource = models.ForeignKey(Resource, on_delete=models.PROTECT)
    name = models.CharField(max_length=80)
    volume_id = models.CharField(max_length=75)
    directory_key = models.CharField(max_length=64)
    marker_sha256 = models.CharField(max_length=64)
    enabled = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    latest_observation = models.ForeignKey('StorageDirectoryObservation', on_delete=models.PROTECT, null=True, related_name='+')
    readiness_policy = models.ForeignKey('StorageReadinessPolicy', on_delete=models.PROTECT, null=True, related_name='+')
    latest_readiness = models.ForeignKey('StorageReadiness', on_delete=models.PROTECT, null=True, related_name='+')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['volume_id', 'directory_key'], name='unique_storage_directory_identity')]


class StorageDirectoryObservation(models.Model):
    registration = models.ForeignKey(StorageDirectory, on_delete=models.PROTECT, related_name='observations')
    observation_id = models.UUIDField()
    observed_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)
    identity_matches = models.BooleanField()
    content_sha256 = models.CharField(max_length=64)
    data = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['registration', 'observation_id'], name='unique_storage_observation')]


class StorageReadinessPolicy(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    registration = models.ForeignKey(StorageDirectory, on_delete=models.PROTECT, related_name='readiness_policies')
    adapter_sha256 = models.CharField(max_length=64)
    max_size_bytes = models.PositiveIntegerField()
    timeout_seconds = models.PositiveSmallIntegerField()
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class StorageReadiness(models.Model):
    registration = models.ForeignKey(StorageDirectory, on_delete=models.PROTECT, related_name='readiness_reports')
    readiness_id = models.UUIDField()
    policy = models.ForeignKey(StorageReadinessPolicy, on_delete=models.PROTECT)
    observation = models.ForeignKey(StorageDirectoryObservation, on_delete=models.PROTECT, null=True)
    credential = models.ForeignKey(AgentCredential, on_delete=models.PROTECT)
    content_sha256 = models.CharField(max_length=64)
    data = models.JSONField()
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['registration', 'readiness_id'], name='unique_storage_readiness')]


class NetworkEndpoint(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    agent = models.ForeignKey(Agent, on_delete=models.PROTECT)
    device = models.OneToOneField(Device, on_delete=models.PROTECT, related_name='network_endpoint')
    resource = models.ForeignKey(Resource, on_delete=models.PROTECT)
    name = models.CharField(max_length=80)
    configuration = models.JSONField()
    configuration_sha256 = models.CharField(max_length=64)
    enabled = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    readiness_policy = models.ForeignKey('NetworkPolicy', on_delete=models.PROTECT, null=True, related_name='+')
    latest_readiness = models.ForeignKey('NetworkReadiness', on_delete=models.PROTECT, null=True, related_name='+')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['agent', 'configuration_sha256'], name='unique_network_endpoint')]


class NetworkPolicy(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    registration = models.ForeignKey(NetworkEndpoint, on_delete=models.PROTECT)
    runner_sha256 = models.CharField(max_length=64)
    configuration_sha256 = models.CharField(max_length=64)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class NetworkReadiness(models.Model):
    registration = models.ForeignKey(NetworkEndpoint, on_delete=models.PROTECT)
    policy = models.ForeignKey(NetworkPolicy, on_delete=models.PROTECT)
    readiness_id = models.UUIDField()
    credential = models.ForeignKey(AgentCredential, on_delete=models.PROTECT)
    data = models.JSONField()
    content_sha256 = models.CharField(max_length=64)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['registration', 'readiness_id'], name='unique_network_readiness')]


class Attempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey(Job, on_delete=models.PROTECT, related_name='attempts')
    agent = models.ForeignKey(Agent, on_delete=models.PROTECT)
    epoch = models.PositiveBigIntegerField()
    state = models.CharField(max_length=24, choices=[(s,s) for s in ('reserved','running','awaiting_evidence','completed','quarantined')])
    assignment = models.JSONField()
    claim_digest = models.CharField(max_length=64)
    deadline = models.DateTimeField()
    receipt_sha256 = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['job', 'epoch'], name='unique_job_attempt_epoch'),
                       models.UniqueConstraint(fields=['job'], condition=models.Q(
                           state__in=['reserved', 'running', 'awaiting_evidence', 'quarantined']),
                           name='one_unresolved_attempt_per_job'),
                       models.CheckConstraint(condition=models.Q(epoch__gte=1), name='attempt_epoch_positive')]


class Lease(models.Model):
    resource = models.ForeignKey(Resource, on_delete=models.PROTECT)
    attempt = models.ForeignKey(Attempt, on_delete=models.PROTECT, related_name='leases')
    epoch = models.PositiveBigIntegerField()
    expires_at = models.DateTimeField()
    released_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['resource'], condition=models.Q(released_at__isnull=True), name='one_active_lease_per_resource'),
                       models.UniqueConstraint(fields=['resource','attempt'], name='unique_attempt_resource'),
                       models.CheckConstraint(condition=models.Q(epoch__gte=1), name='lease_epoch_positive')]


class ExecutionEvent(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.PROTECT, related_name='events')
    sequence = models.PositiveSmallIntegerField()
    kind = models.CharField(max_length=32)
    body_sha256 = models.CharField(max_length=64)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['attempt','sequence'], name='unique_execution_event_sequence')]


class OutputArtifact(models.Model):
    """Bounded immutable evidence bytes in SQL, committed with their checksum."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    attempt = models.ForeignKey(Attempt, on_delete=models.PROTECT, related_name='outputs')
    name = models.CharField(max_length=32)
    sha256 = models.CharField(max_length=64)
    size = models.PositiveIntegerField()
    content = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['attempt','name'], name='unique_attempt_output_name')]


class ExecutionResult(models.Model):
    attempt = models.OneToOneField(Attempt, on_delete=models.PROTECT, related_name='execution_result')
    completion_sha256 = models.CharField(max_length=64)
    outcome = models.CharField(max_length=12)
    evaluation_status = models.CharField(max_length=20)
    cleanup_status = models.CharField(max_length=40)
    evidence_status = models.CharField(max_length=20)
    termination_confirmed = models.BooleanField()
    quarantine_required = models.BooleanField()
    report = models.JSONField()
    received_at = models.DateTimeField(auto_now_add=True)


class SimulatorState(models.Model):
    device = models.OneToOneField(Device, on_delete=models.PROTECT, related_name='simulator_state')
    attached = models.BooleanField(default=False)
    scenario = models.CharField(max_length=24,default='normal')
    updated_at = models.DateTimeField(auto_now=True)


class Cancellation(models.Model):
    job = models.OneToOneField(Job, on_delete=models.PROTECT, related_name='cancellation')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True)
    reason = models.CharField(max_length=40)
    requested_at = models.DateTimeField(auto_now_add=True)
    acknowledged_at = models.DateTimeField(null=True)
    termination_confirmed_at = models.DateTimeField(null=True)


class SimulationRelease(models.Model):
    attempt = models.OneToOneField(Attempt,on_delete=models.PROTECT,related_name='simulation_release')
    administrator = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    proof = models.JSONField()
    released_at = models.DateTimeField(auto_now_add=True)


class NativeRelease(models.Model):
    attempt = models.OneToOneField(Attempt, on_delete=models.PROTECT, related_name='native_release')
    proof = models.JSONField()
    released_at = models.DateTimeField(auto_now_add=True)


class Schedule(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    owner_epoch = models.PositiveIntegerField()
    idempotency_key = models.CharField(max_length=128)
    zone = models.CharField(max_length=80)
    local_time = models.TimeField()
    submission = models.JSONField()
    enabled = models.BooleanField(default=True)
    next_at = models.DateTimeField()

    class Meta:
        indexes = [models.Index(fields=['enabled', 'next_at'], name='schedule_due_idx')]
        constraints = [models.UniqueConstraint(fields=['project', 'owner', 'idempotency_key'], name='schedule_request_key')]


class ScheduleOccurrence(models.Model):
    schedule = models.ForeignKey(Schedule, on_delete=models.PROTECT, related_name='occurrences')
    scheduled_at = models.DateTimeField()
    batch = models.OneToOneField(Batch, on_delete=models.PROTECT, null=True)
    reason = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['schedule', 'scheduled_at'], name='unique_schedule_occurrence')]
