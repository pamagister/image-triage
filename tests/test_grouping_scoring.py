"""Phase 3 tests: similarity grouping, event detection, scoring and ratings."""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import imagehash
import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from image_triage.cli.app import app
from image_triage.core.models import BlurKind, Metrics, Override, OverrideSource, Photo
from image_triage.core.settings import load_settings
from image_triage.grouping.events import detect_events
from image_triage.grouping.similarity import group_photos
from image_triage.scoring.score import (
    adjust_score_for_keep,
    apply_overrides,
    rate_photos,
    score_photo,
)

T0 = datetime(2024, 1, 1, 12, 0, tzinfo=UTC)


def _hash(bits: list[int]) -> str:
    array = np.zeros(64, bool)
    array[bits] = True
    return str(imagehash.ImageHash(array.reshape(8, 8)))


def _photo(
    name: str,
    *,
    taken: datetime = T0,
    phash: str = "",
    digest: str = "",
    embedding: list[float] | None = None,
    gps: tuple[float, float] | None = None,
    **metrics: float,
) -> Photo:
    return Photo(
        path=name,
        digest=digest or name,
        phash=phash,
        taken=taken,
        gps_lat=gps[0] if gps else None,
        gps_lon=gps[1] if gps else None,
        embedding=embedding,
        metrics=Metrics(**metrics),
    )


def test_grouping_joins_duplicates_and_close_series() -> None:
    settings = load_settings(None)
    photos = [
        _photo("a.jpg", taken=T0, phash=_hash([]), digest="same"),
        _photo("b.jpg", taken=T0 + timedelta(days=2), phash=_hash(list(range(40))), digest="same"),
        _photo("c.jpg", taken=T0 + timedelta(seconds=2), phash=_hash([1, 2])),
        _photo("d.jpg", taken=T0 + timedelta(minutes=30), phash=_hash(list(range(30)))),
    ]
    groups = group_photos(photos, settings.similarity)
    assert groups[0] == groups[1]
    assert groups[0] == groups[2]
    assert groups[3] != groups[0]


def test_grouping_uses_embedding_similarity() -> None:
    settings = load_settings(None)
    photos = [
        _photo("a.jpg", taken=T0, phash=_hash([]), embedding=[1.0, 0.0]),
        _photo(
            "b.jpg",
            taken=T0 + timedelta(seconds=1),
            phash=_hash(list(range(30))),
            embedding=[1.0, 0.0],
        ),
        _photo(
            "c.jpg",
            taken=T0 + timedelta(seconds=2),
            phash=_hash(list(range(30, 60))),
            embedding=[0.0, 1.0],
        ),
    ]
    assert group_photos(photos, settings.similarity) == [1, 1, 2]


def test_events_split_on_time_day_and_gps() -> None:
    photos = [
        _photo("a.jpg", taken=T0, gps=(50.0, 8.0)),
        _photo("b.jpg", taken=T0 + timedelta(minutes=5), gps=(50.001, 8.0)),
        _photo("c.jpg", taken=T0 + timedelta(hours=6), gps=(50.0, 8.0)),
        _photo("d.jpg", taken=T0 + timedelta(hours=7), gps=(51.0, 8.0)),
    ]
    for index, photo in enumerate(photos, start=1):
        photo.id = index
    events, assignments = detect_events(photos, gap_s=4 * 3600, gps_jump_km=50)
    assert len(events) == 3
    assert [event.photo_count for event in events] == [2, 1, 1]
    assert events[1].source == "time"
    assert events[2].source == "gps"
    assert len(assignments) == 4


def test_score_is_deterministic_and_blurred_photos_are_gated() -> None:
    settings = load_settings(None)
    sharp = _photo(
        "sharp.jpg",
        sharpness=0.8,
        composition=0.7,
        aesthetic=0.6,
        subject_score=0.5,
        subject_rarity=0.5,
    )
    blurry = _photo(
        "blurry.jpg",
        sharpness=0.05,
        blur_kind=BlurKind.MOTION,
        blur_confidence=0.9,
        composition=0.7,
        aesthetic=0.6,
    )
    first = score_photo(sharp, settings)
    second = score_photo(sharp, settings)
    assert first.score == second.score
    assert 0.0 <= first.score <= 1.0
    assert score_photo(blurry, settings).blurry is True
    assert score_photo(blurry, settings).score < first.score


