#!/usr/bin/env python3
"""
Pre-Operation Exclusion & Categorization Rules Engine for the 5S Organizer.

Allows users to configure rules BEFORE running Sort (Seiri) or Set in Order (Seiton):
  - Exclude by file type / extension
  - Exclude by subject / keyword / glob pattern
  - Exclude by folder name or relative path
  - Configure Red-Tag / Archive criteria (staleness, duplicates, temp artifacts)
  - Define custom subject-to-folder routing rules for Set in Order
"""

from __future__ import annotations

import copy
import fnmatch
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SYSTEM_DIR_NAME = "_5S_System"
RED_TAG_DIR_NAME = "_5S_RedTag_Review"
RULES_FILENAME = "5s-rules.json"

DEFAULT_RULES: Dict[str, Any] = {
    "schema_version": "1.0",
    "profile_name": "Standard 5S Digital Workspace",
    "safety": {
        "never_delete_permanently": True,
        "protect_os_and_programs": True,
        "allow_move_user_installers": False,
        "keep_project_folders_intact": True,
    },
    "exclusions": {
        "extensions": [".lnk", ".url", ".ini", ".cfg"],
        "subjects": [],
        "glob_patterns": ["README*", "LICENSE*", "5S_SOP.md", "RED_TAG_LOG.md"],
        "folders": ["DoNotTouch", "KeepAsIs"],
        "exclude_modified_within_hours": 0,
        "max_file_size_mb": 0,
    },
    "sort_red_tag": {
        "enabled": True,
        "stale_days": 90,
        "review_deadline_days": 30,
        "red_tag_duplicates": True,
        "red_tag_temp_artifacts": True,
        "red_tag_zero_byte_files": True,
        "temp_patterns": [
            "*.tmp", "*.temp", "*.bak", "*.old", "*.orig",
            "~$*", "*.crdownload", "*.part", "*.partial", "* - Copy*",
        ],
        "archive_to_zip": False,
    },
    "set_in_order": {
        "enabled": True,
        "active_frequent_days": 14,
        "route_recent_to_active": True,
        "organize_subfolders_recursively": False,
        "homes": {
            "inbox": "00_Inbox_ToSort",
            "active": "01_Active_Frequent",
            "projects": "02_Projects",
            "documents": "03_Documents",
            "media": "04_Media",
            "data_code": "05_Data_and_Code",
            "reference": "06_Reference",
            "archive": "99_Archive",
        },
        "subject_routes": [
            {
                "name": "Finance & Tax",
                "keywords": ["invoice", "receipt", "tax", "budget", "payroll", "expense", "statement", "w2", "1099"],
                "destination": "03_Documents/Finance",
            },
            {
                "name": "Legal & Contracts",
                "keywords": ["contract", "agreement", "nda", "lease", "policy", "legal", "terms"],
                "destination": "03_Documents/Legal",
            },
            {
                "name": "Meeting Notes & Reports",
                "keywords": ["meeting", "minutes", "agenda", "report", "summary", "proposal", "brief"],
                "destination": "03_Documents/Notes_and_Reports",
            },
            {
                "name": "Manuals & Reference",
                "keywords": ["manual", "guide", "handbook", "cheatsheet", "reference", "spec", "datasheet"],
                "destination": "06_Reference/Manuals",
            },
        ],
        "extension_routes": {
            "03_Documents/Docs": [".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".pages"],
            "03_Documents/Spreadsheets": [".xls", ".xlsx", ".xlsm", ".ods", ".numbers"],
            "03_Documents/Presentations": [".ppt", ".pptx", ".odp", ".key"],
            "04_Media/Images": [".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".tiff", ".heic", ".raw", ".ico"],
            "04_Media/Audio": [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".aiff", ".mid", ".midi"],
            "04_Media/Video": [".mp4", ".mov", ".mkv", ".avi", ".webm", ".wmv", ".m4v"],
            "04_Media/Design": [".psd", ".ai", ".fig", ".sketch", ".xd", ".indd", ".xcf", ".blend"],
            "05_Data_and_Code/Data": [".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".xml", ".sql", ".sqlite", ".parquet"],
            "05_Data_and_Code/Scripts": [".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".java", ".go", ".rs", ".c", ".cpp", ".rb", ".php", ".ipynb"],
            "06_Reference/Archives": [".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".bz2"],
            "06_Reference/Ebooks": [".epub", ".mobi", ".azw3"],
        },
    },
    "shine": {
        "long_path_warning_chars": 220,
        "large_file_warning_mb": 250,
        "flag_empty_folders": True,
        "flag_naming_issues": True,
    },
    "standardize": {
        "naming_convention": "YYYY-MM-DD_Subject_Description.ext",
        "daily_shine_minutes": 2,
        "weekly_sort_day": "Friday",
        "monthly_audit_day": 1,
    },
}


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge override onto a copy of base."""
    result = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = deep_merge(result[k], v)
        else:
            result[k] = copy.deepcopy(v)
    return result


def get_rules_path(target_root: Path) -> Path:
    return target_root / SYSTEM_DIR_NAME / RULES_FILENAME


def load_rules(target_root: Path, custom_rules_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load rules from custom path, or target's _5S_System/5s-rules.json, falling back to DEFAULT_RULES."""
    rules = copy.deepcopy(DEFAULT_RULES)
    candidate = custom_rules_path or get_rules_path(target_root)
    if candidate and candidate.exists() and candidate.is_file():
        with candidate.open("r", encoding="utf-8") as f:
            user_data = json.load(f)
        if isinstance(user_data, dict):
            rules = deep_merge(rules, user_data)

    # Non-negotiable 6S safety overrides (cannot be turned off via JSON)
    rules["safety"]["never_delete_permanently"] = True
    rules["safety"]["protect_os_and_programs"] = True
    return rules


def save_rules(target_root: Path, rules: Dict[str, Any]) -> Path:
    """Persist rules cleanly into <target>/_5S_System/5s-rules.json."""
    merged = deep_merge(DEFAULT_RULES, rules)
    merged["safety"]["never_delete_permanently"] = True
    merged["safety"]["protect_os_and_programs"] = True

    sys_dir = target_root / SYSTEM_DIR_NAME
    sys_dir.mkdir(parents=True, exist_ok=True)
    rules_path = sys_dir / RULES_FILENAME
    with rules_path.open("w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)
    return rules_path


def get_5s_managed_top_folders(rules: Dict[str, Any]) -> set[str]:
    """Return top-level folder names managed by 5S (homes + system + red-tag)."""
    homes = rules.get("set_in_order", {}).get("homes", {})
    names = {v.lower() for v in homes.values() if isinstance(v, str)}
    names.add(SYSTEM_DIR_NAME.lower())
    names.add(RED_TAG_DIR_NAME.lower())
    return names


def check_user_exclusions(
    item: Path,
    target_root: Path,
    rules: Dict[str, Any],
    now_ts: float,
) -> Tuple[bool, Optional[str]]:
    """
    Evaluate pre-operation user exclusion rules.
    Returns (is_excluded, reason).
    """
    excl = rules.get("exclusions", {})
    name = item.name
    low_name = name.lower()

    try:
        rel_str = item.relative_to(target_root).as_posix()
        rel_parts = [p.lower() for p in item.relative_to(target_root).parts]
    except ValueError:
        return True, "outside_target_root"

    # 1. Excluded folders (exact folder name or relative prefix)
    for folder_rule in excl.get("folders", []):
        if not folder_rule:
            continue
        fr_norm = folder_rule.strip().replace("\\", "/").strip("/").lower()
        if not fr_norm:
            continue
        if fr_norm in rel_parts or rel_str.lower() == fr_norm or rel_str.lower().startswith(fr_norm + "/"):
            return True, f"excluded_folder:{folder_rule}"

    # 2. Excluded extensions (files only)
    if item.is_file():
        ext_set = {
            (e.lower() if e.startswith(".") else f".{e.lower()}")
            for e in excl.get("extensions", [])
            if isinstance(e, str) and e.strip()
        }
        if item.suffix.lower() in ext_set:
            return True, f"excluded_extension:{item.suffix.lower()}"

    # 3. Excluded subjects / keywords (substring or word match against filename & rel path)
    for subject in excl.get("subjects", []):
        if not isinstance(subject, str) or not subject.strip():
            continue
        subj_low = subject.strip().lower()
        if subj_low in low_name or subj_low in rel_str.lower():
            return True, f"excluded_subject:{subject.strip()}"

    # 4. Excluded glob patterns
    for pat in excl.get("glob_patterns", []):
        if not isinstance(pat, str) or not pat.strip():
            continue
        if fnmatch.fnmatch(low_name, pat.strip().lower()) or fnmatch.fnmatch(rel_str.lower(), pat.strip().lower()):
            return True, f"excluded_pattern:{pat.strip()}"

    # 5. Excluded recent modification window (hours)
    recent_hours = float(excl.get("exclude_modified_within_hours", 0) or 0)
    if recent_hours > 0 and item.is_file():
        try:
            age_hours = (now_ts - item.stat().st_mtime) / 3600.0
            if age_hours < recent_hours:
                return True, f"excluded_recent_hours:<{recent_hours:g}h"
        except OSError:
            pass

    # 6. Excluded max file size (MB)
    max_mb = float(excl.get("max_file_size_mb", 0) or 0)
    if max_mb > 0 and item.is_file():
        try:
            size_mb = item.stat().st_size / (1024 * 1024)
            if size_mb > max_mb:
                return True, f"excluded_size:>{max_mb:g}MB"
        except OSError:
            pass

    return False, None


def is_temp_artifact(filename: str, rules: Dict[str, Any]) -> bool:
    patterns = rules.get("sort_red_tag", {}).get("temp_patterns", [])
    low = filename.lower()
    for pat in patterns:
        if fnmatch.fnmatch(low, str(pat).lower()):
            return True
    return False


def resolve_set_in_order_destination(
    item: Path,
    rules: Dict[str, Any],
    age_days: float,
    is_project_folder: bool = False,
) -> Tuple[str, str]:
    """
    Determine the 5S 'Set in Order' (Seiton) relative destination folder and reason.
    Returns (relative_dest_folder, routing_reason).
    """
    sio = rules.get("set_in_order", {})
    homes = sio.get("homes", DEFAULT_RULES["set_in_order"]["homes"])

    if item.is_dir():
        if is_project_folder:
            return homes.get("projects", "02_Projects"), "cohesive_project_folder"
        return homes.get("projects", "02_Projects"), "user_subfolder"

    low_name = item.name.lower()
    stem_tokens = set(re.split(r"[^a-z0-9]+", item.stem.lower()))

    # 1. Subject-based routing takes priority (items used together stored together!)
    for route in sio.get("subject_routes", []):
        keywords = route.get("keywords", [])
        dest = route.get("destination", "")
        if not dest:
            continue
        for kw in keywords:
            kw_low = str(kw).strip().lower()
            if not kw_low:
                continue
            if kw_low in stem_tokens or (len(kw_low) >= 4 and kw_low in low_name):
                return dest, f"subject_rule:{route.get('name', kw_low)}"

    # 2. Frequently / recently used items stay closest to the user (01_Active_Frequent)
    active_days = float(sio.get("active_frequent_days", 14) or 0)
    if sio.get("route_recent_to_active", True) and active_days > 0 and age_days <= active_days:
        return homes.get("active", "01_Active_Frequent"), f"active_recent:<={int(active_days)}d"

    # 3. Extension-based home routing
    ext = item.suffix.lower()
    ext_routes: Dict[str, List[str]] = sio.get("extension_routes", {})
    for dest, exts in ext_routes.items():
        if ext in [e.lower() for e in exts]:
            return dest, f"extension_home:{ext}"

    # 4. User installers (only reaches here if safety explicitly allowed user installers)
    if ext in {".msi", ".dmg", ".pkg", ".deb", ".rpm", ".appimage"}:
        return f"{homes.get('reference', '06_Reference')}/Installers", f"user_installer:{ext}"

    # 5. Fallback: Inbox for manual review/classification
    return homes.get("inbox", "00_Inbox_ToSort"), "unclassified_to_inbox"
