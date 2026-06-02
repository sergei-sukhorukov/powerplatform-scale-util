import json

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .models import Run
from .services import orchestrator
from .services.config import OBJECT_TYPES, apply_form_overrides, load_config


def index(request):
    cfg = load_config()
    runs = Run.objects.all()[:25]
    ctx = {
        "cfg": cfg,
        "object_types": OBJECT_TYPES,
        "runs": runs,
        "config_path": settings.STUB_CONFIG_PATH,
        "endpoints": {
            "controlplane": settings.CONTROLPLANE_URL,
            "polymorph": settings.POLYMORPH_URL,
            "clickhouse": settings.CLICKHOUSE_URL,
        },
    }
    return render(request, "runner/index.html", ctx)


def start_run(request):
    if request.method != "POST":
        return redirect("index")
    cfg = apply_form_overrides(load_config(), request.POST)
    run = Run.objects.create(status="PENDING", config=cfg,
                             phase_detail="queued")
    orchestrator.start_run(run.pk)
    return redirect("run_detail", run_id=run.pk)


def run_detail(request, run_id):
    run = get_object_or_404(Run, pk=run_id)
    return render(request, "runner/run_detail.html", {
        "run": run,
        "config_json": json.dumps(run.config, indent=2),
        "report_json": json.dumps(run.report, indent=2),
    })


def run_status(request, run_id):
    run = get_object_or_404(Run, pk=run_id)
    return JsonResponse({
        "id": run.pk,
        "status": run.status,
        "phase_detail": run.phase_detail,
        "error": run.error,
        "job_id": run.job_id,
        "restore_point_id": run.restore_point_id,
        "stages": run.stages,
        "stage_seconds": run.stage_seconds,
        "is_terminal": run.is_terminal,
        "report": run.report,
        "generate_seconds": run.generate_seconds,
        "backup_seconds": run.backup_seconds,
        "total_seconds": run.total_seconds,
    })


def reload_config(request):
    # Config is read fresh on each request; this is just a convenience redirect.
    return redirect("index")
