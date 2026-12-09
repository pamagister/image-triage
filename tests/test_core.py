"""Phase 1 tests: settings precedence, database migration/repository and CLI doctor."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from image_triage.cli.app import app
from image_triage.core.models import (
    BlurKind,
    Detection,
    Event,
    Metrics,
    OverrideSource,
    Photo,
    Run,
    RunStatus,
    Selection,
)
from image_triage.core.settings import load_settings
from image_triage.db.repository import Repository


def test_settings_precedence_cli_env_yaml_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "image-triage.yaml"
    config.write_text(
        yaml.safe_dump(
            {
                "scoring": {"sharpness_weight": 0.5},
                "input": {"root": str(tmp_path)},
            }
        )
    )
    settings = load_settings(config)
    assert settings.scoring.sharpness_weight == 0.5
    assert settings.scoring.composition_weight == 0.25  # default

    monkeypatch.setenv("IMAGE_TRIAGE_SCORING__SHARPNESS_WEIGHT", "0.7")
    settings = load_settings(config)
    assert settings.scoring.sharpness_weight == 0.7

    settings = load_settings(config, {"scoring": {"sharpness_weight": 0.9}})
    assert settings.scoring.sharpness_weight == 0.9
    assert settings.input.root == tmp_path


def test_settings_validate_weights_and_fingerprint(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        load_settings(
            None,
            {
                "scoring": {
                    "sharpness_weight": 0,
                    "composition_weight": 0,
                    "aesthetic_weight": 0,
                    "subject_weight": 0,
                }
            },
        )
    first = load_settings(None, {"scoring": {"sharpness_weight": 0.5}})
    second = load_settings(None, {"scoring": {"sharpness_weight": 0.5}})
    assert first.fingerprint() == second.fingerprint()
    assert first.database_path.name == "triage.db"


def test_fresh_database_has_wal_and_schema(tmp_path: Path) -> None:
    repository = Repository.open(tmp_path / "state.db")
    try:
        version = repository.connection.execute(
            "SELECT value FROM schema_meta WHERE key = 'schema_version'"
        ).fetchone()[0]
        assert version == "3"
        assert repository.connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert repository.connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert repository.count_photos() == 0
    finally:
        repository.close()


def test_connection_is_usable_from_another_thread(tmp_path: Path) -> None:
    """FastAPI closes a request-scoped repository in a different threadpool worker."""
    repository = Repository.open(tmp_path / "state.db")
    try:
        repository.upsert_photo(_photo())
        results: list[int] = []

        def read_rows() -> None:
            results.append(repository.count_photos())

        thread = threading.Thread(target=read_rows)
        thread.start()
        thread.join()
        assert results == [1]
    finally:
        repository.close()


def _photo(path: str = "a.jpg", digest: str | None = None) -> Photo:
    import hashlib

    return Photo(
        path=path,
        digest=digest or hashlib.sha256(path.encode()).hexdigest(),
        taken=datetime(2024, 5, 1, 12, 0, tzinfo=UTC),
        width=100,
        height=80,
        gps_lat=1.5,
        gps_lon=2.5,
        metrics=Metrics(
            sharpness=0.8,
            blur_kind=BlurKind.NONE,
            composition=0.7,
            composition_components={"thirds": 0.9},
            aesthetic=0.6,
            subject_score=0.5,
        ),
        detections=[Detection("person", 0.9, (0.1, 0.1, 0.5, 0.6))],
        embedding=[0.6, 0.8],
        score=0.7,
        rating=4,
        flags=["ok"],
    )


def test_repository_round_trips_photos_metrics_detections(tmp_path: Path) -> None:
    repository = Repository.open(tmp_path / "state.db")
    try:
        photo = _photo()
        photo_id = repository.upsert_photo(photo)
        stored = repository.photo_by_id(photo_id)
        assert stored is not None
        assert stored.path == "a.jpg"
        assert stored.metrics.blur_kind is BlurKind.NONE
        assert stored.metrics.composition_components == {"thirds": 0.9}
        assert stored.detections[0].label == "person"
        assert stored.embedding == pytest.approx([0.6, 0.8])
        assert stored.gps_lat == 1.5

        # Re-upsert keeps the same id and replaces detections.
        photo.id = photo_id
        photo.detections = [Detection("dog", 0.5, (0.0, 0.0, 0.1, 0.1))]
        repository.upsert_photo(photo)
        stored = repository.photo_by_id(photo_id)
        assert [d.label for d in stored.detections] == ["dog"]
        assert repository.count_photos() == 1
    finally:
        repository.close()


def test_repository_filters_groups_events_and_selections(tmp_path: Path) -> None:
    repository = Repository.open(tmp_path / "state.db")
    try:
        first = _photo("a.jpg")
        second = _photo("b.jpg")
        first.rating, second.rating = 5, 2
        repository.upsert_photo(first)
        repository.upsert_photo(second)
        assert [p.path for p in repository.list_photos(rating=5)] == ["a.jpg"]
        assert len(repository.list_photos(min_score=0.0)) == 2

        repository.set_groups([(first.id, 1), (second.id, 1)])
        assert repository.photo_by_id(first.id).group_id == 1

        event = Event(
            start=datetime(2024, 5, 1, 12, 0, tzinfo=UTC),
            end=datetime(2024, 5, 1, 13, 0, tzinfo=UTC),
            label="walk",
            source="time",
            photo_count=2,
        )
        stored = repository.set_events([event], [])
        event_id = stored[0].id
        repository.assign_events([(first.id, event_id), (second.id, event_id)])
        assert repository.events()[0].label == "walk"
        assert repository.photo_by_id(second.id).event_id == event_id

        run = Run(
            id="run-1",
            command="select",
            started_at=datetime(2024, 5, 1, tzinfo=UTC),
            status=RunStatus.COMPLETED,
            counts={"selected": 1},
        )
        repository.save_run(run)
        repository.set_selection("run-1", [Selection(first.id, 1, 0.9, "best of group")])
        selected = repository.get_selection("run-1")
        assert [p.path for p in selected] == ["a.jpg"]
        assert selected[0].reason == "best of group"

        repository.set_override(second.id, rating=3, keep=True, source=OverrideSource.GUI)
        override = repository.get_overrides()[0]
        assert override.rating == 3 and override.keep is True

        repository.set_override(second.id, keep=False, source=OverrideSource.GUI)
        override = repository.get_overrides()[0]
        assert override.rating == 3 and override.keep is False

        repository.set_override(second.id, rating=2, source=OverrideSource.GUI)
        override = repository.get_overrides()[0]
        assert override.rating == 2 and override.keep is False

        job_id = repository.create_job("select", {"top_n": 1})
        repository.update_job(job_id, status="running", progress=0.5)
        assert repository.get_job(job_id)["progress"] == 0.5
    finally:
        repository.close()


def test_group_options_hide_single_member_groups(tmp_path: Path) -> None:
    repository = Repository.open(tmp_path / "state.db")
    try:
        first = repository.upsert_photo(_photo("a.jpg"))
        second = repository.upsert_photo(_photo("b.jpg"))
        third = repository.upsert_photo(_photo("c.jpg"))
        repository.set_groups([(first, 1), (second, 1), (third, 2)])
        assert repository.group_options() == [{"id": 1, "count": 2}]
    finally:
        repository.close()


def test_repository_metric_ranges_and_sorting(tmp_path: Path) -> None:
    repository = Repository.open(tmp_path / "state.db")
    try:
        base = _photo("base.jpg")
        sharp = replace(
            base,
            path="sharp.jpg",
            digest="a" * 64,
            metrics=Metrics(
                sharpness=0.9,
                sharpness_subject=0.9,
                bokeh=0.8,
                blur_score=0.1,
                composition=0.9,
                aesthetic=0.9,
                subject_score=0.9,
                exposure=0.2,
            ),
        )
        soft = replace(
            base,
            path="soft.jpg",
            digest="b" * 64,
            metrics=Metrics(
                sharpness=0.2,
                sharpness_subject=0.2,
                bokeh=0.1,
                blur_score=0.8,
                composition=0.2,
                aesthetic=0.2,
                subject_score=0.2,
                exposure=0.8,
            ),
        )
        repository.upsert_photo(sharp)
        repository.upsert_photo(soft)

        assert [photo.path for photo in repository.list_photos(sharpness_min=0.5)] == ["sharp.jpg"]
        assert [photo.path for photo in repository.list_photos(sharpness_max=0.5)] == ["soft.jpg"]
        assert [photo.path for photo in repository.list_photos(bokeh_min=0.5)] == ["sharp.jpg"]
        assert [photo.path for photo in repository.list_photos(blur_min=0.5)] == ["soft.jpg"]
        assert [photo.path for photo in repository.list_photos(composition_min=0.5)] == [
            "sharp.jpg"
        ]
        assert [photo.path for photo in repository.list_photos(aesthetic_max=0.5)] == ["soft.jpg"]
        assert [photo.path for photo in repository.list_photos(subject_min=0.5)] == ["sharp.jpg"]
        assert [photo.path for photo in repository.list_photos(exposure_max=0.5)] == ["sharp.jpg"]
        assert repository.list_photos(sort="blur", order="desc")[0].path == "soft.jpg"
    finally:
        repository.close()


def test_repository_group_size_filter(tmp_path: Path) -> None:
    repository = Repository.open(tmp_path / "state.db")
    try:
        first = repository.upsert_photo(_photo("a.jpg"))
        second = repository.upsert_photo(_photo("b.jpg"))
        third = repository.upsert_photo(_photo("c.jpg"))
        repository.set_groups([(first, 1), (second, 1), (third, 2)])

        grouped = repository.list_photos(group_size_min=2)
        assert sorted(photo.path for photo in grouped) == ["a.jpg", "b.jpg"]
        assert repository.count_photos(group_size_max=1) == 1
        assert repository.count_photos(group_size_min=3) == 0
    finally:
        repository.close()


def test_doctor_json_is_valid_and_exits_zero(tmp_path: Path) -> None:
    config = tmp_path / "image-triage.yaml"
    config.write_text(
        yaml.safe_dump(
            {
                "input": {"root": str(tmp_path)},
                "storage": {"data_dir": str(tmp_path / "appdata")},
                "models": {"enabled": False},
            }
        )
    )
    result = CliRunner().invoke(app, ["doctor", "--json", "--config", str(config)])
    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    assert report["ok"] is True
    assert any(check["name"] == "database" and check["ok"] for check in report["checks"])
    assert (tmp_path / "appdata" / "triage.db").is_file()


def test_database_rejects_newer_schema(tmp_path: Path) -> None:
    path = tmp_path / "state.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    connection.execute("INSERT INTO schema_meta VALUES ('schema_version', '99')")
    connection.commit()
    connection.close()
    with pytest.raises(RuntimeError, match="newer"):
        Repository.open(path)


def test_set_status_preserves_rating_and_clears_keep(tmp_path: Path) -> None:
    repository = Repository.open(tmp_path / "status.db")
    try:
        photo = repository.upsert_photo(_photo("status.jpg"))
        repository.set_override(photo, rating=4, source=OverrideSource.GUI)
        repository.set_status([photo], "accepted")
        stored = repository.photo_by_id(photo)
        assert stored.keep is True
        assert stored.rating == 4

        repository.set_status([photo], "rejected")
        stored = repository.photo_by_id(photo)
        assert stored.keep is False
        assert stored.rating == 4

        repository.set_status([photo], "none")
        stored = repository.photo_by_id(photo)
        assert stored.keep is None
        assert stored.rating == 4
    finally:
        repository.close()


def test_not_rejected_status_filter_excludes_only_rejected(tmp_path: Path) -> None:
    repository = Repository.open(tmp_path / "not-rejected.db")
    try:
        accepted = repository.upsert_photo(_photo("accepted.jpg"))
        rejected = repository.upsert_photo(_photo("rejected.jpg"))
        undecided = repository.upsert_photo(_photo("undecided.jpg"))
        repository.set_status([accepted], "accepted")
        repository.set_status([rejected], "rejected")

        matches = repository.list_photos(status=["not_rejected"])
        assert {photo.id for photo in matches} == {accepted, undecided}
    finally:
        repository.close()


@contextmanager
def count_detection_embedding_selects(
    connection: sqlite3.Connection,
) -> Iterator[dict[str, int]]:
    """Count SELECT statements touching detections/embeddings on ``connection``."""
    counter: dict[str, int] = {"n": 0}

    def tracer(statement: str) -> None:
        text = statement.strip()
        if text.upper().startswith("SELECT") and (
            "detections" in text.lower() or "embeddings" in text.lower()
        ):
            counter["n"] += 1

    connection.set_trace_callback(tracer)
    try:
        yield counter
    finally:
        connection.set_trace_callback(None)


def detection_summary(photo: Photo) -> list[tuple[str, float, tuple[float, float, float, float]]]:
    """Detections in the order returned by the repository (label, confidence, box)."""
    return [(det.label, det.confidence, det.box) for det in photo.detections]


def test_batch_detections_embeddings_match_per_photo_path(tmp_path: Path) -> None:
    """Batch-loaded detections/embeddings equal the per-photo path, ordering included."""
    repository = Repository.open(tmp_path / "state.db")
    try:
        multi = [
            Detection("zebra", 0.5, (0.1, 0.2, 0.3, 0.4)),
            Detection("antelope", 0.9, (0.2, 0.3, 0.4, 0.5)),
            Detection("mammal", 0.9, (0.0, 0.0, 0.1, 0.1)),
        ]
        photos = [
            replace(
                _photo(f"img_{i:03d}.jpg", digest=f"digest-{i}"),
                detections=multi if i % 2 == 0 else [Detection("bird", 0.7, (0.0, 0.0, 0.2, 0.2))],
                embedding=[0.1 * i, 0.2 * i] if i % 3 == 0 else None,
            )
            for i in range(6)
        ]
        # Provided but absent: empty detections / no embedding must not re-query.
        photos.append(replace(_photo("plain.jpg", digest="plain"), detections=[], embedding=None))
        ids = [repository.upsert_photo(photo) for photo in photos]

        per_photo = {pid: repository.photo_by_id(pid) for pid in ids}
        assert set(per_photo) == set(ids)

        for fetch in (repository.list_photos, repository.all_photos, repository.all_content):
            fetched = fetch()
            assert {p.id for p in fetched} == set(ids)
            for photo in fetched:
                expected = per_photo[photo.id]
                assert detection_summary(photo) == detection_summary(expected)
                assert photo.embedding == expected.embedding

        location_ids = [
            p.location_id for p in repository.list_photos() if p.location_id is not None
        ]
        by_location = repository.photos_by_locations(location_ids)
        assert {p.id for p in by_location} == set(ids)
        for photo in by_location:
            expected = per_photo[photo.id]
            assert detection_summary(photo) == detection_summary(expected)
            assert photo.embedding == expected.embedding

        run = Run(
            id="run-1",
            command="select",
            started_at=datetime(2024, 5, 1, tzinfo=UTC),
            status=RunStatus.COMPLETED,
            counts={"selected": 1},
        )
        repository.save_run(run)
        repository.set_selection(
            "run-1", [Selection(pid, rank + 1, 0.5, "best") for rank, pid in enumerate(ids)]
        )
        selected = repository.get_selection("run-1")
        assert [p.id for p in selected] == ids
        for photo in selected:
            assert photo.selected is True
            expected = per_photo[photo.id]
            assert detection_summary(photo) == detection_summary(expected)
            assert photo.embedding == expected.embedding
    finally:
        repository.close()


def test_list_photos_bounded_detection_embedding_queries(tmp_path: Path) -> None:
    """Listing a page issues O(1) detections/embeddings queries, not 2 per photo."""
    repository = Repository.open(tmp_path / "state.db")
    try:
        with count_detection_embedding_selects(repository.connection) as counter:
            assert repository.list_photos() == []
        assert counter["n"] == 0

        count = 20
        ids = [
            repository.upsert_photo(_photo(f"img_{i:03d}.jpg", digest=f"d{i}"))
            for i in range(count)
        ]

        with count_detection_embedding_selects(repository.connection) as counter:
            batched = repository.list_photos(limit=count)
        assert len(batched) == count
        # One chunked IN query for detections and one for embeddings.
        assert counter["n"] <= 2, counter["n"]

        # The legacy per-photo path hits both tables once per photo (2 * N).
        with count_detection_embedding_selects(repository.connection) as counter:
            [repository.photo_by_id(pid) for pid in ids]
        assert counter["n"] == 2 * count
    finally:
        repository.close()


def test_list_photos_chunks_ids_above_batch_limit(tmp_path: Path) -> None:
    """More than 500 photo ids are chunked; results stay identical to the per-photo path."""
    repository = Repository.open(tmp_path / "state.db")
    try:
        count = 520
        ids = [
            repository.upsert_photo(_photo(f"img_{i:06d}.jpg", digest=f"d{i}"))
            for i in range(count)
        ]
        per_photo = {pid: repository.photo_by_id(pid) for pid in ids}

        with count_detection_embedding_selects(repository.connection) as counter:
            batched = repository.list_photos(limit=count)
        assert len(batched) == count
        # 2 chunks x (detections + embeddings).
        assert counter["n"] == 4, counter["n"]

        by_id = {p.id: p for p in batched}
        assert set(by_id) == set(ids)
        for pid, photo in by_id.items():
            expected = per_photo[pid]
            assert detection_summary(photo) == detection_summary(expected)
            assert photo.embedding == expected.embedding
    finally:
        repository.close()
