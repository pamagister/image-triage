"""Export selected originals without ever modifying the source files."""

from __future__ import annotations

import os
import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from image_triage.core.models import ExportMode, Photo
from image_triage.io.scan import RAW_EXTENSIONS

_RERENDER_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}


def _source(photo: Photo, input_root: Path) -> Path:
    """Original file path for a photo, using its stored location when known."""
    if photo.root_path:
        return Path(photo.root_path) / photo.path
    return input_root / photo.path


def _flat_target(output_root: Path, source_name: str, used: set[str]) -> Path:
    """Deterministic, collision-free flat target using ``name_1`` suffixes."""
    stem = Path(source_name).stem
    suffix = Path(source_name).suffix
    candidate = source_name
    index = 1
    while candidate in used:
        candidate = f"{stem}_{index}{suffix}"
        index += 1
    used.add(candidate)
    return output_root / candidate


def _tree_target(output_root: Path, relative: str, root_path: str, used: set[str]) -> Path:
    """Reconstruct the relative folder tree; disambiguate identical relative paths."""
    relative_path = Path(relative)
    parts = relative_path.parts
    if len(parts) > 1 and len({root_path}) > 0:
        # Two roots can contain the same relative path. Prefer the relative tree and only
        # disambiguate when a collision actually occurs.
        pass
    candidate = relative_path.as_posix()
    if candidate in used:
        stem = relative_path.stem
        suffix = relative_path.suffix
        parent = relative_path.parent.as_posix()
        index = 1
        while True:
            name = f"{stem}_{index}{suffix}"
            candidate = f"{parent}/{name}" if parent not in {"", "."} else name
            if candidate not in used:
                break
            index += 1
    used.add(candidate)
    return output_root / candidate


def _rerender(source: Path, target: Path, max_long_edge: int | None, quality: int) -> None:
    """Write a JPEG re-render, preserving EXIF and ICC and applying orientation."""
    with Image.open(source) as image:
        exif = image.info.get("exif")
        icc = image.info.get("icc_profile")
        image = ImageOps.exif_transpose(image)
        if max_long_edge is not None:
            image.thumbnail((max_long_edge, max_long_edge), Image.Resampling.LANCZOS)
        if image.mode not in {"RGB", "L"}:
            image = image.convert("RGB")
        target.parent.mkdir(parents=True, exist_ok=True)
        save_kwargs = {"quality": quality, "optimize": True}
        if exif:
            save_kwargs["exif"] = exif
        if icc:
            save_kwargs["icc_profile"] = icc
        image.save(target, "JPEG", **save_kwargs)


@dataclass(slots=True)
class ExportPlanEntry:
    """One planned export action.

    ``source`` is the original file, ``target`` the path it would be written to, and
    ``action`` one of ``copy``, ``hardlink``, ``symlink``, ``rerender`` or ``exists``
    (the target already exists and a real export would skip writing it).
    """

    source: Path
    target: Path
    action: str


def _iter_export_entries(
    photos: list[Photo],
    input_root: Path,
    output_root: Path,
    *,
    layout: str = "flat",
    rerender: bool = False,
) -> Iterator[tuple[Photo, Path, Path, bool, Path]]:
    """Yield ``(photo, source, target, render, pre_render_target)`` per photo.

    Shared by :func:`export_photos` and :func:`plan_export` so both resolve identical
    targets. Collision naming and the rerender ``.jpg`` suffix switch are resolved here
    once and perform no filesystem writes. ``pre_render_target`` is the
    collision-resolved target before the rerender suffix switch; real export
    short-circuits on it first, so the plan must check it first to keep plan and real
    export identical.
    """
    used_flat: set[str] = set()
    used_tree: set[str] = set()
    for photo in sorted(photos, key=lambda item: (item.root_path, item.path)):
        source = _source(photo, input_root)
        if layout == "tree":
            target = _tree_target(output_root, photo.path, photo.root_path, used_tree)
        else:
            target = _flat_target(output_root, Path(photo.path).name, used_flat)
        pre_render_target = target
        render = rerender and source.suffix.lower() not in RAW_EXTENSIONS
        if render and target.suffix.lower() != ".jpg":
            target = target.with_suffix(".jpg")
        yield photo, source, target, render, pre_render_target


def plan_export(
    photos: list[Photo],
    input_root: Path,
    output_root: Path,
    mode: ExportMode,
    *,
    layout: str = "flat",
    rerender: bool = False,
    max_long_edge: int | None = None,
    jpeg_quality: int = 85,
) -> list[ExportPlanEntry]:
    """Plan an export without writing anything.

    Mirrors :func:`export_photos` target resolution exactly (collision naming and the
    rerender ``.jpg`` suffix switch) but performs no filesystem writes: no ``mkdir``, no
    copies, no links. Existing targets are still listed with ``action`` set to
    ``exists`` (a real export would skip writing them). Returned ``source``/``target``
    pairs match what a real export into ``output_root`` would write.
    """
    entries: list[ExportPlanEntry] = []
    for _photo, source, target, render, pre_render_target in _iter_export_entries(
        photos, input_root, output_root, layout=layout, rerender=rerender
    ):
        if pre_render_target.exists():
            entries.append(
                ExportPlanEntry(source=source, target=pre_render_target, action="exists")
            )
            continue
        if render:
            if target.exists():
                entries.append(ExportPlanEntry(source=source, target=target, action="exists"))
                continue
            action = "rerender"
        else:
            action = mode.value
        entries.append(ExportPlanEntry(source=source, target=target, action=action))
    return entries


def export_photos(
    photos: list[Photo],
    input_root: Path,
    output_root: Path,
    mode: ExportMode,
    *,
    layout: str = "flat",
    rerender: bool = False,
    max_long_edge: int | None = None,
    jpeg_quality: int = 85,
) -> list[Path]:
    """Copy or link selected photos into ``output_root``.

    Flat layout writes one directory and resolves file-name collisions with ``_1``,
    ``_2`` suffixes. Tree layout reconstructs each location's relative path. Re-rendering
    forces copy mode because a link cannot point at newly rendered pixels. RAW files are
    never re-rendered.
    """
    output_root.mkdir(parents=True, exist_ok=True)
    exported: list[Path] = []
    for _photo, source, target, render, pre_render_target in _iter_export_entries(
        photos, input_root, output_root, layout=layout, rerender=rerender
    ):
        if pre_render_target.exists():
            exported.append(pre_render_target)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if render:
            if target.exists():
                exported.append(target)
                continue
            _rerender(source, target, max_long_edge, jpeg_quality)
        elif mode is ExportMode.COPY:
            shutil.copy2(source, target)
        elif mode is ExportMode.HARDLINK:
            os.link(source, target)
        elif mode is ExportMode.SYMLINK:
            os.symlink(source.resolve(), target)
        else:  # pragma: no cover - guarded by the enum
            raise ValueError(f"unknown export mode: {mode}")
        exported.append(target)
    return exported
