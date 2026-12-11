# 5S (+6S Safety) Digital Folder Organizer — Portable Skill & App

A cross-platform, zero-dependency **5S + Safety (6S)** file and folder organizer packaged as a portable Agent Skill (`SKILL.md` + Python 3 CLI + local Visual Web App).

Works out of the box on **Windows, macOS, and Linux** using only Python 3's standard library — no `pip install`, no Node build step, and safe to share across teams and different AI coding assistants.

---

## Key Principles Built In

| Pillar | What This Tool Does |
| :--- | :--- |
| **0 / 6S. Safety** | Hard-blocks OS folders, drive/home roots, installed programs, runtime libraries (`.dll`, `.sys`, `.exe`, `.app`, `.so`, `.dylib`), `.git`, `node_modules`, `.venv`, hidden/system files, and symlinks. **Zero permanent deletion** + **Dry-Run first** + **1-Click Undo**. |
| **1. Sort (Seiri)** | Enforces pre-operation exclusion rules (by extension, subject/keyword, folder, glob, recency, or size). Moves stale, exact duplicate, temp/backup, and zero-byte clutter to `_5S_RedTag_Review/` with `RED_TAG_LOG.md`, review deadlines, and optional verified Review ZIP archiving. |
| **2. Set in Order (Seiton)** | Places remaining items into clear numbered visual homes (`00_Inbox_ToSort`, `01_Active_Frequent`, `02_Projects`, `03_Documents`, `04_Media`, `05_Data_and_Code`, `06_Reference`, `99_Archive`). Keeps cohesive project folders intact. |
| **3. Shine (Seiso)** | Non-destructive cleanliness inspection exposing exact SHA-256 duplicates, empty folders, naming issues, long paths, broken symlinks, storage hotspots, and overdue Red-Tag items. |
| **4. Standardize (Seiketsu)** | Generates a tailored `_5S_System/5S_SOP.md` visual map, naming guide, exclusion summary, and Daily/Weekly/Monthly checklists, plus portable `5s-rules.json` configs. |
| **5. Sustain (Shitsuke)** | Scores workspaces `0–100` (20 pts per pillar), logs audit history, tracks streaks & badges, and includes opt-in Windows/macOS/Linux schedule templates. |

---

## How to Share & Install Across Systems

Clone directly from GitHub or copy/unzip the `5s-folder-organizer/` folder into the skills directory of your target system:

### 1. Google Antigravity
- **Global (all workspaces):** `~/.gemini/config/skills/5s-folder-organizer/`
  ```bash
  git clone https://github.com/andrewgriffinjr-oss/5s-folder-organizer.git ~/.gemini/config/skills/5s-folder-organizer
  ```
- **Project-specific (check into Git for your team):** `<repo>/.agents/skills/5s-folder-organizer/`

### 2. Claude Code / Codex / Cursor / Open Agent Skills
- **Claude Code:**
  ```bash
  git clone https://github.com/andrewgriffinjr-oss/5s-folder-organizer.git ~/.claude/skills/5s-folder-organizer
  ```
- **Codex / Agent Skills standard:**
  ```bash
  git clone https://github.com/andrewgriffinjr-oss/5s-folder-organizer.git ~/.agents/skills/5s-folder-organizer
  ```

### 3. Standalone (No AI Agent Needed — Windows / macOS / Linux)
Requires only Python 3.9+ (no packages to install):

```bash
# Launch the Visual 5S Web Dashboard App
python 5s-folder-organizer/scripts/five_s_engine.py ui --target "/path/to/your/folder"

# Or drive via CLI:
python 5s-folder-organizer/scripts/five_s_engine.py safety-check "/path/to/your/folder"
python 5s-folder-organizer/scripts/five_s_engine.py init-rules "/path/to/your/folder" --exclude-subject tax --exclude-ext .psd
python 5s-folder-organizer/scripts/five_s_engine.py plan "/path/to/your/folder" --mode full
python 5s-folder-organizer/scripts/five_s_engine.py apply "/path/to/your/folder" --mode full --confirm
python 5s-folder-organizer/scripts/five_s_engine.py shine "/path/to/your/folder"
python 5s-folder-organizer/scripts/five_s_engine.py standardize "/path/to/your/folder"
python 5s-folder-organizer/scripts/five_s_engine.py audit "/path/to/your/folder"
python 5s-folder-organizer/scripts/five_s_engine.py undo "/path/to/your/folder"
```

---

## Verification

Run the built-in self-test suite on any machine to verify all 6S safety blocks, exclusion rules, Red-Tag archiving, Set in Order, Shine, Standardize, Sustain audits, and Undo rollbacks:

```bash
python 5s-folder-organizer/scripts/test_five_s.py
```
