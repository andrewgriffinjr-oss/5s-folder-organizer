#!/usr/bin/env python3
"""
6S Safety Guardrails for the 5S Digital Folder Organizer.

HARD RULE (Non-Negotiable):
This system must NEVER delete, move, rename, or modify any programs,
installed applications, runtime libraries, or operating system files/folders
needed for basic computing.

This module enforces cross-platform safety checks (Windows, macOS, Linux)
that CANNOT be disabled by user rule configs.
"""

from __future__ import annotations

import os
import platform
import stat
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Iterable, Tuple

# Extensions representing OS kernels, drivers, system libraries, executables,
# installers, registry hives, or executable binaries that must NEVER be deleted
# and are protected from automatic moving/archiving unless explicitly handled
# as safe user-downloaded installers in non-system folders.
PROTECTED_SYSTEM_EXTENSIONS = frozenset({
    # Windows OS & executables/libraries
    ".sys", ".dll", ".drv", ".ocx", ".cpl", ".msc", ".mui", ".cat", ".inf",
    ".reg", ".efi", ".vxd", ".ax", ".acm", ".scr", ".com", ".pif",
    ".exe", ".msi", ".msp", ".msu", ".appx", ".msix", ".bat", ".cmd",
    ".ps1", ".psm1", ".psd1", ".vbs", ".wsf",
    # macOS system & binaries
    ".kext", ".dylib", ".framework", ".pkg", ".mpkg", ".dmg", ".plist",
    ".command", ".app",
    # Linux system & binaries
    ".so", ".ko", ".deb", ".rpm", ".AppImage", ".service", ".socket",
    ".timer", ".mount", ".desktop", ".sh",
    # Low-level / system boot / disk images
    ".bin", ".rom", ".img", ".vhd", ".vhdx", ".vmdk", ".ova", ".ovf",
})

# Exact filenames that are OS-critical or system metadata and must never be touched
PROTECTED_FILENAMES = frozenset({
    "ntuser.dat", "ntuser.dat.log1", "ntuser.dat.log2", "ntuser.ini",
    "usrclass.dat", "bootmgr", "bootnxt", "bcd", "pagefile.sys",
    "hiberfil.sys", "swapfile.sys", "dumpstack.log.tmp",
    "desktop.ini", "thumbs.db", "ehthumbs.db", "icon\r",
    ".ds_store", ".localized", ".spotlight-v100", ".trashes", ".fseventsd",
    "autorun.inf", "fstab", "passwd", "shadow", "sudoers", "hosts",
})

# Folder names (case-insensitive) that represent OS internals, installed apps,
# version control, virtual environments, or critical user config stores.
PROTECTED_DIR_NAMES = frozenset({
    # Windows OS / Program dirs
    "windows", "program files", "program files (x86)", "programdata",
    "system32", "syswow64", "winsxs", "recovery", "perflogs", "boot",
    "$recycle.bin", "$windows.~bt", "$windows.~ws", "system volume information",
    "msocache", "intel", "amd", "nvidia", "drivers", "appdata",
    "application data", "local settings", "programdata", "all users",
    "default", "default user", "public",
    # macOS OS / Program dirs
    "system", "library", "applications", "private", "cores", "volumes",
    ".spotlight-v100", ".fseventsd", ".trashes", ".documentrevisions-v100",
    # Linux OS / Program dirs
    "bin", "sbin", "usr", "etc", "lib", "lib64", "lib32", "var", "opt",
    "proc", "sys", "dev", "run", "boot", "srv", "root", "snap", "lost+found",
    # Critical developer / tool / credential / agent directories
    ".git", ".hg", ".svn", ".bzr",
    "node_modules", ".venv", "venv", ".virtualenv", "virtualenv",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".tox", ".nox",
    ".ssh", ".gnupg", ".gpg", ".aws", ".azure", ".kube", ".docker",
    ".gemini", ".claude", ".cursor", ".vscode", ".idea", ".config",
    ".local", ".cache", ".npm", ".cargo", ".rustup", ".pyenv", ".nvm",
    # 5S internal folders (managed explicitly by the engine)
    "_5s_system", "_5s_redtag_review",
})

