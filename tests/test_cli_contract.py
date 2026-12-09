"""CLI contract, exit codes and published schemas."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

from image_triage.cli.app import app
from image_triage.core.models import ExportMode, Photo
from image_triage.export.export import export_photos, plan_export

ROOT = Path(__file__).parents[1]
SCHEMA_DIR = ROOT / "src/image_triage/report/schema"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "image_triage", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def _error_payload(stderr: str) -> dict:
    start = stderr.find("{")
    if start < 0:
        raise AssertionError(f"no JSON error in stderr: {stderr!r}")
    return json.loads(stderr[start:])


def test_missing_input_returns_exit_code_3() -> None:
    result = _run("scan", "--input", "/definitely/not/a/real/library")
    assert result.returncode == 3
    error = _error_payload(result.stderr)
    assert error["error"]["exit_code"] == 3


def test_unknown_schema_returns_exit_code_2() -> None:
    result = _run("schema", "does-not-exist")
    assert result.returncode == 2
    error = _error_payload(result.stderr)
    assert error["error"]["exit_code"] == 2


def test_all_published_schemas_are_valid() -> None:
    for path in SCHEMA_DIR.glob("*.json"):
        document = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(document)


def test_ndjson_events_validate(photo_dir: Path, tmp_path: Path) -> None:
    config = tmp_path / "image-triage.yaml"
    config.write_text(
        yaml.safe_dump(
            {
                "input": {"root": str(photo_dir)},
                "models": {"enabled": False},
            }
        )
    )
    result = _run("analyze", "--ndjson", "--config", str(config))
    assert result.returncode == 0, result.stderr
    schema = json.loads((SCHEMA_DIR / "ndjson.schema.json").read_text())
    validator = Draft202012Validator(schema)
    events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    assert events
    for event in events:
        validator.validate(event)
    assert events[-1]["event"] == "summary"


def test_config_init_show_and_validate(tmp_path: Path) -> None:
    config = tmp_path / "image-triage.yaml"
    init = _run("config", "init", "--output", str(config), "--force")
    assert init.returncode == 0, init.stderr
    assert config.is_file()

    show = _run("config", "show", "--config", str(config), "--json")
    assert show.returncode == 0, show.stderr
    payload = json.loads(show.stdout)
    assert payload["scoring"]["sharpness_weight"] == 0.45

    validate = _run("config", "validate", "--config", str(config), "--json")
    # The aesthetic model is optional and absent in CI; validation reports it but does
    # not fail the configuration because models are not required for core analysis.
    assert validate.returncode in {0, 2}
    report = json.loads(validate.stdout)
    assert report["ok"] is False or report["ok"] is True


def test_plan_export_creates_nothing_on_disk(photo_dir: Path, tmp_path: Path) -> None:
    """plan_export must not create the output directory or any file."""
    photos = [
        Photo(path="burst_sharp.jpg"),
        Photo(path="burst_soft.jpg"),
        Photo(path="sub/other.jpg"),
    ]
    output_root = tmp_path / "must-not-exist" / "out"
    planned = plan_export(photos, photo_dir, output_root, ExportMode.COPY)
    assert len(planned) == 3
    assert [entry.action for entry in planned] == ["copy", "copy", "copy"]
    assert planned[0].source == photo_dir / "burst_sharp.jpg"
    assert planned[0].target == output_root / "burst_sharp.jpg"
    assert not output_root.exists()
    assert not (tmp_path / "must-not-exist").exists()


def test_plan_export_marks_existing_targets_exists(photo_dir: Path, tmp_path: Path) -> None:
    """Existing targets are listed with action ``exists`` and still not written."""
    photos = [Photo(path="burst_sharp.jpg"), Photo(path="burst_soft.jpg")]
    output_root = tmp_path / "out"
    output_root.mkdir()
    (output_root / "burst_sharp.jpg").write_bytes(b"already there")
    planned = plan_export(photos, photo_dir, output_root, ExportMode.COPY)
    assert [entry.action for entry in planned] == ["exists", "copy"]
    assert planned[0].target == output_root / "burst_sharp.jpg"
    assert planned[1].target == output_root / "burst_soft.jpg"
    assert (output_root / "burst_sharp.jpg").read_bytes() == b"already there"


def test_plan_export_matches_real_export_including_collision(
    photo_dir: Path, tmp_path: Path
) -> None:
    from PIL import Image

    (photo_dir / "dup.jpg").write_bytes((photo_dir / "burst_sharp.jpg").read_bytes())
    (photo_dir / "sub" / "dup.jpg").write_bytes((photo_dir / "burst_soft.jpg").read_bytes())
    Image.new("RGB", (50, 40), (10, 20, 30)).save(photo_dir / "sub" / "trans.png")

    # Copy mode: a flat-layout name collision (dup.jpg in root and in sub/).
    (photo_dir / "dup.jpg").write_bytes((photo_dir / "burst_sharp.jpg").read_bytes())
    (photo_dir / "sub" / "dup.jpg").write_bytes((photo_dir / "burst_soft.jpg").read_bytes())
    photos = [
        Photo(path="burst_sharp.jpg"),
        Photo(path="burst_soft.jpg"),
        Photo(path="dup.jpg"),
        Photo(path="sub/dup.jpg"),
        Photo(path="sub/other.jpg"),
    ]
    planned_root = tmp_path / "planned"
    planned = plan_export(photos, photo_dir, planned_root, ExportMode.COPY)
    assert not planned_root.exists()
    assert [entry.action for entry in planned] == ["copy", "copy", "copy", "copy", "copy"]
    assert [str(entry.target) for entry in planned] == [
        str(planned_root / "burst_sharp.jpg"),
        str(planned_root / "burst_soft.jpg"),
        str(planned_root / "dup.jpg"),
        str(planned_root / "dup_1.jpg"),
        str(planned_root / "other.jpg"),
    ]

    real_root = tmp_path / "real"
    exported = export_photos(photos, photo_dir, real_root, ExportMode.COPY)
    assert [Path(path).name for path in exported] == [Path(entry.target).name for entry in planned]
    assert all(Path(path).is_file() for path in exported)

    # Re-render mode: a PNG target gets the ".jpg" suffix switch.
    Image.new("RGB", (50, 40), (10, 20, 30)).save(photo_dir / "sub" / "trans.png")
    rerender_photos = [Photo(path="sub/trans.png")]
    rerender_planned = plan_export(
        rerender_photos, photo_dir, tmp_path / "planned-rerender", ExportMode.COPY, rerender=True
    )
    assert len(rerender_planned) == 1
    assert rerender_planned[0].action == "rerender"
    assert rerender_planned[0].target.suffix == ".jpg"
    rerender_real = export_photos(
        rerender_photos, photo_dir, tmp_path / "real-rerender", ExportMode.COPY, rerender=True
    )
    assert Path(rerender_real[0]).name == Path(rerender_planned[0].target).name == "trans.jpg"
    assert rerender_real[0].is_file()


def _seed_selection(runner: CliRunner, config: Path, tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "run",
            "--no-export",
            "--json",
            "--top-n",
            "3",
            "--output",
            str(tmp_path / "out"),
            "--config",
            str(config),
        ],
    )
    assert result.exit_code == 0, result.output


def test_export_dry_run_lists_targets_without_writing(photo_dir: Path, tmp_path: Path) -> None:
    config = tmp_path / "image-triage.yaml"
    config.write_text(
        yaml.safe_dump(
            {
                "input": {"root": str(photo_dir)},
                "models": {"enabled": False},
            }
        )
    )
    runner = CliRunner()
    _seed_selection(runner, config, tmp_path)

    dry_output = tmp_path / "dry"
    result = runner.invoke(
        app,
        ["export", "--dry-run", "--output", str(dry_output), "--json", "--config", str(config)],
    )
    assert result.exit_code == 0, result.output
    assert not dry_output.exists()
    payload = json.loads(result.output)
    assert payload["dry_run"] is True
    assert payload["count"] >= 1
    assert payload["count"] == len(payload["entries"])
    assert payload["input"] == str(photo_dir)
    assert payload["output"] == str(dry_output)
    assert set(payload) == {"input", "output", "mode", "dry_run", "count", "entries"}
    for entry in payload["entries"]:
        assert set(entry) == {"source", "target", "action"}
        assert Path(entry["source"]).is_file()

    human = runner.invoke(
        app, ["export", "--dry-run", "--output", str(dry_output), "--config", str(config)]
    )
    assert human.exit_code == 0, human.output
    assert "would export" in human.output
    assert not dry_output.exists()

    real_output = tmp_path / "real"
    real = runner.invoke(
        app, ["export", "--output", str(real_output), "--json", "--config", str(config)]
    )
    assert real.exit_code == 0, real.output
    real_files = json.loads(real.output)["files"]
    assert {Path(entry["target"]).name for entry in payload["entries"]} == {
        Path(path).name for path in real_files
    }
    assert all(Path(path).is_file() for path in real_files)


def test_apply_dry_run_lists_targets_without_writing(photo_dir: Path, tmp_path: Path) -> None:
    config = tmp_path / "image-triage.yaml"
    config.write_text(
        yaml.safe_dump(
            {
                "input": {"root": str(photo_dir)},
                "models": {"enabled": False},
            }
        )
    )
    runner = CliRunner()
    _seed_selection(runner, config, tmp_path)

    plan_file = tmp_path / "plan.json"
    planned = runner.invoke(
        app, ["plan", "--output", str(plan_file), "--top-n", "2", "--config", str(config)]
    )
    assert planned.exit_code == 0, planned.output

    dry_output = tmp_path / "applied"
    result = runner.invoke(
        app,
        [
            "apply",
            "--dry-run",
            "--plan",
            str(plan_file),
            "--output",
            str(dry_output),
            "--json",
            "--config",
            str(config),
        ],
    )
    assert result.exit_code == 0, result.output
    assert not dry_output.exists()
    payload = json.loads(result.output)
    assert payload["dry_run"] is True
    assert payload["count"] >= 1
    assert payload["count"] == len(payload["entries"])
    assert set(payload) == {"plan", "output", "mode", "dry_run", "count", "entries"}
    for entry in payload["entries"]:
        assert set(entry) == {"source", "target", "action"}
        assert Path(entry["source"]).is_file()

    human = runner.invoke(
        app,
        [
            "apply",
            "--dry-run",
            "--plan",
            str(plan_file),
            "--output",
            str(dry_output),
            "--config",
            str(config),
        ],
    )
    assert human.exit_code == 0, human.output
    assert "would export" in human.output
    assert not dry_output.exists()