def test_low_sharpness_alone_does_not_gate_but_real_blur_does() -> None:
    """Shallow depth of field is not a defect; actual motion/defocus blur still gates."""
    settings = load_settings(None)
    bokeh = _photo(
        "bokeh.jpg",
        sharpness=0.02,
        sharpness_subject=0.85,
        composition=0.7,
        aesthetic=0.6,
        subject_score=0.5,
    )
    motion = _photo(
        "motion.jpg",
        sharpness=0.02,
        sharpness_subject=0.02,
        blur_kind=BlurKind.MOTION,
        blur_confidence=0.9,
        composition=0.7,
        aesthetic=0.6,
    )
    low_confidence = _photo(
        "soft.jpg",
        sharpness=0.02,
        sharpness_subject=0.02,
        blur_kind=BlurKind.DEFOCUS,
        blur_confidence=0.2,
        composition=0.7,
        aesthetic=0.6,
    )

    assert score_photo(bokeh, settings).blurry is False
    assert score_photo(motion, settings).blurry is True
    assert score_photo(low_confidence, settings).blurry is False
    assert score_photo(motion, settings).score < score_photo(bokeh, settings).score


def test_rating_rules() -> None:
    settings = load_settings(None)
    photos = [
        _photo("best.jpg", sharpness=0.95, composition=0.9, aesthetic=0.9),
        _photo("second.jpg", sharpness=0.8, composition=0.6, aesthetic=0.6),
        _photo("blurry.jpg", sharpness=0.01, blur_kind=BlurKind.DEFOCUS, blur_confidence=0.9),
        _photo("weak.jpg", sharpness=0.3, composition=0.2, aesthetic=0.2),
    ]
    for photo in photos:
        photo.group_id = 1
    rate_photos(photos, settings)
    by_name = {photo.path: photo.rating for photo in photos}
    assert by_name["best.jpg"] == 5
    assert by_name["second.jpg"] == 2
    assert by_name["blurry.jpg"] == 1
    assert by_name["weak.jpg"] == 2


def test_soft_overrides_influence_rating_and_score() -> None:
    photo = _photo(
        "a.jpg",
        sharpness=0.5,
        composition=0.5,
        aesthetic=0.5,
    )
    photo.id = 1
    photo.score = 0.5
    photo.rating = 3
    apply_overrides(
        [photo],
        [Override(1, rating=5, keep=True, source=OverrideSource.GUI)],
    )
    assert photo.rating == 5
    assert photo.score == pytest.approx(0.55)


def test_adjust_score_for_keep_bonus_penalty_cap_floor() -> None:
    """keep True/False adjust the score with cap/floor; keep None is a no-op."""
    photo = _photo("a.jpg", sharpness=0.5, composition=0.5, aesthetic=0.5)
    photo.id = 1
    photo.score = 0.5

    adjust_score_for_keep(photo, None)
    assert photo.score == pytest.approx(0.5)  # keep None: unchanged

    adjust_score_for_keep(photo, True)
    assert photo.score == pytest.approx(0.55)  # +0.05

    photo.score = 0.97
    adjust_score_for_keep(photo, True)
    assert photo.score == pytest.approx(1.0)  # capped at 1.0

    photo.score = 0.05
    adjust_score_for_keep(photo, False)
    assert photo.score == pytest.approx(0.0)  # floored at 0.0

    photo.score = 0.5
    adjust_score_for_keep(photo, False)
    assert photo.score == pytest.approx(0.4)  # -0.10