# Markers indicating a directory is a self-contained software project or app bundle
# so Set-in-Order keeps it cohesive rather than breaking apart internal files.
PROJECT_OR_APP_MARKERS = frozenset({
    ".git", "package.json", "pyproject.toml", "setup.py", "cargo.toml",
    "go.mod", "pom.xml", "build.gradle", "cmakelists.txt", "makefile",
    "composer.json", "gemfile", "pubspec.yaml", "project.godot",
    "info.plist", "contents", "manifest.json",
})

# Windows absolute system prefixes (normalized lowercase, forward slashes)
_WINDOWS_BLOCKED_PREFIXES = (
    "/windows",
    "/program files",
    "/program files (x86)",
    "/programdata",
    "/recovery",
    "/perflogs",
    "/boot",
    "/$recycle.bin",
    "/system volume information",
    "/msocache",
    "/windows.old",
)

# POSIX absolute system roots that must NEVER be targets
_POSIX_BLOCKED_EXACT_OR_PREFIXES = (
    "/bin", "/boot", "/dev", "/etc", "/lib", "/lib32", "/lib64",
    "/opt", "/proc", "/root", "/run", "/sbin", "/srv", "/sys",
    "/usr", "/var", "/snap",
    "/system", "/library", "/applications", "/private", "/cores",
    "/network", "/volumes",
)


def _normalize_for_check(path: Path) -> str:
    try:
        resolved = path.resolve(strict=False)
    except OSError:
        resolved = path.absolute()
    return str(resolved)


def is_drive_or_filesystem_root(path: Path) -> bool:
    """Return True if path is a filesystem root (e.g., '/', 'C:\\') or home root itself."""
    try:
        resolved = path.resolve(strict=False)
    except OSError:
        resolved = path.absolute()

    # Drive root or POSIX '/'
    if resolved == resolved.parent:
        return True

    # Windows Users root (e.g. C:\Users) or POSIX /Users, /home
    parts = [p.lower() for p in resolved.parts]
    if len(parts) == 2 and parts[1] in ("users", "home"):
        return True

    # User home directory itself (e.g., C:\Users\alice or /home/alice)
    # Organizing the entire home root risks touching dotfiles, AppData, Library, etc.
    try:
        home = Path.home().resolve(strict=False)
        if resolved == home:
            return True
    except OSError:
        pass

    return False


