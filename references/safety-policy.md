# 6S Safety Policy & Recovery Guide

## Core Safety Guarantee

**The 5S Folder Organizer must NEVER remove, delete, rename, or move any programs, installed applications, runtime libraries, or operating system documents needed for basic computing.**

This guarantee is hardcoded in [scripts/safety.py](../scripts/safety.py) and **cannot be disabled** by `5s-rules.json`, CLI flags, or UI toggles.

## 1. Blocked Target Directories

The engine refuses to run (exit code `2` / HTTP `403`) on:
- Filesystem & drive roots (`C:\`, `D:\`, `/`)
- User directory roots (`C:\Users`, `/Users`, `/home`, and the user's home root `~`)
- **Windows OS & Programs**: `C:\Windows`, `C:\Program Files`, `C:\Program Files (x86)`, `C:\ProgramData`, `C:\Recovery`, `C:\Boot`, `C:\PerfLogs`, `C:\$Recycle.Bin`, `C:\System Volume Information`, and any `AppData` folder
- **macOS OS & Programs**: `/System`, `/Library`, `/Applications`, `/usr`, `/bin`, `/sbin`, `/etc`, `/var`, `/private`, `/Volumes`, `/cores`, `~/Library`, and `.app` / `.framework` / `.kext` bundles
- **Linux OS & Programs**: `/bin`, `/boot`, `/dev`, `/etc`, `/lib`, `/lib64`, `/opt`, `/proc`, `/root`, `/run`, `/sbin`, `/srv`, `/sys`, `/usr`, `/var`, `/snap`

## 2. Always-Protected Items Inside Safe User Folders

Even inside a safe user folder (like `Downloads` or `Documents/Work`), the engine automatically skips:
- **Executables, drivers, libraries & system scripts**: `.exe`, `.dll`, `.sys`, `.drv`, `.ocx`, `.cpl`, `.msc`, `.mui`, `.cat`, `.inf`, `.reg`, `.msi`, `.appx`, `.msix`, `.bat`, `.cmd`, `.ps1`, `.vbs`, `.app`, `.dylib`, `.kext`, `.framework`, `.plist`, `.pkg`, `.dmg`, `.so`, `.ko`, `.deb`, `.rpm`, `.AppImage`, `.service`, `.sh`, and extensionless POSIX executable binaries
- **Installed/portable app folders**: Any subfolder containing both executables and shared libraries (`.dll`/`.so`/`.dylib`) or an uninstaller (`unins*.exe`)
- **OS metadata & hidden/system files**: `desktop.ini`, `thumbs.db`, `.DS_Store`, `NTUSER.DAT`, Windows Hidden/System-attributed entries, and dotfiles (`.env`, `.gitignore`, etc.)
- **Developer & tool directories**: `.git`, `.hg`, `.svn`, `node_modules`, `.venv`, `venv`, `__pycache__`, `.ssh`, `.gnupg`, `.gemini`, `.claude`, `.vscode`, `.idea`, `.config`
- **Symlinks & Windows Junctions**: Never followed or moved

## 3. Zero Permanent Deletion & Recovery

1. **Collision-safe moves**: If a destination filename already exists, a numeric suffix (`_1`, `_2`) is appended; files are never overwritten.
2. **Red-Tag Review Holding Area**: Questionable files move to `_5S_RedTag_Review/` and remain restorable via `redtag-restore --id <ID>`.
3. **Verified Review ZIPs**: When `--archive-zip` is enabled, the ZIP integrity is tested (`zipfile.testzip()`) before staged copies are cleared, and both `redtag-restore` and `undo` extract files cleanly back to their original paths.
4. **Full Rollback (`undo`)**: Every `apply` writes a JSON journal to `_5S_System/transactions/tx_<timestamp>_<id>.json`. Run `five_s_engine.py undo "<TARGET>"` at any time to revert.