def test_score_cli_after_analyze(photo_dir: Path, tmp_path: Path) -> None:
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
    analyzed = runner.invoke(app, ["analyze", "--json", "--config", str(config)])
    assert analyzed.exit_code == 0, analyzed.output
    result = runner.invoke(app, ["score", "--json", "--config", str(config)])
    assert result.exit_code == 0, result.output
    summary = json.loads(result.output)
    assert summary["count"] == 4
    assert summary["groups"] >= 1
    assert summary["events"] >= 1
    assert len(summary["top"]) == 4


def test_grouping_burst_duplicate_hash_embedding_unrelated() -> None:
    """Regression test: group_photos keeps previous semantics on a burst.

    The burst contains digest duplicates (a/b), a hash-close pair (c/d), an
    embedding-close pair (a/e via cosine similarity), an unrelated photo with
    a zero-norm embedding (z), and pairs matching on neither signal. Expected
    group ids are derived from the previous algorithm's semantics and must be
    identical after the pre-normalization + same-component-skip optimization.
    """
    settings = load_settings(None)
    left_bits = list(range(0, 32))
    right_bits = list(range(32, 64))
    photos = [
        _photo("a.jpg", taken=T0, digest="dup", phash=_hash(left_bits), embedding=[1.0, 0.0]),
        _photo("b.jpg", taken=T0, digest="dup", phash=_hash(left_bits)),
        _photo("c.jpg", taken=T0, phash=_hash(right_bits)),
        _photo("d.jpg", taken=T0, phash=_hash(right_bits + [1])),
        _photo(
            "e.jpg",
            taken=T0,
            phash=_hash(list(range(32, 40))),
            embedding=[1.0, 0.001],
        ),
        _photo(
            "z.jpg",
            taken=T0,
            phash=_hash(list(range(16, 48))),
            embedding=[0.0, 0.0],
        ),
    ]
    assert group_photos(photos, settings.similarity) == [1, 1, 2, 2, 1, 3]


def test_grouping_inner_loop_pre_normalizes_norms(monkeypatch: pytest.MonkeyPatch) -> None:
    """Smoke/benchmark check: N=600 in-window photos.

    All photos carry an embedding and all pairwise hash distances exceed the
    threshold, so the previous algorithm would evaluate the embedding norm
    product once per candidate pair (~360k norm calls). The optimized version
    pre-normalizes once per photo (600 norm calls). Grouping is deterministic:
    embedding axes repeat every 128 photos, so each axis class forms one
    group and all cross-axis pairs stay separate. No wall-clock assertion is
    made in CI; the norm-call counter proves the complexity change and the
    explicit ids prove identical grouping.
    """
    from image_triage.grouping import similarity as similarity_module

    settings = load_settings(None)
    count = 600
    rng = random.Random(20261209)
    used_hashes: list[int] = []
    phashes: list[str] = []
    for _ in range(count):
        while True:
            candidate = rng.getrandbits(64)
            if all((candidate ^ previous).bit_count() > 12 for previous in used_hashes):
                used_hashes.append(candidate)
                break
        bits = np.zeros(64, dtype=bool)
        for bit in range(64):
            bits[bit] = (candidate >> bit) & 1
        phashes.append(str(imagehash.ImageHash(bits.reshape(8, 8))))

    photos = [
        _photo(
            f"{index:04d}.jpg",
            taken=T0,
            phash=phashes[index],
            embedding=[1.0 if axis == index % 128 else 0.0 for axis in range(128)],
        )
        for index in range(count)
    ]

    norm_calls = 0
    original_norm = np.linalg.norm

    def counting_norm(x: object, *args: object, **kwargs: object) -> float:
        nonlocal norm_calls
        norm_calls += 1
        return original_norm(x, *args, **kwargs)

    monkeypatch.setattr(similarity_module.np.linalg, "norm", counting_norm)

    groups = group_photos(photos, settings.similarity)

    assert norm_calls == count  # O(n) pre-normalization, not O(n * window)
    assert groups == [(index % 128) + 1 for index in range(count)]
