# 5S (+6S Safety) Digital Methodology Reference

This reference maps Lean workplace 5S principles directly to digital file systems.

## The Five Steps + Sixth S (Safety)

### 0 / 6S. Safety
In a physical factory, safety prevents injury and equipment damage. On a computer, **Safety** prevents data loss and system breakage:
- Never touch operating system folders, installed applications, runtime binaries, or hidden config directories.
- Never permanently delete files during automated runs.
- Preview every plan (dry-run) and keep a reversible transaction log for 1-click rollback.

### 1. Sort — Seiri
> *"Remove everything not needed for current work. Use red tags for questionable items and move them to a holding area until a decision is made."*

Digital implementation:
- **Pre-operation exclusion rules** run first so protected file types, subjects/keywords, or folders stay untouched.
- **Red-Tag triggers**:
  - Stale files unmodified beyond `stale_days` (default: 90 days)
  - Exact SHA-256 duplicate copies (keeps the newest / canonical copy)
  - Temporary / backup clutter (`*.tmp`, `*.bak`, `~$*`, `* - Copy*`, `.crdownload`, `.part`)
  - Zero-byte corrupted/empty files
- **Holding Area**: `_5S_RedTag_Review/YYYY-MM-DD/<Bucket>/` with `RED_TAG_LOG.md` tracking original path, reason, tag date, and review deadline (default: +30 days). Optional verified Review ZIP bundling (`--archive-zip`) keeps review archives compact while preserving single-file restore and transaction undo.

### 2. Set in Order — Seiton
> *"Give every remaining item a clear, labeled home. Frequently used items go closest to the user, and items used together are stored together."*

Numbered visual prefixing ensures folders always sort in priority order across Windows Explorer, macOS Finder, Linux file managers, and cloud drives:
1. `00_Inbox_ToSort/` — Temporary intake zone
2. `01_Active_Frequent/` — Recently modified/active files right at the top
3. `02_Projects/` — Cohesive multi-file project folders kept intact (never broken apart)
4. `03_Documents/` — Subject-grouped (`Finance`, `Legal`, `Notes_and_Reports`) + type-grouped (`Docs`, `Spreadsheets`, `Presentations`)
5. `04_Media/` — `Images`, `Audio`, `Video`, `Design`
6. `05_Data_and_Code/` — `Data`, `Scripts`
7. `06_Reference/` — `Manuals`, `Archives`, `Ebooks`
8. `99_Archive/` — Completed cold storage

### 3. Shine — Seiso
> *"Clean daily and inspect tools and equipment while doing it. Cleaning should expose damage, leaks, wear, and other problems early."*

Digital inspection surfaces hidden problems before they cause trouble:
- Duplicate storage leaks (exact SHA-256 matches + reclaimable bytes)
- Broken symlinks & 0-byte corrupted files
- Path-length risks approaching OS limits (e.g., Windows 260-char MAX_PATH)
- Naming hygiene issues (`Copy of`, `(1)`, double spaces, unsafe characters)
- Empty folder clutter & top storage hotspots
- Overdue Red-Tag reviews

### 4. Standardize — Seiketsu
> *"Turn the first three steps into written routines, checklists, and schedules so everyone does them the same way every day."*

- Generates `_5S_System/5S_SOP.md` tailored to the workspace's exact rules.
- Persists portable `_5S_System/5s-rules.json` so teammates or secondary computers share identical sorting rules.

### 5. Sustain — Shitsuke
> *"Keep the system going through habit, leadership support, scheduled time, audits, and small rewards."*

- **0–100 Audit Rubric** (20 points per pillar):
  - **Sort (0–20)**: Deductions for duplicates, temp artifacts, zero-byte files, overdue Red-Tags.
  - **Set in Order (0–20)**: Credit for labeled 5S homes; deductions for loose root items and Inbox backlog (>5).
  - **Shine (0–20)**: Deductions for empty folders, naming issues, broken symlinks, and long paths.
  - **Standardize (0–20)**: Presence of `5s-rules.json` (8), `5S_SOP.md` (8), and `SHINE_REPORT.md` (4).
  - **Sustain (0–20)**: Audit cadence (10), zero overdue Red-Tag reviews (5), strong baseline score (5).
- **Small Rewards / Motivation**: Tracks consecutive passing audit streaks (`>= 80/100`) and unlocks badges (*6S Safety Verified*, *Zero-Inbox Champion*, *Clutter-Free Workspace*, *Standardized Team SOP*, *Nx Sustain Streak*).
