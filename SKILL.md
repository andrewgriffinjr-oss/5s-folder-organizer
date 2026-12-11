---
name: 5s-folder-organizer
description: >-
  Organizes, cleans, standardizes, and audits digital files and folders using the
  5S (+6th S: Safety) Lean methodology: Sort (Seiri with Red-Tag review archives
  and pre-operation exclusion rules), Set in Order (Seiton with visual numbered
  homes and project co-location), Shine (Seiso cleanliness/duplicate/anomaly
  inspection), Standardize (Seiketsu written SOP and checklists), and Sustain
  (Shitsuke 0-100 audits, streaks, and schedules). Enforces strict cross-platform
  6S Safety so operating system files and installed programs are NEVER deleted or
  moved, and all changes are dry-run previewed and reversible with 1-click Undo.
  Use when the user asks to organize folders with 5S, declutter Downloads/Documents/work
  directories safely, archive files for review, set exclusion rules by file type or
  subject, or launch the visual 5S organizer app.
---

# 5S (+6S Safety) Digital Folder Organizer

A portable, zero-dependency, cross-platform (Windows, macOS, Linux) file and folder organizer built on Lean **5S + Safety (6S)**.

## Non-Negotiable 6S Safety Rules

1. **NEVER remove, delete, rename, or move any operating system files, system folders, or installed programs needed for basic computing** (`Windows`, `Program Files`, `AppData`, `/System`, `/Library`, `/Applications`, `/usr`, `/etc`, `.dll`, `.sys`, `.exe`, `.app`, `.so`, `.dylib`, `.git`, `node_modules`, `.venv`, symlinks, hidden/system files, or drive/home roots).
2. **NEVER permanently delete user files.** Questionable, stale, duplicate, temp, or zero-byte files are moved to `_5S_RedTag_Review/` (with optional verified ZIP archiving) and logged in `RED_TAG_LOG.md` for human review.
3. **Always Dry-Run (`plan`) before applying (`apply --confirm`).** Present the summary of planned moves, Red-Tag items, protected items, and excluded items to the user before moving anything.
4. **Every apply is reversible** via `undo` using the transaction journal in `_5S_System/transactions/`.

For the complete protection policy, see [safety-policy.md](./references/safety-policy.md).

---

## Workflow

All commands use Python 3 standard library only (`python3` on macOS/Linux, `python` on Windows). Run from the skill's `scripts/` directory or pass the full path to [five_s_engine.py](./scripts/five_s_engine.py).

### Phase 0: Safety Check & Pre-Operation Rules

1. **Verify target folder safety** (blocks OS/program roots automatically):
   ```bash
   python scripts/five_s_engine.py safety-check "<TARGET_DIR>"
   ```
   If exit code is `2`, STOP and ask the user for a safe user subfolder (e.g., `Downloads`, `Documents/Work`, or a specific workspace folder).

2. **Set up pre-operation exclusion rules** (file types, subjects/keywords, folders, staleness threshold):
   Ask the user if they want to exclude specific file extensions (e.g., `.psd`, `.als`), subjects (e.g., `tax`, `medical`, `client-a`), or subfolders before sorting, or start from a preset in [resources/](./resources/).
   ```bash
   python scripts/five_s_engine.py init-rules "<TARGET_DIR>" \
     --exclude-ext .psd --exclude-ext .als \
     --exclude-subject tax --exclude-subject medical \
     --exclude-folder DoNotTouch \
     --stale-days 90
   ```
   This saves `<TARGET_DIR>/_5S_System/5s-rules.json`, which can be edited directly or shared across machines.

### Phase 1 & 2: Sort (Seiri) & Set in Order (Seiton)

1. **Run a Dry-Run Plan first** (`--mode full`, `sort`, or `set-in-order`):
   ```bash
   python scripts/five_s_engine.py plan "<TARGET_DIR>" --mode full --save-plan "<TARGET_DIR>/_5S_System/last_plan.json"
   ```
