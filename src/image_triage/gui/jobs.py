"""Background job execution for the GUI.

Extracted verbatim from ``gui/app.py`` (P4-W01): ``run_job`` executes
scan/analyze/select/select-best/select-group-best/export jobs on daemon
threads, reporting progress and completion/failure into the job table.
P5 (fail-interrupted-jobs recovery) belongs in this module; it is not
implemented here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from image_triage.analysis.analyze import analyze_library
from image_triage.analysis.pipeline import run_pipeline
from image_triage.core.models import ExportMode
from image_triage.core.settings import Settings
from image_triage.db.repository import Repository
from image_triage.export.export import export_photos
from image_triage.grouping.build import build_groups_and_events
from image_triage.scoring.score import score_library


def run_job(settings: Settings, job_id: int, kind: str, payload: dict[str, Any]) -> None:
    # _filters_from_mapping, _is_inside and _selection_result live in gui.app;
    # import them lazily because app.py imports jobs.py at module load time.
    from image_triage.gui.app import _filters_from_mapping, _is_inside, _selection_result

    repository = Repository.open(settings.database_path)
    last_progress = 0.0
    try:
        repository.update_job(job_id, status="running", progress=0.05)
        roots = settings.watched_roots
        output = Path(settings.cache_path) / "gui-runs" / str(job_id)

        def report_progress(event: dict[str, Any]) -> None:
            nonlocal last_progress
            if event.get("event") not in {"photo", "progress"}:
                return
            total = int(event.get("total") or 0)
            done = int(event.get("done") or 0)
            if total <= 0:
                return
            fraction = min(0.99, 0.05 + 0.9 * done / total)
            if fraction >= last_progress + 0.01 or done == total:
                repository.update_job(job_id, status="running", progress=fraction)
                last_progress = fraction

        if kind == "scan":
            analysis = analyze_library(settings, repository, progress=report_progress)
            build_groups_and_events(repository, settings)
            score_library(repository, settings)
            summary = {
                "analysis": analysis.to_dict(),
                "scored": repository.count_content(),
                "removed": analysis.missing,
            }
        elif kind == "analyze":
            result = analyze_library(settings, repository, progress=report_progress)
            summary = result.to_dict()
        elif kind == "select":
            result = run_pipeline(
                settings,
                repository,
                output=output,
                top_n=int(payload.get("top_n", settings.selection.top_n)),
                export=False,
                progress=report_progress,
            )
            summary = result.to_dict()
        elif kind in {"select-best", "select-group-best"}:
            filters = _filters_from_mapping(
                dict(payload.get("filters", {})), settings.gui.default_view
            )
            result = _selection_result(
                settings,
                repository,
                filters,
                n=int(payload.get("n", settings.selection.top_n)),
                mode=str(payload.get("mode", "add")),
                existing_ids=[int(value) for value in payload.get("existing_ids", [])],
                include_rejected=bool(
                    payload.get("include_rejected", settings.selection.include_rejected)
                ),
                group_best=kind == "select-group-best",
                profile_name=payload.get("profile"),
            )
            summary = result
        elif kind == "export":
            mode = ExportMode.COPY
            target = Path(payload["output"]).expanduser() if payload.get("output") else output
            if any(_is_inside(target, root) for root in roots):
                raise ValueError("the export target must be outside every library root")
            scope = payload.get("scope", "filtered")
            if scope == "selected":
                location_ids = [int(value) for value in payload.get("location_ids", [])]
                photos = [
                    photo
                    for photo in (repository.photo_by_location(lid) for lid in location_ids)
                    if photo is not None
                ]
            else:
                photos = repository.list_photos(
                    **{
                        key: value
                        for key, value in payload.get("filters", {}).items()
                        if value not in (None, "", [])
                    }
                )
            if not photos:
                raise ValueError(f"no photos to export for scope '{scope}'")
            layout = str(payload.get("layout", settings.export.layout))
            rerender = bool(payload.get("rerender", settings.export.rerender))
            max_long_edge = payload.get("max_long_edge", settings.export.max_long_edge)
            jpeg_quality = int(payload.get("jpeg_quality", settings.export.jpeg_quality))
            exported = export_photos(
                photos,
                roots[0] if roots else Path("."),
                target,
                mode,
                layout=layout,
                rerender=rerender,
                max_long_edge=None if max_long_edge in (None, "") else int(max_long_edge),
                jpeg_quality=jpeg_quality,
            )
            summary = {
                "exported": len(exported),
                "output": str(target),
                "mode": mode.value,
                "layout": layout,
                "rerendered": rerender,
                "scope": scope,
            }
        else:
            raise ValueError(f"unknown job kind: {kind}")
        repository.update_job(job_id, status="completed", progress=1.0, result=summary)
    except Exception as exc:  # background worker must never crash the server
        repository.update_job(job_id, status="failed", result={"error": str(exc)})
    finally:
        repository.close()
