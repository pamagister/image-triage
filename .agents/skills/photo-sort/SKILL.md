---
name: photo-sort
description: Group and sort photos from multiple sources into dated event folders. Use when the user wants to organize a photo library, merge a flat image dump (e.g. Signal exports) into curated camera events, or cluster loose photos by capture date. Moves files (no copy) within a root, plan-first and idempotent.
---

# Photo Sort / Group

Use this skill to organize photos into event folders by capture date. It is
general-purpose: point it at any root directory.

## Model

- **Master source**: the source tree (default: the one containing date-prefixed
  subfolders, typically `Camera`) that holds the curated events. Folder names
  start with a date: `yyyy-mm-dd Title` or `yyyy-mm Title`. `yyyy-00 ...`
  folders (e.g. `Sonstige`) have no window and are ignored as masters.
- **Event window** = `[start, end]`. `start` comes from the folder name; `end`
  is the maximum capture date of the images inside the folder (month-only
  folders span the whole month).
- **Loose master images** (directly in the master root, not yet in any event
  folder — a normal, half-finished state) are clustered into new placeholder
  folders `<start> Unbenannt` right next to the existing events:
  - a loose image whose date already falls into an existing event window is
    moved into that event;
  - the rest are split when **any** of these hold between consecutive photos
    (ordered by capture time): a capture-time gap > `--master-gap` days, a GPS
    jump > `--master-gps-dist` km (when both photos have GPS), or the cluster
    growing beyond `--master-max-span` days (keeps near-continuous libraries
    from becoming one giant blob).
- **Secondary sources** (e.g. `Signal`): flat images whose capture date is in
  the filename. Each is assigned to the event whose window contains its date
  (narrowest window wins on overlap).
- **Leftovers** (secondary images before/after/between events) go into monthly
  folders `yyyy-mm` at the top level of the root.

## Capture date extraction (priority)

1. Filename: `PXL_YYYYMMDD_...`, `IMG_YYYYMMDD_...`, `signal-YYYY-MM-DD-...`,
   or any `YYYY-MM-DD` / `YYYYMMDD` token.
2. EXIF `DateTimeOriginal` / `DateTimeDigitized` (needs Pillow).
3. File mtime (last resort).

## Procedure

All commands use `scripts/photosort.py` (Python 3, Pillow optional).

1. **Inspect** — list what was found and how dates were read:
   ```bash
   python3 scripts/photosort.py scan <ROOT>
   ```
2. **Plan only** — build a move plan, change nothing:
   ```bash
   python3 scripts/photosort.py group <ROOT> --out plan.json
   ```
   Review `plan.json`: the `events` list (windows + master flag) and `moves`
   (src -> dst, reason `master-loose` | `master-window` | `event-window` |
   `monthly`). Check `unassigned` is empty. Tune `--master-gap` /
   `--master-gps-dist` / `--master-max-span` and re-run until the clusters look
   right.
3. **Dry-run apply** — see what would move without moving:
   ```bash
   python3 scripts/photosort.py apply plan.json
   ```
4. **Apply for real** — only after the plan looks right:
   ```bash
   python3 scripts/photosort.py apply plan.json --yes
   ```
5. **Verify** — re-run `scan` and compare counts; confirm no file was lost.
6. **Name (optional)** — replace `Unbenannt` placeholders with place names:
   ```bash
   python3 scripts/photosort.py names <ROOT>            # preview only
   python3 scripts/photosort.py names <ROOT> --apply    # actually rename
   ```

## Options

- `--master-gap N` (default 2): split loose master photos when the capture
  date differs by more than N days (N=2 -> a new event after 2 empty days).
- `--master-gps-dist N` (default 100): split when the GPS distance between
  consecutive photos exceeds N km (0 disables GPS-based splitting).
- `--master-max-span N` (default 14): force a new loose-master event when a
  cluster exceeds N days.
- `--monthly-parent <subdir>`: put leftover `yyyy-mm` folders under a subdir
  instead of the root top level.
- `--include-aux`: include `.aux` folders (ignored by default).
- `title <ROOT> [--limit N]`: best-effort title hints from GPS coordinates
  (needs Pillow; does not require image-triage models).
- `names <ROOT> [--apply] [--all] [--omit-region R] [--keep-country]`:
  reverse-geocode each placeholder folder's median GPS via geopy/Nominatim and
  build `yyyy-mm-dd City - Region`. Country is dropped by default; regions in
  `--omit-region` (default `Sachsen`) are dropped. Preview unless `--apply`.
  Requires `geopy` and network access; rate-limited to <=1 request/second.

## Safety rules

- **Plan first, always.** `group` never moves anything.
- `apply` is a **dry run by default**; `--yes` is required to move.
- Moves **never overwrite**; a colliding name gets a numeric suffix.
- Only paths **inside `<ROOT>`** are touched. `.aux` is ignored by default.
- **Idempotent**: re-running leaves already-correct files in place. Note that
  once loose master images are moved into placeholder folders, changing
  `--master-max-span` requires moving them back to the master root first.
- Master images already inside event folders are never moved; only loose
  master images and secondary sources are.
- Verify counts before and after a real apply.

## Place-based folder names

`names` turns `yyyy-mm-dd Unbenannt` placeholders into readable names using the
median GPS position of each folder (Pillow reads EXIF GPS; geopy + Nominatim/OSM
reverse-geocode). Output format is `yyyy-mm-dd City - Region` with a normal
hyphen. The country is omitted by default (and `--omit-region`, default
`Sachsen`, drops that region too) — suitable for a home region where the country
is obvious. Use `--keep-country` to keep it and `--all` to process every dated
master folder, not just placeholders. Always preview first; add `--apply` to
rename. geopy is optional: install with `pip install --user geopy`.

## Optional: image analysis for titles

For better folder titles, `image-triage` (https://github.com/pamagister/image-triage)
can score/analyze a few sample images per event, and GPS can hint the country.
This is optional and only worth it if the models are installed
(`image-triage models install yolo` / `image-triage doctor`). Folder names are
placeholders (`yyyy-mm-dd Unbenannt`) until a human picks better titles.
