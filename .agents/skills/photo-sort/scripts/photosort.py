#!/usr/bin/env python3
"""Deterministic photo sorter/grouper.

General-purpose tool to group photos from multiple sources into event folders.

Core model
----------
- A *master* source tree (default: the one containing date-prefixed subfolders,
  typically ``Camera``) holds curated events. Event folder names start with a
  date (``yyyy-mm-dd Title`` or ``yyyy-mm Title``). ``yyyy-00 ...`` folders
  (e.g. ``Sonstige``) have no window and are ignored as masters.
- An event window is ``[start, end]``: ``start`` from the folder name, ``end``
  the maximum capture date of the images inside (month-only folders span the
  whole month).
- **Loose master images** (directly in the master root, not yet in an event
  folder -- a normal, half-finished state) are clustered into new placeholder
  folders ``<start> Unbenannt`` next to the existing events. A loose image
  whose date already falls into an existing event window is moved into that
  event. The rest are split when any of these hold between consecutive photos
  (ordered by capture time):
  - capture-time gap > ``--master-gap`` days,
  - the cluster grows beyond ``--master-max-span`` days,
  - GPS distance > ``--master-gps-dist`` km (when both photos have GPS).
- A *secondary* source tree (e.g. ``Signal``) holds flat images whose capture
  date is in the filename. Each is assigned to the event whose window contains
  its date (narrowest window wins on overlap).
- Leftover secondary images (before/after/between events) go into monthly
  folders ``yyyy-mm`` at the top level of the root.

Safety
------
- ``group`` only writes a *plan* (JSON). Nothing is moved.
- ``apply`` defaults to a dry run; pass ``--yes`` to actually move.
- Moves never overwrite an existing destination (collision -> numeric suffix).
- Only paths inside the given root are touched. ``.aux`` folders are ignored.
- Re-running is idempotent: already-correct files are left in place.

Capture date extraction (priority)
-----------------------------------
1. Filename: ``PXL_YYYYMMDD_HHMMSS...``, ``IMG_YYYYMMDD_HHMMSS...``,
   ``signal-YYYY-MM-DD-HH-MM-SS...``, or any ``YYYY-MM-DD`` / ``YYYYMMDD``.
2. EXIF ``DateTimeOriginal`` / ``DateTimeDigitized`` (requires Pillow).
3. File mtime (last resort).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import statistics
import sys
import time
from dataclasses import dataclass, asdict, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable, Optional

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #

IMAGE_EXTS = {
    ".jpg", ".jpeg", ".png", ".heic", ".heif", ".gif", ".bmp", ".tiff",
    ".tif", ".webp", ".mp4", ".mov", ".m4v", ".avi", ".mkv",
}

RE_FOLDER_DATE = re.compile(r"^(\d{4})-(\d{2})(?:-(\d{2}))?")
RE_PXL = re.compile(r"PXL_(\d{4})(\d{2})(\d{2})(?:_(\d{2})(\d{2})(\d{2}))?", re.IGNORECASE)
RE_IMG = re.compile(r"IMG_(\d{4})(\d{2})(\d{2})(?:_(\d{2})(\d{2})(\d{2}))?", re.IGNORECASE)
RE_SIGNAL = re.compile(
    r"signal-(\d{4})-(\d{2})-(\d{2})(?:-(\d{2})-(\d{2})-(\d{2}))?", re.IGNORECASE)
RE_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
RE_COMPACT = re.compile(r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)")

DEFAULT_MASTER_GAP = 2       # days
DEFAULT_MASTER_MAX_SPAN = 14  # days
DEFAULT_MASTER_GPS_DIST = 100  # km; 0 disables GPS-based splitting
PLACEHOLDER = "Unbenannt"


# --------------------------------------------------------------------------- #
# Data model
# --------------------------------------------------------------------------- #

@dataclass
class Photo:
    path: str
    source: str
    date: str
    date_origin: str


@dataclass
class Event:
    name: str
    dir: str
    start: str
    end: str
    is_master: bool


@dataclass
class MoveOp:
    src: str
    dst: str
    reason: str


@dataclass
class Plan:
    root: str
    photos: int = 0
    events: list = field(default_factory=list)
    moves: list = field(default_factory=list)
    unassigned: list = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Date / GPS helpers
# --------------------------------------------------------------------------- #

def _valid(y: int, m: int, d: int) -> Optional[str]:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def _mk(y, mo, d, h, mi, s) -> Optional[datetime]:
    try:
        return datetime(int(y), int(mo), int(d), int(h or 0), int(mi or 0), int(s or 0))
    except ValueError:
        return None


def datetime_from_name(name: str) -> Optional[datetime]:
    for rx in (RE_PXL, RE_IMG, RE_SIGNAL):
        m = rx.search(name)
        if m:
            dt = _mk(m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), m.group(6))
            if dt:
                return dt
    m = RE_ISO.search(name)
    if m:
        dt = _mk(m.group(1), m.group(2), m.group(3), 0, 0, 0)
        if dt:
            return dt
    m = RE_COMPACT.search(name)
    if m:
        dt = _mk(m.group(1), m.group(2), m.group(3), 0, 0, 0)
        if dt:
            return dt
    return None


def date_from_name(name: str) -> Optional[str]:
    dt = datetime_from_name(name)
    return dt.date().isoformat() if dt else None


def date_from_exif(path: Path) -> Optional[str]:
    try:
        from PIL import Image, ExifTags
    except Exception:
        return None
    try:
        with Image.open(path) as im:
            exif = im.getexif()
            if not exif:
                return None
            for tag_name in ("DateTimeOriginal", "DateTimeDigitized", "DateTime"):
                val = exif.get(tag_name)
                if not val and hasattr(ExifTags, "IFD"):
                    for ifd_id in ExifTags.IFD.values():
                        try:
                            sub = exif.get_ifd(ifd_id)
                        except Exception:
                            continue
                        for k, v in sub.items():
                            if ExifTags.TAGS.get(k) == tag_name:
                                val = v
                                break
                        if val:
                            break
                if val:
                    m = re.match(r"(\d{4}):(\d{2}):(\d{2})", str(val))
                    if m:
                        iso = _valid(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                        if iso:
                            return iso
    except Exception:
        return None
    return None


def photo_date(path: Path) -> tuple[str, str]:
    iso = date_from_name(path.name)
    if iso:
        return iso, "filename"
    iso = date_from_exif(path)
    if iso:
        return iso, "exif"
    try:
        iso = datetime.fromtimestamp(path.stat().st_mtime).date().isoformat()
        return iso, "mtime"
    except OSError:
        return "1970-01-01", "mtime"


def _dms(deg, ref) -> Optional[float]:
    try:
        d = float(deg[0]) + float(deg[1]) / 60 + float(deg[2]) / 3600
        if ref in ("S", "W"):
            d = -d
        return d
    except Exception:
        return None


def gps_from_exif(path: Path) -> Optional[tuple[float, float]]:
    try:
        from PIL import Image, ExifTags
    except Exception:
        return None
    try:
        with Image.open(path) as im:
            exif = im.getexif()
            gps = exif.get_ifd(ExifTags.IFD.GPSInfo) if hasattr(ExifTags, "IFD") else None
        if gps:
            lat = _dms(gps.get(2), gps.get(1))
            lon = _dms(gps.get(4), gps.get(3))
            if lat is not None and lon is not None:
                return (lat, lon)
    except Exception:
        return None
    return None


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371.0
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


# --------------------------------------------------------------------------- #
# Scanning
# --------------------------------------------------------------------------- #

def is_image(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTS


def scan(root: Path, ignore_aux: bool = True) -> list[Photo]:
    photos: list[Photo] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dp = Path(dirpath)
        if ignore_aux:
            dirnames[:] = [d for d in dirnames if d != ".aux"]
        rel = dp.relative_to(root)
        source = rel.parts[0] if rel.parts else ""
        for fn in filenames:
            p = dp / fn
            if not is_image(p):
                continue
            iso, origin = photo_date(p)
            photos.append(Photo(str(p), source, iso, origin))
    return photos


# --------------------------------------------------------------------------- #
# Event window derivation
# --------------------------------------------------------------------------- #

def month_bounds(y: int, m: int) -> tuple[str, str]:
    start = date(y, m, 1)
    end = (date(y, m, 1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    return start.isoformat(), end.isoformat()


def _span(s: str, e: str) -> int:
    return date.fromisoformat(e).toordinal() - date.fromisoformat(s).toordinal()


def _narrowest(matches: list[Event]) -> Event:
    matches.sort(key=lambda e: (_span(e.start, e.end), e.start, e.name))
    return matches[0]


def derive_master_events(root: Path, photos: list[Photo],
                         ignore_aux: bool = True) -> tuple[str, list[Event]]:
    sources = sorted({p.source for p in photos})
    master_source = ""
    for src in sources:
        sdir = root / src
        if not sdir.is_dir():
            continue
        for child in sdir.iterdir():
            if child.is_dir() and child.name != ".aux" and RE_FOLDER_DATE.match(child.name):
                master_source = src
                break
        if master_source:
            break
    if not master_source:
        return "", []

    events: list[Event] = []
    sdir = root / master_source
    for child in sorted(sdir.iterdir()):
        if not child.is_dir() or child.name == ".aux":
            continue
        m = RE_FOLDER_DATE.match(child.name)
        if not m:
            continue
        y, mo = int(m.group(1)), int(m.group(2))
        d = m.group(3)
        if mo == 0:
            continue
        if d:
            start = _valid(y, mo, int(d))
            if not start:
                continue
            end = start
        else:
            start, end = month_bounds(y, mo)
        dates = [p.date for p in photos
                 if p.source == master_source and Path(p.path).parent == child]
        if dates:
            mn, mx = min(dates), max(dates)
            if mn < start:
                start = mn
            if mx > end:
                end = mx
        events.append(Event(child.name, str(child), start, end, True))
    return master_source, events


def cluster_loose_master(root: Path, photos: list[Photo], master_source: str,
                         existing: list[Event], gap_days: int, max_span: int,
                         gps_dist_km: float
                         ) -> tuple[list[Event], dict[str, tuple[str, str]]]:
    """Cluster loose master images into placeholder events.

    Returns (new_events, loose_map) where loose_map maps a loose photo path to
    (target_dir, reason).
    """
    if not master_source:
        return [], {}
    mroot = root / master_source
    loose = [p for p in photos
             if p.source == master_source and Path(p.path).parent == mroot]
    loose_map: dict[str, tuple[str, str]] = {}
    remaining: list[Photo] = []
    for p in loose:
        matches = [e for e in existing if e.start <= p.date <= e.end]
        if matches:
            loose_map[p.path] = (_narrowest(matches).dir, "master-window")
        else:
            remaining.append(p)

    items = []
    for p in remaining:
        dt = datetime_from_name(Path(p.path).name) or datetime.fromisoformat(p.date)
        gps = gps_from_exif(Path(p.path)) if gps_dist_km else None
        items.append((dt, p, gps))
    items.sort(key=lambda t: (t[0], t[1].path))

    clusters: list[list[tuple]] = []
    cur: list[tuple] = []
    prev_dt: Optional[datetime] = None
    prev_gps: Optional[tuple[float, float]] = None
    for dt, p, gps in items:
        split = False
        if cur:
            if (dt - cur[0][0]).days > max_span:
                split = True
            if prev_dt is not None and (dt - prev_dt).days > gap_days:
                split = True
            if gps_dist_km and gps and prev_gps and haversine_km(prev_gps, gps) > gps_dist_km:
                split = True
        if split and cur:
            clusters.append(cur)
            cur = []
        cur.append((dt, p, gps))
        if gps:
            prev_gps = gps
        prev_dt = dt
    if cur:
        clusters.append(cur)

    new_events: list[Event] = []
    for cl in clusters:
        start, end = cl[0][1].date, cl[-1][1].date
        name = f"{start} {PLACEHOLDER}"
        d = mroot / name
        new_events.append(Event(name, str(d), start, end, True))
        for _dt, p, _gps in cl:
            loose_map[p.path] = (str(d), "master-loose")
    return new_events, loose_map


def assign_secondary(photos: list[Photo], master_source: str,
                     events: list[Event]) -> tuple[dict[str, str], list[Photo]]:
    assignment: dict[str, str] = {}
    unassigned: list[Photo] = []
    for p in photos:
        if p.source == master_source:
            continue
        matches = [e for e in events if e.start <= p.date <= e.end]
        if matches:
            assignment[p.path] = _narrowest(matches).dir
        else:
            unassigned.append(p)
    return assignment, unassigned


def monthly_events(root: Path, unassigned: list[Photo],
                   monthly_parent: str) -> list[Event]:
    by_month: dict[str, list[Photo]] = {}
    for p in unassigned:
        by_month.setdefault(p.date[:7], []).append(p)
    events: list[Event] = []
    parent = root / monthly_parent if monthly_parent else root
    for ym in sorted(by_month):
        start, end = month_bounds(int(ym[:4]), int(ym[5:7]))
        events.append(Event(ym, str(parent / ym), start, end, False))
    return events


# --------------------------------------------------------------------------- #
# Plan building
# --------------------------------------------------------------------------- #

def collision_free(dst: Path, used: set[str]) -> str:
    if not dst.exists() and str(dst) not in used:
        return str(dst)
    stem, suf = dst.stem, dst.suffix
    i = 1
    while True:
        cand = dst.with_name(f"{stem}_{i}{suf}")
        if not cand.exists() and str(cand) not in used:
            return str(cand)
        i += 1


def _make_move(src: str, target_dir: str, reason: str, used: set[str]) -> MoveOp:
    dst = Path(target_dir) / Path(src).name
    dst_s = collision_free(dst, used)
    used.add(dst_s)
    return MoveOp(src=src, dst=dst_s, reason=reason)


def build_plan(root: Path, monthly_parent: str = "",
               ignore_aux: bool = True,
               master_gap: int = DEFAULT_MASTER_GAP,
               master_max_span: int = DEFAULT_MASTER_MAX_SPAN,
               master_gps_dist: float = DEFAULT_MASTER_GPS_DIST) -> Plan:
    photos = scan(root, ignore_aux=ignore_aux)
    master_source, existing = derive_master_events(root, photos, ignore_aux=ignore_aux)
    new_events, loose_map = cluster_loose_master(
        root, photos, master_source, existing, master_gap, master_max_span,
        master_gps_dist)
    signal_events = existing + new_events
    assignment, unassigned = assign_secondary(photos, master_source, signal_events)
    m_events = monthly_events(root, unassigned, monthly_parent)
    all_events = existing + new_events + m_events

    plan = Plan(root=str(root), photos=len(photos))
    plan.events = [asdict(e) for e in all_events]

    used: set[str] = set()
    moves: list[MoveOp] = []

    # 1) Loose master images -> existing event or new placeholder cluster.
    for p in photos:
        if p.source == master_source and Path(p.path).parent == root / master_source:
            tgt = loose_map.get(p.path)
            if tgt is None:
                plan.unassigned.append(p.path)
                continue
            if Path(p.path).parent == Path(tgt[0]):
                continue  # already in place (idempotent re-run)
            moves.append(_make_move(p.path, tgt[0], tgt[1], used))

    # 2) Secondary images -> event window or monthly folder.
    for p in photos:
        if p.source == master_source:
            continue
        target_dir = assignment.get(p.path)
        reason = "event-window"
        if target_dir is None:
            ev = next((e for e in m_events if e.name == p.date[:7]), None)
            if ev is None:
                plan.unassigned.append(p.path)
                continue
            target_dir = ev.dir
            reason = "monthly"
        if Path(p.path).parent == Path(target_dir):
            continue  # already in place (idempotent re-run)
        moves.append(_make_move(p.path, target_dir, reason, used))

    plan.moves = [asdict(m) for m in moves]
    return plan


# --------------------------------------------------------------------------- #
# Apply
# --------------------------------------------------------------------------- #

def apply_plan(plan: Plan, do_move: bool) -> tuple[int, int, list[str]]:
    moved = skipped = 0
    errors: list[str] = []
    for m in plan.moves:
        src, dst = Path(m["src"]), Path(m["dst"])
        if not src.exists():
            skipped += 1
            continue
        if do_move:
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                if dst.exists():
                    skipped += 1
                    continue
                shutil.move(str(src), str(dst))
                moved += 1
            except Exception as e:  # noqa: BLE001
                errors.append(f"{src}: {e}")
        else:
            moved += 1
    return moved, skipped, errors


# --------------------------------------------------------------------------- #
# Title suggestion (optional, needs GPS)
# --------------------------------------------------------------------------- #

def suggest_titles(root: Path, limit_per_event: int = 3) -> dict:
    result: dict = {}
    by_dir: dict[str, list[Path]] = {}
    for p in scan(root):
        by_dir.setdefault(str(Path(p.path).parent), []).append(Path(p.path))
    for d, files in by_dir.items():
        coords = []
        for f in files[:limit_per_event]:
            g = gps_from_exif(f)
            if g:
                coords.append([round(g[0], 5), round(g[1], 5)])
        result[d] = {"gps": coords, "hint": None}
    return result



# --------------------------------------------------------------------------- #
# Place-based naming (optional, needs geopy + network)
# --------------------------------------------------------------------------- #

def _reverse_geocode(lat: float, lon: float, timeout: int = 15):
    """Return (city, region, country) for a coordinate via Nominatim/OSM."""
    from geopy.geocoders import Nominatim
    geo = Nominatim(user_agent="photo-sort/1.0 (photo organization)", timeout=timeout)
    loc = geo.reverse((lat, lon), exactly_one=True, language="de")
    addr = loc.raw.get("address", {}) if loc else {}
    city = (addr.get("city") or addr.get("town") or addr.get("village")
            or addr.get("municipality") or addr.get("county"))
    region = addr.get("state") or addr.get("region") or addr.get("province")
    country = addr.get("country")
    return city, region, country


def build_place_name(start: str, city, region, country,
                     omit_regions: set[str], keep_country: bool) -> str:
    parts = [city] if city else []
    if region and region not in omit_regions:
        parts.append(region)
    if keep_country and country:
        parts.append(country)
    deduped = []
    for x in parts:
        if not deduped or deduped[-1] != x:
            deduped.append(x)
    place = " - ".join(deduped)
    return f"{start} {place}" if place else f"{start} {PLACEHOLDER}"


def _folder_coords(folder: Path, sample: int) -> Optional[tuple[float, float]]:
    coords = []
    for f in sorted(folder.iterdir()):
        if f.suffix.lower() not in IMAGE_EXTS:
            continue
        g = gps_from_exif(f)
        if g:
            coords.append(g)
        if len(coords) >= sample:
            break
    if not coords:
        return None
    return (statistics.median(c[0] for c in coords),
            statistics.median(c[1] for c in coords))


def suggest_names(root: Path, apply: bool = False, all_folders: bool = False,
                  omit_region: str = "Sachsen", keep_country: bool = False,
                  sample: int = 25, delay: float = 1.1) -> list[dict]:
    """Preview (or apply) place-based names for placeholder event folders."""
    omit_regions = {r.strip() for r in omit_region.split(",") if r.strip()}
    master_source = ""
    for src in sorted(d for d in root.iterdir() if d.is_dir()):
        for child in src.iterdir():
            if child.is_dir() and child.name != ".aux" and RE_FOLDER_DATE.match(child.name):
                master_source = src.name
                break
        if master_source:
            break
    if not master_source:
        return []
    mroot = root / master_source
    folders = []
    for child in sorted(mroot.iterdir()):
        if not child.is_dir() or child.name == ".aux":
            continue
        if not RE_FOLDER_DATE.match(child.name):
            continue
        if all_folders or PLACEHOLDER in child.name:
            folders.append(child)

    results = []
    for folder in folders:
        start = folder.name.split(" ")[0]
        coord = _folder_coords(folder, sample)
        if coord is None:
            results.append({"folder": folder.name, "new": folder.name, "gps": None})
            continue
        try:
            city, region, country = _reverse_geocode(coord[0], coord[1])
            new_name = build_place_name(start, city, region, country,
                                        omit_regions, keep_country)
        except Exception as e:  # noqa: BLE001
            results.append({"folder": folder.name, "new": folder.name,
                            "gps": [round(coord[0], 5), round(coord[1], 5)],
                            "error": str(e)})
            time.sleep(delay)
            continue
        new_path = folder.with_name(new_name)
        if apply and new_name != folder.name:
            if new_path.exists():
                i = 1
                while new_path.exists():
                    new_path = folder.with_name(f"{new_name}_{i}")
                    i += 1
            folder.rename(new_path)
        results.append({"folder": folder.name, "new": new_name,
                        "gps": [round(coord[0], 5), round(coord[1], 5)]})
        time.sleep(delay)  # Nominatim usage policy: <= 1 request/second
    return results

# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def cmd_scan(args) -> int:
    root = Path(args.root).resolve()
    photos = scan(root, ignore_aux=not args.include_aux)
    if args.json:
        print(json.dumps([asdict(p) for p in photos], indent=2))
    else:
        for p in sorted(photos, key=lambda x: x.date):
            print(f"{p.date}\t{p.date_origin}\t{p.source}\t{p.path}")
        print(f"# {len(photos)} photos", file=sys.stderr)
    return 0


def cmd_group(args) -> int:
    root = Path(args.root).resolve()
    plan = build_plan(root, monthly_parent=args.monthly_parent,
                      ignore_aux=not args.include_aux, master_gap=args.master_gap,
                      master_max_span=args.master_max_span,
                      master_gps_dist=args.master_gps_dist)
    out = Path(args.out) if args.out else Path("photosort-plan.json")
    out.write_text(json.dumps(asdict(plan), indent=2, ensure_ascii=False))
    print(f"photos={plan.photos} events={len(plan.events)} "
          f"moves={len(plan.moves)} unassigned={len(plan.unassigned)} "
          f"gap={args.master_gap} max_span={args.master_max_span} "
          f"gps_dist={args.master_gps_dist}")
    print(f"plan written to {out}")
    return 0


def cmd_apply(args) -> int:
    plan = Plan(**json.loads(Path(args.plan).read_text()))
    do_move = bool(args.yes)
    moved, skipped, errors = apply_plan(plan, do_move)
    mode = "MOVED" if do_move else "DRY-RUN (planned)"
    print(f"{mode}: {moved}  skipped={skipped}  errors={len(errors)}")
    for e in errors:
        print(f"  ERROR {e}", file=sys.stderr)
    return 0 if not errors else 1


def cmd_title(args) -> int:
    root = Path(args.root).resolve()
    print(json.dumps(suggest_titles(root, args.limit), indent=2, ensure_ascii=False))
    return 0


def cmd_names(args) -> int:
    root = Path(args.root).resolve()
    res = suggest_names(root, apply=args.apply, all_folders=args.all,
                        omit_region=args.omit_region, keep_country=args.keep_country,
                        sample=args.sample, delay=args.delay)
    for r in res:
        tag = "RENAME" if (args.apply and r["folder"] != r["new"]) else "preview"
        print(f"{tag:8} {r['folder']}  ->  {r['new']}")
    print(f"# {len(res)} folders", file=sys.stderr)
    return 0


def main(argv: Optional[Iterable[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Deterministic photo sorter/grouper")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan", help="list photos with capture dates")
    s.add_argument("root")
    s.add_argument("--json", action="store_true")
    s.add_argument("--include-aux", action="store_true")
    s.set_defaults(func=cmd_scan)

    g = sub.add_parser("group", help="build a move plan (no changes)")
    g.add_argument("root")
    g.add_argument("--out", default=None)
    g.add_argument("--monthly-parent", default="")
    g.add_argument("--master-gap", type=int, default=DEFAULT_MASTER_GAP,
                   help="max days between loose master photos before a new event")
    g.add_argument("--master-max-span", type=int, default=DEFAULT_MASTER_MAX_SPAN,
                   help="force a new loose-master event when a cluster exceeds this many days")
    g.add_argument("--master-gps-dist", type=float, default=DEFAULT_MASTER_GPS_DIST,
                   help="split loose-master cluster when GPS distance exceeds N km (0 disables)")
    g.add_argument("--include-aux", action="store_true")
    g.set_defaults(func=cmd_group)

    a = sub.add_parser("apply", help="execute a plan (dry-run unless --yes)")
    a.add_argument("plan")
    a.add_argument("--yes", action="store_true")
    a.set_defaults(func=cmd_apply)

    t = sub.add_parser("title", help="suggest titles from GPS (best-effort)")
    t.add_argument("root")
    t.add_argument("--limit", type=int, default=3)
    t.set_defaults(func=cmd_title)

    n = sub.add_parser("names", help="preview/apply place-based folder names (GPS)")
    n.add_argument("root")
    n.add_argument("--apply", action="store_true", help="actually rename (default: preview)")
    n.add_argument("--all", action="store_true", help="process all dated master folders, not just placeholders")
    n.add_argument("--omit-region", default="Sachsen", help="comma-separated regions to drop (default: Sachsen)")
    n.add_argument("--keep-country", action="store_true", help="keep the country (dropped by default)")
    n.add_argument("--sample", type=int, default=25, help="GPS samples per folder")
    n.add_argument("--delay", type=float, default=1.1, help="seconds between geocoding requests")
    n.set_defaults(func=cmd_names)

    args = ap.parse_args(list(argv) if argv is not None else None)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
