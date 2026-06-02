from django.db import models


class Run(models.Model):
    """One scale-test run: stub config snapshot, pipeline progress, and report."""

    STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("APPLYING_SPEC", "Applying spec"),
        ("GENERATING", "Generating data"),
        ("BACKING_UP", "Backing up"),
        ("REPORTING", "Collecting report"),
        ("COMPLETED", "Completed"),
        ("FAILED", "Failed"),
    ]

    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=24, default="PENDING", choices=STATUS_CHOICES)
    phase_detail = models.CharField(max_length=255, blank=True, default="")
    error = models.TextField(blank=True, default="")

    # Snapshot of the stub config used for this run (rendered, not a reference).
    config = models.JSONField(default=dict)

    # Identifiers from the control plane.
    job_id = models.CharField(max_length=128, blank=True, default="")
    restore_point_id = models.CharField(max_length=128, blank=True, default="")

    # Timing.
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    generate_seconds = models.FloatField(null=True, blank=True)
    backup_seconds = models.FloatField(null=True, blank=True)

    # Live pipeline stage map: {stage_id: status}.
    stages = models.JSONField(default=dict)
    # Per-stage wall-clock seconds, measured from status transitions during polling.
    stage_seconds = models.JSONField(default=dict)

    # Final report (object counts by type, volume, dedup, throughput, ...).
    report = models.JSONField(default=dict)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Run #{self.pk} [{self.status}] {self.job_id}"

    @property
    def is_terminal(self):
        return self.status in ("COMPLETED", "FAILED")

    @property
    def total_seconds(self):
        if self.started_at and self.finished_at:
            return (self.finished_at - self.started_at).total_seconds()
        return None