def check_target_directory_safety(target: Path) -> Tuple[bool, str]:
    """
    Validate that `target` is a safe user directory to run 5S on.
    Returns (is_safe, reason).
    """
    if not target:
        return False, "No target directory specified."

    try:
        resolved = target.resolve(strict=False)
    except OSError as exc:
        return False, f"Cannot resolve target path: {exc}"

    if not resolved.exists():
        return False, f"Target directory does not exist: {resolved}"
    if not resolved.is_dir():
        return False, f"Target path is not a directory: {resolved}"

    if is_drive_or_filesystem_root(resolved):
        return (
            False,
            f"6S SAFETY BLOCK: Refusing to organize a drive root, OS users root, "
            f"or user home root ({resolved}). Pick a specific subfolder such as "
            f"Downloads, Documents/Work, or a project folder.",
        )

    raw = str(resolved)
    norm_fwd = raw.replace("\\", "/").lower()

    # Check Windows drive-prefixed system locations (e.g. c:/windows, c:/program files)
    if len(norm_fwd) >= 2 and norm_fwd[1] == ":":
        after_drive = norm_fwd[2:]  # starts with /
        for prefix in _WINDOWS_BLOCKED_PREFIXES:
            if after_drive == prefix or after_drive.startswith(prefix + "/"):
                return (
                    False,
                    f"6S SAFETY BLOCK: '{resolved}' is inside a protected Windows "
                    f"operating system or program directory.",
                )
        # Check Windows AppData anywhere under Users
        if "/appdata" in after_drive.split("/") or "/appdata/" in after_drive:
            return (
                False,
                f"6S SAFETY BLOCK: '{resolved}' is inside Windows AppData "
                f"(application/OS configuration data).",
            )
    else:
        # POSIX checks (macOS / Linux)
        for prefix in _POSIX_BLOCKED_EXACT_OR_PREFIXES:
            if norm_fwd == prefix or norm_fwd.startswith(prefix + "/"):
                return (
                    False,
                    f"6S SAFETY BLOCK: '{resolved}' is inside a protected OS or "
                    f"application directory ({prefix}).",
                )
        # Check ~/Library on macOS or ~/.config, ~/.local on Linux
        path_segments = [p.lower() for p in resolved.parts]
        if "library" in path_segments and len(path_segments) >= 3 and path_segments[1] == "users":
            return (
                False,
                f"6S SAFETY BLOCK: '{resolved}' is inside macOS ~/Library.",
            )

    # Check if any segment in the target itself is a protected OS/program/hidden-config dir
    for part in resolved.parts:
        low = part.lower()
        if low in (
            "windows", "program files", "program files (x86)", "programdata",
            "system32", "syswow64", "appdata", "$recycle.bin",
            ".git", ".ssh", ".gnupg", "node_modules", ".venv", "venv",
        ):
            return (
                False,
                f"6S SAFETY BLOCK: Path contains protected system/program segment '{part}'.",
            )

    # Check if target itself is a macOS .app bundle or contains an installed app runtime
    if resolved.name.lower().endswith((".app", ".framework", ".kext", ".bundle")):
        return (
            False,
            f"6S SAFETY BLOCK: '{resolved}' is an application or system bundle.",
        )

    return True, "Target directory passed 6S safety verification."


def is_hidden_or_system_attribute(path: Path) -> bool:
    """Detect OS-level Hidden/System attributes on Windows or dot-prefixed system files."""
    name = path.name
    if name.startswith(".") and name not in (".", ".."):
        return True

    if platform.system() == "Windows":
        try:
            attrs = os.stat(path, follow_symlinks=False).st_file_attributes  # type: ignore[attr-defined]
            # FILE_ATTRIBUTE_HIDDEN = 0x2, FILE_ATTRIBUTE_SYSTEM = 0x4
            if attrs & 0x4:  # System attribute
                return True
            if attrs & 0x2:  # Hidden attribute
                return True
        except (OSError, AttributeError):
            pass
    return False


def is_symlink_or_reparse(path: Path) -> bool:
    """Return True if path is a symlink or Windows junction/reparse point."""
    try:
        if path.is_symlink():
            return True
        if platform.system() == "Windows":
            attrs = os.stat(path, follow_symlinks=False).st_file_attributes  # type: ignore[attr-defined]
            # FILE_ATTRIBUTE_REPARSE_POINT = 0x400
            if attrs & 0x400:
                return True
    except (OSError, AttributeError):
        pass
    return False