2. **Present the dry-run summary to the user**, highlighting:
   - Items to move to `_5S_RedTag_Review/` (stale, exact duplicates, temp artifacts, zero-byte files)
   - Items to place into numbered visual homes (`01_Active_Frequent/`, `02_Projects/`, `03_Documents/`, `04_Media/`, `05_Data_and_Code/`, `06_Reference/`, `99_Archive/`)
   - Items automatically **protected by 6S Safety** (untouched)
   - Items skipped by **pre-operation exclusion rules** (untouched)
3. **Apply only after user confirmation** (add `--archive-zip` to bundle Red-Tagged items into a verified Review ZIP):
   ```bash
   python scripts/five_s_engine.py apply "<TARGET_DIR>" --plan "<TARGET_DIR>/_5S_System/last_plan.json" --confirm
   ```
   *(Add `--archive-zip` if the user wants Red-Tagged files packed into `_5S_RedTag_Review/Review_Archives/`.)*

4. **Review or Restore Red-Tag items anytime**:
   ```bash
   python scripts/five_s_engine.py redtag-list "<TARGET_DIR>"
   python scripts/five_s_engine.py redtag-restore "<TARGET_DIR>" --id <ITEM_ID>
   ```

### Phase 3: Shine (Seiso — Cleanliness & Health Inspection)

Run a non-destructive inspection to expose duplicates, empty folders, broken symlinks, naming clutter, long paths, and storage hotspots:
```bash
python scripts/five_s_engine.py shine "<TARGET_DIR>"
```
Outputs JSON and writes `<TARGET_DIR>/_5S_System/SHINE_REPORT.md`.

### Phase 4: Standardize (Seiketsu — SOP & Checklists)

Generate a tailored Standard Operating Procedure (`_5S_System/5S_SOP.md`) with the visual folder map, active exclusion rules, naming convention, and Daily/Weekly/Monthly checklists:
```bash
python scripts/five_s_engine.py standardize "<TARGET_DIR>"
```

### Phase 5: Sustain (Shitsuke — Audits, Streaks & Schedules)

Compute a quantitative **0–100 5S Audit Score** (20 points per pillar), log history, award milestone badges, and surface next steps:
```bash
python scripts/five_s_engine.py audit "<TARGET_DIR>"
```
For recurring audit reminders, share the appropriate opt-in template from [resources/schedule-templates/](./resources/schedule-templates/) (Windows Task Scheduler, macOS `launchd`, or Linux `cron`). Never install scheduled tasks without explicit user approval.

### Rollback / Undo

Revert the latest (or specific) applied transaction cleanly:
```bash
python scripts/five_s_engine.py history "<TARGET_DIR>"
python scripts/five_s_engine.py undo "<TARGET_DIR>"
```

---

## Visual 5S Web Dashboard App

When the user wants a visual interactive interface to configure exclusion rules, inspect dry-run tables, manage the Red-Tag board, view Shine metrics, or track 5S Audit scores:
```bash
python scripts/five_s_engine.py ui --target "<TARGET_DIR>" --port 8765
```
This launches [five_s_app.py](./scripts/five_s_app.py) on `http://127.0.0.1:8765/` (loopback-only, session-token protected, zero dependencies).

---

## References & Templates

- [5s-methodology.md](./references/5s-methodology.md) — Digital 5S/6S folder architecture and audit scoring rubric
- [safety-policy.md](./references/safety-policy.md) — Cross-platform OS/program protection rules and recovery guide
- [default-rules.json](./resources/default-rules.json) — Default portable rules schema
- [preset-office-admin.json](./resources/preset-office-admin.json) — Office/Finance/Admin preset
- [preset-creative-studio.json](./resources/preset-creative-studio.json) — Music/Media/Design studio preset
- [test_five_s.py](./scripts/test_five_s.py) — Automated verification suite