def check_item_safety(
    item: Path,
    target_root: Path,
    allow_move_user_installers: bool = False,
) -> Tuple[bool, str]:
    """
    Determine whether an individual file or folder inside `target_root` is safe
    to organize/red-tag.

    Returns (is_safe_to_touch, protection_reason).
    If is_safe_to_touch is False, the item MUST be skipped completely.
    """
    name = item.name
    low_name = name.lower()

    # 1. Never cross outside target_root (path traversal protection)
    try:
        item_res = item.resolve(strict=False)
        root_res = target_root.resolve(strict=False)
        item_res.relative_to(root_res)
    except (OSError, ValueError):
        return False, "outside_target_root"

    # 2. Never touch symlinks/junctions (avoids breaking OS/app links or escaping root)
    if is_symlink_or_reparse(item):
        return False, "symlink_or_junction_protected"

    # 3. Never touch exact OS-critical filenames
    if low_name in PROTECTED_FILENAMES:
        return False, f"os_system_file:{name}"

    # 4. Never touch OS Hidden/System attributed files or dotfiles
    if is_hidden_or_system_attribute(item):
        return False, "hidden_or_system_attribute"

    # 5. Directory-specific checks
    if item.is_dir():
        if low_name in PROTECTED_DIR_NAMES:
            return False, f"protected_system_or_tool_dir:{name}"
        if low_name.endswith((".app", ".framework", ".kext", ".bundle", ".pkg")):
            return False, f"application_bundle:{name}"
        if _directory_looks_like_installed_program(item):
            return False, f"installed_program_directory:{name}"
        return True, "safe_directory"

    # 6. File-specific checks: executables, libraries, scripts, OS files
    suffix = item.suffix.lower()
    if suffix in PROTECTED_SYSTEM_EXTENSIONS:
        # Optional user-installer exception ONLY when explicitly enabled in rules
        # for common download installers (.msi/.dmg/.pkg/.deb/.rpm/.AppImage),
        # NEVER for .dll/.sys/.drv/.exe running beside dlls, etc.
        installer_exts = {".msi", ".dmg", ".pkg", ".deb", ".rpm", ".appimage"}
        if allow_move_user_installers and suffix in installer_exts:
            return True, "user_installer_explicitly_allowed"
        return False, f"protected_program_or_os_extension:{suffix}"

    # 7. Check POSIX executable bit on extensionless binaries (e.g., ELF/Mach-O binaries)
    if not suffix and platform.system() != "Windows":
        try:
            mode = os.stat(item, follow_symlinks=False).st_mode
            if bool(mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)):
                return False, "executable_binary_protected"
        except OSError:
            return False, "unreadable_file"

    # 8. Check parent path components inside target_root for any protected directory
    try:
        rel_parts = item.relative_to(target_root).parts[:-1]
        for seg in rel_parts:
            if seg.lower() in PROTECTED_DIR_NAMES:
                return False, f"inside_protected_dir:{seg}"
    except ValueError:
        return False, "outside_target_root"

    return True, "safe_file"


def _directory_looks_like_installed_program(directory: Path) -> bool:
    """
    Heuristic safeguard: if a folder directly contains executable binaries alongside
    shared libraries (.dll/.so/.dylib) or uninstaller binaries, treat it as an
    installed/portable program directory and NEVER touch it.
    """
    try:
        entries = list(directory.iterdir())
    except OSError:
        return True  # If we can't inspect it, protect it.

    has_exe = False
    has_lib = False
    for entry in entries[:200]:
        low = entry.name.lower()
        if low.startswith("unins") and low.endswith(".exe"):
            return True
        suf = entry.suffix.lower()
        if suf in (".exe", ".app"):
            has_exe = True
        elif suf in (".dll", ".so", ".dylib", ".sys", ".drv", ".ocx"):
            has_lib = True
        if has_exe and has_lib:
            return True
    return False


def is_cohesive_project_dir(directory: Path) -> bool:
    """
    Return True if `directory` looks like a self-contained project folder
    (e.g., software repo, DAW project, multi-file bundle) that should be kept
    together under 02_Projects/ rather than dismantled file-by-file.
    """
    try:
        names = {e.name.lower() for e in directory.iterdir()}
    except OSError:
        return True

    if names & PROJECT_OR_APP_MARKERS:
        return True

    # DAW / creative studio project markers
    for name in names:
        if name.endswith((".song", ".als", ".flp", ".logicx", ".prproj", ".aep", ".sln", ".csproj", ".xcodeproj")):
            return True
    return False


def summarize_safety_policy() -> dict:
    """Return a structured summary of non-negotiable 6S safety guarantees."""
    return {
        "permanent_deletion_allowed": False,
        "os_files_protected": True,
        "installed_programs_protected": True,
        "symlinks_protected": True,
        "dry_run_before_apply": True,
        "full_rollback_journal": True,
        "protected_extension_count": len(PROTECTED_SYSTEM_EXTENSIONS),
        "protected_directory_count": len(PROTECTED_DIR_NAMES),
        "protected_filename_count": len(PROTECTED_FILENAMES),
    }
