#!/usr/bin/env python3
"""
5S (+ 6S Safety) Digital File & Folder Organizer Engine and CLI.

Implements all five 5S steps + 6S Safety with zero third-party dependencies:
  - 6S Safety     : Hard cross-platform OS/program protection, dry-run first, zero permanent deletion, 1-click Undo
  - 1. Sort       : Red-Tag holding area & optional verified ZIP archiving for stale, duplicate, temp, and 0-byte clutter
  - 2. Set in Order: Numbered visual homes, subject routing, active/frequent proximity, cohesive project preservation
  - 3. Shine      : Cleanliness & health inspection (duplicates, empty dirs, naming/path anomalies, hotspots, overdue tags)
  - 4. Standardize: Generates tailored 5S_SOP.md, visual map, checklists, and portable 5s-rules.json
  - 5. Sustain    : 0-100 5S Audit score, audit history, streaks, badges, and cross-platform schedule guidance
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
import uuid
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from rules import (  # noqa: E402
    DEFAULT_RULES,
    RED_TAG_DIR_NAME,
    RULES_FILENAME,
    SYSTEM_DIR_NAME,
    check_user_exclusions,
    get_5s_managed_top_folders,
    get_rules_path,
    is_temp_artifact,
    load_rules,
    resolve_set_in_order_destination,
    save_rules,
)
from safety import (  # noqa: E402
    check_item_safety,
    check_target_directory_safety,
    is_cohesive_project_dir,
    is_symlink_or_reparse,
    summarize_safety_policy,
)

TX_DIR_NAME = "transactions"
AUDIT_HISTORY_FILE = "audit_history.json"
RED_TAG_MANIFEST_FILE = "red_tag_manifest.json"
RED_TAG_LOG_FILE = "RED_TAG_LOG.md"
SOP_FILE = "5S_SOP.md"
SHINE_JSON_FILE = "last_shine_report.json"
SHINE_MD_FILE = "SHINE_REPORT.md"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso_now() -> str:
    return _utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def _today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _human_bytes(num_bytes: int) -> str:
    val = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{num_bytes} B"


def _sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> Optional[str]:
    h = hashlib.sha256()
    try:
        with path.open("rb") as f:
            while True:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def _unique_destination(dest: Path) -> Path:
    """Guarantee collision-safe destinations — NEVER overwrite an existing file or folder."""
    if not dest.exists():
        return dest
    stem = dest.stem
    suffix = dest.suffix
    parent = dest.parent
    counter = 1
    while True:
        candidate = parent / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def _ensure_safe_target(target: Path) -> Path:
    resolved = target.expanduser().resolve(strict=False)
    ok, reason = check_target_directory_safety(resolved)
    if not ok:
        raise PermissionError(reason)
    return resolved


def _collect_candidates(target_root: Path, rules: Dict[str, Any]) -> Tuple[List[Path], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Collect candidate files and folders to evaluate for Sort & Set in Order.
    Returns (safe_candidates, protected_items, excluded_items).
    """
    managed_tops = get_5s_managed_top_folders(rules)
    inbox_name = rules.get("set_in_order", {}).get("homes", {}).get("inbox", "00_Inbox_ToSort")
    allow_installers = bool(rules.get("safety", {}).get("allow_move_user_installers", False))
    keep_projects = bool(rules.get("safety", {}).get("keep_project_folders_intact", True))
    recursive = bool(rules.get("set_in_order", {}).get("organize_subfolders_recursively", False))

    now_ts = time.time()
    candidates: List[Path] = []
    protected: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []

    def inspect_entry(entry: Path, from_inbox: bool = False) -> None:
        rel = entry.relative_to(target_root).as_posix()
        safe, safety_reason = check_item_safety(entry, target_root, allow_move_user_installers=allow_installers)
        if not safe:
            protected.append({"path": rel, "type": "dir" if entry.is_dir() else "file", "reason": safety_reason})
            return

        is_excl, excl_reason = check_user_exclusions(entry, target_root, rules, now_ts)
        if is_excl:
            excluded.append({"path": rel, "type": "dir" if entry.is_dir() else "file", "reason": excl_reason})
            return

        if entry.is_dir():
            if keep_projects and is_cohesive_project_dir(entry):
                candidates.append(entry)
            elif recursive:
                try:
                    children = sorted(entry.iterdir(), key=lambda p: p.name.lower())
                except OSError:
                    protected.append({"path": rel, "type": "dir", "reason": "unreadable_directory"})
                    return
                for child in children:
                    inspect_entry(child, from_inbox=from_inbox)
            else:
                candidates.append(entry)
        else:
            candidates.append(entry)

    # 1. Inspect top-level entries (skipping 5S managed top folders)
    try:
        top_entries = sorted(target_root.iterdir(), key=lambda p: p.name.lower())
    except OSError as exc:
        raise RuntimeError(f"Unable to read target directory: {exc}") from exc

    for entry in top_entries:
        if entry.name.lower() in managed_tops:
            continue
        inspect_entry(entry, from_inbox=False)

    # 2. Also inspect loose items waiting inside 00_Inbox_ToSort (if it exists)
    inbox_dir = target_root / inbox_name
    if inbox_dir.exists() and inbox_dir.is_dir() and not is_symlink_or_reparse(inbox_dir):
        try:
            for entry in sorted(inbox_dir.iterdir(), key=lambda p: p.name.lower()):
                inspect_entry(entry, from_inbox=True)
        except OSError:
            pass

    return candidates, protected, excluded


def _detect_duplicates(file_paths: List[Path], target_root: Path) -> Dict[Path, str]:
    """
    Find exact SHA-256 duplicate files among candidate files.
    Returns mapping {duplicate_path: original_relative_path}.
    Keeps the newest file (tie-breaker: shortest path name) as the canonical copy.
    """
    by_size: Dict[int, List[Path]] = defaultdict(list)
    for fp in file_paths:
        try:
            sz = fp.stat().st_size
        except OSError:
            continue
        if sz > 0:
            by_size[sz].append(fp)

    duplicates: Dict[Path, str] = {}
    for _sz, group in by_size.items():
        if len(group) < 2:
            continue
        by_hash: Dict[str, List[Path]] = defaultdict(list)
        for fp in group:
            digest = _sha256_file(fp)
            if digest:
                by_hash[digest].append(fp)
        for _digest, same_files in by_hash.items():
            if len(same_files) < 2:
                continue
            # Keep newest mtime, then shortest relative path
            same_files.sort(
                key=lambda p: (
                    -(p.stat().st_mtime if p.exists() else 0),
                    len(p.relative_to(target_root).as_posix()),
                    p.name.lower(),
                )
            )
            keeper = same_files[0]
            keeper_rel = keeper.relative_to(target_root).as_posix()
            for dup in same_files[1:]:
                duplicates[dup] = keeper_rel
    return duplicates


def plan_organization(
    target: Path,
    mode: str = "full",
    custom_rules_path: Optional[Path] = None,
    rules_override: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Dry-run planner for 5S Sort (Seiri) and Set in Order (Seiton).
    Does NOT modify any files on disk.
    """
    target_root = _ensure_safe_target(target)
    rules = load_rules(target_root, custom_rules_path)
    if rules_override:
        from rules import deep_merge
        rules = deep_merge(rules, rules_override)
        rules["safety"]["never_delete_permanently"] = True
        rules["safety"]["protect_os_and_programs"] = True

    candidates, protected, excluded = _collect_candidates(target_root, rules)
    candidate_files = [p for p in candidates if p.is_file()]

    sort_cfg = rules.get("sort_red_tag", {})
    sio_cfg = rules.get("set_in_order", {})
    run_sort = mode in ("full", "sort") and bool(sort_cfg.get("enabled", True))
    run_sio = mode in ("full", "set-in-order") and bool(sio_cfg.get("enabled", True))

    duplicates = _detect_duplicates(candidate_files, target_root) if (run_sort and sort_cfg.get("red_tag_duplicates", True)) else {}

    now_ts = time.time()
    today = _today_str()
    stale_days = float(sort_cfg.get("stale_days", 90) or 90)
    review_days = int(sort_cfg.get("review_deadline_days", 30) or 30)
    review_deadline = (datetime.now() + timedelta(days=review_days)).strftime("%Y-%m-%d")

    actions: List[Dict[str, Any]] = []
    skipped_in_place: List[Dict[str, Any]] = []

    for item in candidates:
        rel_src = item.relative_to(target_root).as_posix()
        is_dir = item.is_dir()
        try:
            st = item.stat()
            size_bytes = 0 if is_dir else st.st_size
            mtime = st.st_mtime
        except OSError:
            protected.append({"path": rel_src, "type": "dir" if is_dir else "file", "reason": "stat_failed"})
            continue

        age_days = max(0.0, (now_ts - mtime) / 86400.0)

        # ---- Step 1: Sort (Seiri — Red-Tag Holding Area) ----
        red_tag_reason: Optional[str] = None
        red_tag_bucket: Optional[str] = None
        if run_sort and not is_dir:
            if item in duplicates:
                red_tag_reason = f"duplicate_of:{duplicates[item]}"
                red_tag_bucket = "Duplicates"
            elif sort_cfg.get("red_tag_zero_byte_files", True) and size_bytes == 0:
                red_tag_reason = "zero_byte_file"
                red_tag_bucket = "ZeroByte_Broken"
            elif sort_cfg.get("red_tag_temp_artifacts", True) and is_temp_artifact(item.name, rules):
                red_tag_reason = "temp_or_backup_artifact"
                red_tag_bucket = "Temp_Artifacts"
            elif stale_days > 0 and age_days >= stale_days:
                red_tag_reason = f"stale_unmodified:{int(age_days)}d>={int(stale_days)}d"
                red_tag_bucket = "Stale_Review"

        if red_tag_reason and red_tag_bucket:
            dest_rel = f"{RED_TAG_DIR_NAME}/{today}/{red_tag_bucket}/{item.name}"
            actions.append({
                "id": uuid.uuid4().hex[:10],
                "phase": "sort_red_tag",
                "type": "file",
                "source": rel_src,
                "destination": dest_rel,
                "reason": red_tag_reason,
                "bucket": red_tag_bucket,
                "size_bytes": size_bytes,
                "age_days": round(age_days, 1),
                "review_deadline": review_deadline,
            })
            continue

        # ---- Step 2: Set in Order (Seiton — Labeled Visual Homes) ----
        if run_sio:
            is_proj = is_dir and is_cohesive_project_dir(item)
            dest_folder, route_reason = resolve_set_in_order_destination(
                item, rules, age_days=age_days, is_project_folder=is_proj
            )
            dest_rel = f"{dest_folder}/{item.name}"
            # Skip no-op if already in the target folder
            if rel_src.lower() == dest_rel.lower():
                skipped_in_place.append({"path": rel_src, "reason": "already_in_home"})
                continue
            actions.append({
                "id": uuid.uuid4().hex[:10],
                "phase": "set_in_order",
                "type": "dir" if is_dir else "file",
                "source": rel_src,
                "destination": dest_rel,
                "reason": route_reason,
                "bucket": dest_folder,
                "size_bytes": size_bytes,
                "age_days": round(age_days, 1),
            })

    sort_actions = [a for a in actions if a["phase"] == "sort_red_tag"]
    sio_actions = [a for a in actions if a["phase"] == "set_in_order"]

    return {
        "plan_id": f"plan_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}",
        "created_at": _iso_now(),
        "target_root": str(target_root),
        "mode": mode,
        "dry_run": True,
        "safety_policy": summarize_safety_policy(),
        "summary": {
            "total_actions": len(actions),
            "sort_red_tag_count": len(sort_actions),
            "set_in_order_count": len(sio_actions),
            "protected_count": len(protected),
            "excluded_count": len(excluded),
            "already_in_place_count": len(skipped_in_place),
            "red_tag_bytes": sum(a["size_bytes"] for a in sort_actions),
            "set_in_order_bytes": sum(a["size_bytes"] for a in sio_actions),
        },
        "actions": actions,
        "protected_items": protected,
        "excluded_items": excluded,
        "skipped_in_place": skipped_in_place,
        "archive_to_zip_default": bool(sort_cfg.get("archive_to_zip", False)),
    }


def _load_red_tag_manifest(target_root: Path) -> Dict[str, Any]:
    path = target_root / RED_TAG_DIR_NAME / RED_TAG_MANIFEST_FILE
    if path.exists():
        try:
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("items"), list):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {"schema_version": "1.0", "items": []}


def _save_red_tag_manifest_and_log(target_root: Path, manifest: Dict[str, Any]) -> None:
    rt_dir = target_root / RED_TAG_DIR_NAME
    rt_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = rt_dir / RED_TAG_MANIFEST_FILE
    with manifest_path.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    # Regenerate human-readable RED_TAG_LOG.md
    items = manifest.get("items", [])
    pending = [i for i in items if i.get("status") == "pending_review"]
    archived = [i for i in items if i.get("status") == "archived_zip"]
    restored = [i for i in items if i.get("status") == "restored"]

    lines = [
        "# 5S Red-Tag Holding Area Log (Seiri — Sort)",
        "",
        f"> Last Updated: `{_iso_now()}`  ",
        f"> Pending Review: **{len(pending)}** | Bundled in ZIP Archive: **{len(archived)}** | Restored: **{len(restored)}**",
        "",
        "> **6S Safety Notice:** Nothing in this holding area has been permanently deleted. "
        "Review each item before its deadline and either restore it, keep it archived, or manually dispose of it yourself.",
        "",
        "## Pending & Archived Red-Tag Items",
        "",
        "| Tag ID | Status | Original Path | Current Location | Reason | Size | Tagged | Review By |",
        "| :--- | :--- | :--- | :--- | :--- | ---: | :--- | :--- |",
    ]
    for entry in items:
        if entry.get("status") == "restored":
            continue
        loc = entry.get("zip_archive") or entry.get("current_path", "")
        lines.append(
            f"| `{entry.get('id','')}` | {entry.get('status','')} | "
            f"`{entry.get('original_path','')}` | `{loc}` | "
            f"{entry.get('reason','')} | {_human_bytes(int(entry.get('size_bytes', 0)))} | "
            f"{entry.get('tagged_date','')} | {entry.get('review_deadline','')} |"
        )
    if not [e for e in items if e.get("status") != "restored"]:
        lines.append("| — | Clean | No items currently in Red-Tag holding | — | — | — | — | — |")

    (rt_dir / RED_TAG_LOG_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")


def apply_plan(
    target: Path,
    plan: Dict[str, Any],
    archive_redtag_zip: Optional[bool] = None,
    custom_rules_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Execute a planned 5S organization safely with full rollback journaling.
    NEVER deletes files permanently; NEVER touches OS/program files.
    """
    target_root = _ensure_safe_target(target)
    rules = load_rules(target_root, custom_rules_path)
    allow_installers = bool(rules.get("safety", {}).get("allow_move_user_installers", False))

    # Ensure rules file exists in _5S_System
    if not get_rules_path(target_root).exists():
        save_rules(target_root, rules)

    # Create standard visual homes when Set in Order is part of the plan
    if plan.get("mode") in ("full", "set-in-order"):
        homes = rules.get("set_in_order", {}).get("homes", DEFAULT_RULES["set_in_order"]["homes"])
        for folder_name in homes.values():
            if folder_name:
                (target_root / folder_name).mkdir(parents=True, exist_ok=True)

    use_zip = (
        archive_redtag_zip
        if archive_redtag_zip is not None
        else bool(plan.get("archive_to_zip_default", False))
    )

    tx_id = f"tx_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    executed_moves: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    red_tag_manifest = _load_red_tag_manifest(target_root)
    newly_red_tagged: List[Dict[str, Any]] = []

    for act in plan.get("actions", []):
        src = (target_root / act["source"]).resolve(strict=False)
        dest_planned = (target_root / act["destination"]).resolve(strict=False)

        # Re-verify 6S safety at apply time!
        try:
            src.relative_to(target_root)
            dest_planned.relative_to(target_root)
        except ValueError:
            errors.append({"source": act["source"], "error": "6S path boundary violation"})
            continue

        if not src.exists():
            errors.append({"source": act["source"], "error": "source_missing"})
            continue

        safe, safety_reason = check_item_safety(src, target_root, allow_move_user_installers=allow_installers)
        if not safe:
            errors.append({"source": act["source"], "error": f"6S_blocked:{safety_reason}"})
            continue

        dest_planned.parent.mkdir(parents=True, exist_ok=True)
        dest_actual = _unique_destination(dest_planned)

        try:
            shutil.move(str(src), str(dest_actual))
        except OSError as exc:
            errors.append({"source": act["source"], "error": str(exc)})
            continue

        actual_dest_rel = dest_actual.relative_to(target_root).as_posix()
        record = {
            "id": act.get("id") or uuid.uuid4().hex[:10],
            "phase": act["phase"],
            "type": act["type"],
            "source": act["source"],
            "destination": actual_dest_rel,
            "reason": act["reason"],
            "size_bytes": act.get("size_bytes", 0),
        }
        executed_moves.append(record)

        if act["phase"] == "sort_red_tag":
            rt_entry = {
                "id": record["id"],
                "status": "pending_review",
                "original_path": act["source"],
                "current_path": actual_dest_rel,
                "reason": act["reason"],
                "bucket": act.get("bucket", "Review"),
                "size_bytes": act.get("size_bytes", 0),
                "tagged_date": _today_str(),
                "review_deadline": act.get("review_deadline", ""),
                "tx_id": tx_id,
            }
            red_tag_manifest["items"].append(rt_entry)
            newly_red_tagged.append(rt_entry)

    # Optional: Pack newly Red-Tagged files into a verified ZIP archive for review
    zip_archive_rel: Optional[str] = None
    zip_entries_map: List[Dict[str, str]] = []
    if use_zip and newly_red_tagged:
        archives_dir = target_root / RED_TAG_DIR_NAME / "Review_Archives"
        archives_dir.mkdir(parents=True, exist_ok=True)
        zip_path = _unique_destination(archives_dir / f"RedTag_Review_{_today_str()}_{tx_id[-6:]}.zip")
        try:
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for rt_entry in newly_red_tagged:
                    fp = target_root / rt_entry["current_path"]
                    if fp.exists() and fp.is_file():
                        arcname = f"{rt_entry['bucket']}/{rt_entry['id']}_{fp.name}"
                        zf.write(fp, arcname=arcname)
                        zip_entries_map.append({
                            "id": rt_entry["id"],
                            "arcname": arcname,
                            "original_path": rt_entry["original_path"],
                            "staged_path": rt_entry["current_path"],
                        })
                zf.writestr(
                    "RED_TAG_BATCH_MANIFEST.json",
                    json.dumps(newly_red_tagged, indent=2, ensure_ascii=False),
                )
            # Verify ZIP integrity before cleaning up staged copies
            with zipfile.ZipFile(zip_path, "r") as zf:
                bad_file = zf.testzip()
                if bad_file is not None:
                    raise RuntimeError(f"ZIP verification failed on {bad_file}")

            zip_archive_rel = zip_path.relative_to(target_root).as_posix()
            # Safely remove staged duplicates now that ZIP is verified
            for entry_map in zip_entries_map:
                staged = target_root / entry_map["staged_path"]
                if staged.exists() and staged.is_file():
                    staged.unlink()
            for rt_entry in newly_red_tagged:
                rt_entry["status"] = "archived_zip"
                rt_entry["zip_archive"] = zip_archive_rel
                for entry_map in zip_entries_map:
                    if entry_map["id"] == rt_entry["id"]:
                        rt_entry["zip_member"] = entry_map["arcname"]
            # Clean empty staging subdirectories inside _5S_RedTag_Review/<today>
            _prune_empty_dirs(target_root / RED_TAG_DIR_NAME / _today_str())
        except Exception as exc:
            errors.append({"source": "red_tag_zip", "error": f"Archive zip skipped safely: {exc}"})

    if newly_red_tagged:
        _save_red_tag_manifest_and_log(target_root, red_tag_manifest)

    # Write transaction rollback journal
    tx_dir = target_root / SYSTEM_DIR_NAME / TX_DIR_NAME
    tx_dir.mkdir(parents=True, exist_ok=True)
    tx_record = {
        "tx_id": tx_id,
        "plan_id": plan.get("plan_id"),
        "applied_at": _iso_now(),
        "target_root": str(target_root),
        "mode": plan.get("mode", "full"),
        "status": "applied",
        "moves": executed_moves,
        "zip_archive": zip_archive_rel,
        "zip_entries": zip_entries_map,
        "errors": errors,
    }
    tx_path = tx_dir / f"{tx_id}.json"
    with tx_path.open("w", encoding="utf-8") as f:
        json.dump(tx_record, f, indent=2, ensure_ascii=False)

    return {
        "tx_id": tx_id,
        "tx_file": str(tx_path),
        "applied_count": len(executed_moves),
        "red_tagged_count": len(newly_red_tagged),
        "zip_archive": zip_archive_rel,
        "error_count": len(errors),
        "errors": errors,
    }


def _prune_empty_dirs(root_dir: Path) -> None:
    if not root_dir.exists() or not root_dir.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(root_dir, topdown=False):
        p = Path(dirpath)
        if not dirnames and not filenames:
            try:
                p.rmdir()
            except OSError:
                pass


def list_transactions(target: Path) -> List[Dict[str, Any]]:
    target_root = _ensure_safe_target(target)
    tx_dir = target_root / SYSTEM_DIR_NAME / TX_DIR_NAME
    if not tx_dir.exists():
        return []
    txs: List[Dict[str, Any]] = []
    for f in sorted(tx_dir.glob("tx_*.json"), reverse=True):
        try:
            with f.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            txs.append({
                "tx_id": data.get("tx_id"),
                "applied_at": data.get("applied_at"),
                "mode": data.get("mode"),
                "status": data.get("status"),
                "move_count": len(data.get("moves", [])),
                "zip_archive": data.get("zip_archive"),
            })
        except (OSError, json.JSONDecodeError):
            continue
    return txs


def undo_transaction(target: Path, tx_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Safely revert a previous 5S transaction (including restoring zipped Red-Tag items).
    """
    target_root = _ensure_safe_target(target)
    tx_dir = target_root / SYSTEM_DIR_NAME / TX_DIR_NAME
    if not tx_dir.exists():
        return {"ok": False, "error": "No transaction history found for this folder."}

    tx_file: Optional[Path] = None
    if tx_id:
        candidate = tx_dir / f"{tx_id}.json"
        if candidate.exists():
            tx_file = candidate
    else:
        for candidate in sorted(tx_dir.glob("tx_*.json"), reverse=True):
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
                if data.get("status") == "applied":
                    tx_file = candidate
                    break
            except (OSError, json.JSONDecodeError):
                continue

    if not tx_file:
        return {"ok": False, "error": "No applied transaction found to undo."}

    tx = json.loads(tx_file.read_text(encoding="utf-8"))
    if tx.get("status") == "reverted":
        return {"ok": False, "error": f"Transaction {tx.get('tx_id')} was already reverted."}

    restored = 0
    errors: List[Dict[str, Any]] = []
    zip_rel = tx.get("zip_archive")
    zip_entries_by_id = {e["id"]: e for e in tx.get("zip_entries", [])}

    # 1. Restore any files that were archived into a review ZIP
    if zip_rel:
        zip_path = target_root / zip_rel
        if zip_path.exists():
            try:
                with zipfile.ZipFile(zip_path, "r") as zf:
                    for _id, entry in zip_entries_by_id.items():
                        orig_dest = _unique_destination(target_root / entry["original_path"])
                        orig_dest.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(entry["arcname"]) as src_f, orig_dest.open("wb") as dst_f:
                            shutil.copyfileobj(src_f, dst_f)
                        restored += 1
                # Rename zip to .reverted.zip rather than permanently deleting it
                zip_path.rename(_unique_destination(zip_path.with_suffix(".reverted.zip")))
            except Exception as exc:
                errors.append({"path": zip_rel, "error": str(exc)})

    # 2. Reverse normal file/folder moves in reverse order
    for move in reversed(tx.get("moves", [])):
        if move.get("id") in zip_entries_by_id:
            continue
        cur = target_root / move["destination"]
        orig = target_root / move["source"]
        if not cur.exists():
            errors.append({"path": move["destination"], "error": "moved_item_not_found"})
            continue
        orig.parent.mkdir(parents=True, exist_ok=True)
        dest_restore = _unique_destination(orig)
        try:
            shutil.move(str(cur), str(dest_restore))
            restored += 1
        except OSError as exc:
            errors.append({"path": move["destination"], "error": str(exc)})

    # 3. Update Red-Tag manifest statuses
    manifest = _load_red_tag_manifest(target_root)
    changed_manifest = False
    for item in manifest.get("items", []):
        if item.get("tx_id") == tx.get("tx_id") and item.get("status") != "restored":
            item["status"] = "restored"
            item["restored_at"] = _iso_now()
            changed_manifest = True
    if changed_manifest:
        _save_red_tag_manifest_and_log(target_root, manifest)

    tx["status"] = "reverted"
    tx["reverted_at"] = _iso_now()
    tx_file.write_text(json.dumps(tx, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "ok": True,
        "tx_id": tx.get("tx_id"),
        "restored_count": restored,
        "error_count": len(errors),
        "errors": errors,
    }


def list_red_tag_items(target: Path) -> Dict[str, Any]:
    target_root = _ensure_safe_target(target)
    manifest = _load_red_tag_manifest(target_root)
    today = _today_str()
    items = []
    overdue_count = 0
    for entry in manifest.get("items", []):
        e = dict(entry)
        deadline = e.get("review_deadline", "")
        is_overdue = bool(deadline and e.get("status") in ("pending_review", "archived_zip") and deadline < today)
        e["overdue"] = is_overdue
        if is_overdue:
            overdue_count += 1
        items.append(e)
    return {
        "target_root": str(target_root),
        "total": len(items),
        "pending_review": sum(1 for i in items if i.get("status") == "pending_review"),
        "archived_zip": sum(1 for i in items if i.get("status") == "archived_zip"),
        "restored": sum(1 for i in items if i.get("status") == "restored"),
        "overdue": overdue_count,
        "items": items,
    }


def restore_red_tag_item(target: Path, item_id: str) -> Dict[str, Any]:
    """Restore a single Red-Tag item back to its original path."""
    target_root = _ensure_safe_target(target)
    manifest = _load_red_tag_manifest(target_root)
    match = next((i for i in manifest.get("items", []) if i.get("id") == item_id), None)
    if not match:
        return {"ok": False, "error": f"Red-Tag item '{item_id}' not found."}
    if match.get("status") == "restored":
        return {"ok": False, "error": f"Red-Tag item '{item_id}' was already restored."}

    orig_dest = _unique_destination(target_root / match["original_path"])
    orig_dest.parent.mkdir(parents=True, exist_ok=True)

    if match.get("status") == "archived_zip" and match.get("zip_archive") and match.get("zip_member"):
        zip_path = target_root / match["zip_archive"]
        if not zip_path.exists():
            return {"ok": False, "error": f"Archive zip missing: {match['zip_archive']}"}
        with zipfile.ZipFile(zip_path, "r") as zf:
            with zf.open(match["zip_member"]) as src_f, orig_dest.open("wb") as dst_f:
                shutil.copyfileobj(src_f, dst_f)
    else:
        cur_path = target_root / match["current_path"]
        if not cur_path.exists():
            return {"ok": False, "error": f"Red-Tag file missing at {match['current_path']}"}
        shutil.move(str(cur_path), str(orig_dest))

    match["status"] = "restored"
    match["restored_at"] = _iso_now()
    match["restored_to"] = orig_dest.relative_to(target_root).as_posix()
    _save_red_tag_manifest_and_log(target_root, manifest)
    return {"ok": True, "id": item_id, "restored_to": match["restored_to"]}


def run_shine(target: Path, custom_rules_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Step 3: Shine (Seiso) — Non-destructive workspace cleanliness & health inspection.
    Exposes clutter, duplicates, broken links, naming issues, long paths, empty dirs,
    and overdue Red-Tag reviews early.
    """
    target_root = _ensure_safe_target(target)
    rules = load_rules(target_root, custom_rules_path)
    shine_cfg = rules.get("shine", {})
    managed_tops = get_5s_managed_top_folders(rules)
    homes = rules.get("set_in_order", {}).get("homes", DEFAULT_RULES["set_in_order"]["homes"])
    inbox_name = homes.get("inbox", "00_Inbox_ToSort")

    long_path_limit = int(shine_cfg.get("long_path_warning_chars", 220) or 220)
    large_file_mb = float(shine_cfg.get("large_file_warning_mb", 250) or 250)

    total_files = 0
    total_dirs = 0
    total_bytes = 0
    empty_dirs: List[str] = []
    zero_byte_files: List[str] = []
    broken_symlinks: List[str] = []
    naming_issues: List[Dict[str, str]] = []
    long_paths: List[Dict[str, Any]] = []
    large_files: List[Dict[str, Any]] = []
    temp_artifacts: List[str] = []
    all_regular_files: List[Path] = []
    file_sizes_for_top: List[Tuple[int, str]] = []

    # Check loose items at root outside 5S homes
    loose_root_items: List[str] = []
    for entry in sorted(target_root.iterdir(), key=lambda p: p.name.lower()):
        if entry.name.lower() in managed_tops:
            continue
        safe, _ = check_item_safety(entry, target_root)
        if safe:
            loose_root_items.append(entry.name)

    inbox_count = 0
    inbox_dir = target_root / inbox_name
    if inbox_dir.exists() and inbox_dir.is_dir():
        try:
            inbox_count = sum(1 for _ in inbox_dir.iterdir())
        except OSError:
            pass

    for dirpath, dirnames, filenames in os.walk(target_root):
        cur_dir = Path(dirpath)
        rel_dir = cur_dir.relative_to(target_root)

        # Skip _5S_System, _5S_RedTag_Review, and protected system/tool directories
        dirnames[:] = [
            d for d in dirnames
            if d.lower() not in (SYSTEM_DIR_NAME.lower(), RED_TAG_DIR_NAME.lower())
            and check_item_safety(cur_dir / d, target_root)[0]
        ]

        if cur_dir != target_root:
            total_dirs += 1
            rel_dir_str = rel_dir.as_posix()
            # Flag empty dirs (excluding intentional top-level 5S homes)
            if not dirnames and not filenames and rel_dir_str.lower() not in managed_tops:
                empty_dirs.append(rel_dir_str)

        for fname in filenames:
            fp = cur_dir / fname
            rel_str = fp.relative_to(target_root).as_posix()

            if is_symlink_or_reparse(fp):
                if not fp.exists():
                    broken_symlinks.append(rel_str)
                continue

            safe, _ = check_item_safety(fp, target_root)
            if not safe:
                continue

            total_files += 1
            try:
                sz = fp.stat().st_size
            except OSError:
                continue

            total_bytes += sz
            all_regular_files.append(fp)
            file_sizes_for_top.append((sz, rel_str))

            if sz == 0:
                zero_byte_files.append(rel_str)
            if sz >= large_file_mb * 1024 * 1024:
                large_files.append({"path": rel_str, "size_bytes": sz, "size_human": _human_bytes(sz)})
            if len(str(fp)) >= long_path_limit:
                long_paths.append({"path": rel_str, "full_length": len(str(fp))})
            if is_temp_artifact(fname, rules):
                temp_artifacts.append(rel_str)

            # Naming hygiene checks
            issues = []
            if "  " in fname or fname != fname.strip():
                issues.append("extra_whitespace")
            if re.search(r"(\(\d+\)| - Copy|Copy of )", fname, re.IGNORECASE):
                issues.append("copy_suffix_clutter")
            if re.search(r"[<>:\"|?*]", fname):
                issues.append("unsafe_characters")
            if issues:
                naming_issues.append({"path": rel_str, "issues": ", ".join(issues)})

    # Duplicate detection across regular files
    by_size: Dict[int, List[Path]] = defaultdict(list)
    for fp in all_regular_files:
        try:
            sz = fp.stat().st_size
            if sz > 0:
                by_size[sz].append(fp)
        except OSError:
            continue

    duplicate_groups: List[Dict[str, Any]] = []
    wasted_bytes = 0
    for sz, grp in by_size.items():
        if len(grp) < 2:
            continue
        by_hash: Dict[str, List[Path]] = defaultdict(list)
        for fp in grp:
            dg = _sha256_file(fp)
            if dg:
                by_hash[dg].append(fp)
        for dg, same in by_hash.items():
            if len(same) > 1:
                rels = sorted(p.relative_to(target_root).as_posix() for p in same)
                group_waste = sz * (len(same) - 1)
                wasted_bytes += group_waste
                duplicate_groups.append({
                    "sha256_short": dg[:12],
                    "size_bytes": sz,
                    "size_human": _human_bytes(sz),
                    "wasted_bytes": group_waste,
                    "files": rels,
                })

    file_sizes_for_top.sort(reverse=True)
    top_largest = [
        {"path": p, "size_bytes": s, "size_human": _human_bytes(s)}
        for s, p in file_sizes_for_top[:10]
    ]

    rt_info = list_red_tag_items(target_root)

    report = {
        "generated_at": _iso_now(),
        "target_root": str(target_root),
        "metrics": {
            "total_files": total_files,
            "total_dirs": total_dirs,
            "total_bytes": total_bytes,
            "total_size_human": _human_bytes(total_bytes),
            "loose_root_count": len(loose_root_items),
            "inbox_backlog_count": inbox_count,
            "duplicate_group_count": len(duplicate_groups),
            "duplicate_wasted_bytes": wasted_bytes,
            "duplicate_wasted_human": _human_bytes(wasted_bytes),
            "empty_dir_count": len(empty_dirs),
            "zero_byte_count": len(zero_byte_files),
            "temp_artifact_count": len(temp_artifacts),
            "broken_symlink_count": len(broken_symlinks),
            "naming_issue_count": len(naming_issues),
            "long_path_count": len(long_paths),
            "large_file_count": len(large_files),
            "red_tag_pending_count": rt_info["pending_review"],
            "red_tag_overdue_count": rt_info["overdue"],
        },
        "findings": {
            "loose_root_items": loose_root_items[:100],
            "duplicate_groups": duplicate_groups[:50],
            "empty_dirs": empty_dirs[:100],
            "zero_byte_files": zero_byte_files[:100],
            "temp_artifacts": temp_artifacts[:100],
            "broken_symlinks": broken_symlinks[:100],
            "naming_issues": naming_issues[:100],
            "long_paths": long_paths[:100],
            "large_files": large_files[:50],
            "top_largest_files": top_largest,
        },
    }

    sys_dir = target_root / SYSTEM_DIR_NAME
    sys_dir.mkdir(parents=True, exist_ok=True)
    (sys_dir / SHINE_JSON_FILE).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    _write_shine_markdown(sys_dir / SHINE_MD_FILE, report)
    return report


def _write_shine_markdown(path: Path, report: Dict[str, Any]) -> None:
    m = report["metrics"]
    f = report["findings"]
    lines = [
        "# 5S Shine Inspection Report (Seiso)",
        "",
        f"> Generated: `{report['generated_at']}`  ",
        f"> Workspace: `{report['target_root']}`",
        "",
        "## Health Snapshot",
        "",
        "| Metric | Value |",
        "| :--- | ---: |",
        f"| Files Scanned | {m['total_files']} ({m['total_size_human']}) |",
        f"| Loose Root Items | {m['loose_root_count']} |",
        f"| Inbox Backlog (`00_Inbox_ToSort`) | {m['inbox_backlog_count']} |",
        f"| Exact Duplicate Groups | {m['duplicate_group_count']} (reclaimable: {m['duplicate_wasted_human']}) |",
        f"| Temp / Backup Artifacts | {m['temp_artifact_count']} |",
        f"| Zero-Byte Files | {m['zero_byte_count']} |",
        f"| Empty Folders | {m['empty_dir_count']} |",
        f"| Naming Hygiene Issues | {m['naming_issue_count']} |",
        f"| Long Paths | {m['long_path_count']} |",
        f"| Broken Symlinks | {m['broken_symlink_count']} |",
        f"| Red-Tag Pending / Overdue | {m['red_tag_pending_count']} / {m['red_tag_overdue_count']} |",
        "",
    ]
    if f["duplicate_groups"]:
        lines.append("## Exact Duplicates")
        lines.append("")
        for grp in f["duplicate_groups"][:20]:
            lines.append(f"- **{grp['size_human']}** (`{grp['sha256_short']}`): " + ", ".join(f"`{x}`" for x in grp["files"]))
        lines.append("")
    if f["top_largest_files"]:
        lines.append("## Top Storage Hotspots")
        lines.append("")
        for item in f["top_largest_files"]:
            lines.append(f"- `{item['path']}` — **{item['size_human']}**")
        lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_standardize(target: Path, custom_rules_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Step 4: Standardize (Seiketsu) — Write the tailored 5S_SOP.md, visual folder map,
    exclusion rule summary, and Daily/Weekly/Monthly checklists into _5S_System/.
    """
    target_root = _ensure_safe_target(target)
    rules = load_rules(target_root, custom_rules_path)
    rules_path = save_rules(target_root, rules)

    sio = rules.get("set_in_order", {})
    homes = sio.get("homes", DEFAULT_RULES["set_in_order"]["homes"])
    excl = rules.get("exclusions", {})
    std = rules.get("standardize", {})
    sort_cfg = rules.get("sort_red_tag", {})

    sop_lines = [
        f"# 5S Digital Workplace Standard Operating Procedure (SOP)",
        "",
        f"> **Workspace:** `{target_root}`  ",
        f"> **Profile:** {rules.get('profile_name', 'Standard 5S Digital Workspace')}  ",
        f"> **Updated:** `{_iso_now()}`",
        "",
        "---",
        "",
        "## 0. Safety Standard (6th S — Non-Negotiable)",
        "",
        "- **Never delete permanently:** Questionable, stale, or duplicate files are moved to `_5S_RedTag_Review/` for human review.",
        "- **OS & Program Protection:** Operating system directories, installed programs, runtime libraries (`.dll`, `.sys`, `.so`, `.dylib`, `.exe`, `.app`), hidden/system files, symlinks, `.git`, and virtual environments are strictly untouched.",
        "- **Dry-Run & Rollback:** Every automated organization previews changes before applying and saves a reversible transaction log in `_5S_System/transactions/`.",
        "",
        "---",
        "",
        "## 1. Visual Folder Map (Set in Order — Seiton)",
        "",
        "Every file has one clear, numbered home. Frequently used items stay closest to the top; items used together stay together.",
        "",
        "| Folder | Purpose |",
        "| :--- | :--- |",
        f"| `{homes.get('inbox', '00_Inbox_ToSort')}/` | Temporary landing zone for incoming files before sorting |",
        f"| `{homes.get('active', '01_Active_Frequent')}/` | Frequently / recently active files (modified within {sio.get('active_frequent_days', 14)} days) |",
        f"| `{homes.get('projects', '02_Projects')}/` | Cohesive project folders (kept intact; never split apart) |",
        f"| `{homes.get('documents', '03_Documents')}/` | Organized documents (Finance, Legal, Notes, Spreadsheets, Presentations) |",
        f"| `{homes.get('media', '04_Media')}/` | Images, Audio, Video, and Design assets |",
        f"| `{homes.get('data_code', '05_Data_and_Code')}/` | Datasets, Scripts, and Code |",
        f"| `{homes.get('reference', '06_Reference')}/` | Manuals, Archives, Ebooks, and Read-Only Reference |",
        f"| `{homes.get('archive', '99_Archive')}/` | Completed / long-term cold storage |",
        f"| `{RED_TAG_DIR_NAME}/` | Red-Tag Holding Area for items awaiting keep/archive/dispose review |",
        f"| `{SYSTEM_DIR_NAME}/` | 5S SOP, `5s-rules.json`, Shine reports, Audit history, and Undo logs |",
        "",
        "---",
        "",
        "## 2. Pre-Operation Exclusion Rules",
        "",
        "Items matching these rules are **skipped automatically** before Sort or Set in Order:",
        "",
        f"- **Excluded Extensions:** {', '.join(f'`{e}`' for e in excl.get('extensions', [])) or '_None_'}",
        f"- **Excluded Subjects / Keywords:** {', '.join(f'`{s}`' for s in excl.get('subjects', [])) or '_None_'}",
        f"- **Excluded Folders:** {', '.join(f'`{d}`' for d in excl.get('folders', [])) or '_None_'}",
        f"- **Excluded Patterns:** {', '.join(f'`{p}`' for p in excl.get('glob_patterns', [])) or '_None_'}",
        f"- **Recent Modification Shield:** {excl.get('exclude_modified_within_hours', 0)} hours",
        "",
        "## 3. Sort (Red-Tag) Criteria",
        "",
        f"- **Stale Threshold:** Unmodified for >= **{sort_cfg.get('stale_days', 90)} days**",
        f"- **Review Deadline:** **{sort_cfg.get('review_deadline_days', 30)} days** from tagging date",
        f"- **Exact Duplicates:** {'Red-Tagged (newest copy kept)' if sort_cfg.get('red_tag_duplicates', True) else 'Disabled'}",
        f"- **Temp / Backup Artifacts:** {'Red-Tagged' if sort_cfg.get('red_tag_temp_artifacts', True) else 'Disabled'}",
        f"- **Zero-Byte Files:** {'Red-Tagged' if sort_cfg.get('red_tag_zero_byte_files', True) else 'Disabled'}",
        "",
        "## 4. Naming Convention",
        "",
        f"- Preferred format: `{std.get('naming_convention', 'YYYY-MM-DD_Subject_Description.ext')}`",
        "- Avoid `Copy of ...`, `(1)`, double spaces, and paths over 220 characters.",
        "",
        "---",
        "",
        "## 5. Standard 5S Routines & Checklists (Sustain — Shitsuke)",
        "",
        f"### Daily ({std.get('daily_shine_minutes', 2)} minutes — Shine)",
        "- [ ] Drop new downloads/files into `00_Inbox_ToSort/` instead of cluttering root.",
        "- [ ] Move active files you finished today into their numbered home.",
        "",
        f"### Weekly ({std.get('weekly_sort_day', 'Friday')} — 10 minutes — Sort & Set in Order)",
        "- [ ] Run a 5S Dry-Run Plan and clear `00_Inbox_ToSort/` to zero.",
        "- [ ] Review pending items in `_5S_RedTag_Review/RED_TAG_LOG.md`.",
        "- [ ] Restore anything still needed; archive completed batches.",
        "",
        f"### Monthly (Day {std.get('monthly_audit_day', 1)} — 15 minutes — Shine & Audit)",
        "- [ ] Run `shine` inspection to spot duplicates, empty folders, and storage hotspots.",
        "- [ ] Run `audit` to record your 5S Score (target: **85+/100**) and maintain your streak.",
        "- [ ] Move finished projects from `02_Projects/` to `99_Archive/YYYY/`.",
        "",
    ]

    sop_path = target_root / SYSTEM_DIR_NAME / SOP_FILE
    sop_path.write_text("\n".join(sop_lines), encoding="utf-8")

    return {
        "ok": True,
        "sop_path": str(sop_path),
        "rules_path": str(rules_path),
    }


def run_sustain_audit(target: Path, custom_rules_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Step 5: Sustain (Shitsuke) — Score the workspace across all 5 pillars (0-100),
    record audit history, track streaks & badges, and output actionable improvements.
    """
    target_root = _ensure_safe_target(target)
    rules = load_rules(target_root, custom_rules_path)
    shine = run_shine(target_root, custom_rules_path)
    m = shine["metrics"]

    # 1. Sort Score (0-20)
    sort_score = 20
    sort_score -= min(6, m["duplicate_group_count"] * 2)
    sort_score -= min(5, m["temp_artifact_count"])
    sort_score -= min(4, m["zero_byte_count"])
    sort_score -= min(5, m["red_tag_overdue_count"] * 2)
    sort_score = max(0, sort_score)

    # 2. Set in Order Score (0-20)
    homes = rules.get("set_in_order", {}).get("homes", DEFAULT_RULES["set_in_order"]["homes"])
    present_homes = sum(1 for h in homes.values() if (target_root / h).is_dir())
    home_ratio = present_homes / max(1, len(homes))
    sio_score = round(10 * home_ratio) + 10
    sio_score -= min(8, m["loose_root_count"])
    sio_score -= min(4, max(0, m["inbox_backlog_count"] - 5))
    sio_score = max(0, min(20, sio_score))

    # 3. Shine Score (0-20)
    shine_score = 20
    shine_score -= min(6, m["empty_dir_count"])
    shine_score -= min(6, m["naming_issue_count"])
    shine_score -= min(4, m["broken_symlink_count"] * 2)
    shine_score -= min(4, m["long_path_count"])
    shine_score = max(0, shine_score)

    # 4. Standardize Score (0-20)
    sys_dir = target_root / SYSTEM_DIR_NAME
    has_rules = (sys_dir / RULES_FILENAME).exists()
    has_sop = (sys_dir / SOP_FILE).exists()
    has_shine = (sys_dir / SHINE_MD_FILE).exists()
    std_score = (8 if has_rules else 0) + (8 if has_sop else 0) + (4 if has_shine else 0)

    # Load previous audit history
    hist_path = sys_dir / AUDIT_HISTORY_FILE
    history: List[Dict[str, Any]] = []
    if hist_path.exists():
        try:
            loaded = json.loads(hist_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history = loaded
        except (OSError, json.JSONDecodeError):
            history = []

    # 5. Sustain Score (0-20)
    prev_streak = history[-1].get("streak", 0) if history else 0
    base_4s = sort_score + sio_score + shine_score + std_score
    sustain_score = 10  # Running the audit itself earns 10 baseline points
    if m["red_tag_overdue_count"] == 0:
        sustain_score += 5
    if base_4s >= 65:
        sustain_score += 5
    sustain_score = min(20, sustain_score)

    total_score = sort_score + sio_score + shine_score + std_score + sustain_score
    streak = (prev_streak + 1) if total_score >= 80 else 0

    grade = (
        "A+ (5S Exemplar)" if total_score >= 95
        else "A (Sustained 5S)" if total_score >= 85
        else "B (Organized)" if total_score >= 75
        else "C (Needs Tuning)" if total_score >= 60
        else "D (Clutter Alert)"
    )

    badges: List[str] = ["6S Safety Verified"]
    if m["loose_root_count"] == 0 and m["inbox_backlog_count"] == 0:
        badges.append("Zero-Inbox Champion")
    if m["duplicate_group_count"] == 0 and m["temp_artifact_count"] == 0:
        badges.append("Clutter-Free Workspace")
    if has_sop and has_rules:
        badges.append("Standardized Team SOP")
    if streak >= 3:
        badges.append(f"{streak}x Sustain Streak")

    recommendations: List[str] = []
    if m["loose_root_count"] > 0:
        recommendations.append(f"Run a 5S plan/apply to place {m['loose_root_count']} loose root item(s) into numbered homes.")
    if m["duplicate_group_count"] > 0:
        recommendations.append(f"Run Sort (Red-Tag) to review {m['duplicate_group_count']} duplicate group(s) ({m['duplicate_wasted_human']} reclaimable).")
    if m["temp_artifact_count"] > 0 or m["zero_byte_count"] > 0:
        recommendations.append("Move temp/backup artifacts and zero-byte files to the Red-Tag holding area.")
    if m["red_tag_overdue_count"] > 0:
        recommendations.append(f"Review {m['red_tag_overdue_count']} overdue Red-Tag item(s) in _5S_RedTag_Review/RED_TAG_LOG.md.")
    if not has_sop or not has_rules:
        recommendations.append("Run `standardize` to generate _5S_System/5S_SOP.md and save portable 5s-rules.json.")
    if not recommendations:
        recommendations.append("Workspace is in top 5S shape! Keep your weekly 10-minute Sustain check-in.")

    audit_entry = {
        "audited_at": _iso_now(),
        "total_score": total_score,
        "grade": grade,
        "pillars": {
            "sort": sort_score,
            "set_in_order": sio_score,
            "shine": shine_score,
            "standardize": std_score,
            "sustain": sustain_score,
        },
        "streak": streak,
        "badges": badges,
        "recommendations": recommendations,
        "metrics": m,
    }

    history.append(audit_entry)
    history = history[-100:]  # Keep last 100 audits
    sys_dir.mkdir(parents=True, exist_ok=True)
    hist_path.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "target_root": str(target_root),
        "latest": audit_entry,
        "history_count": len(history),
        "recent_history": history[-10:],
    }


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="five_s_engine",
        description="5S (+6S Safety) Digital File & Folder Organizer — Cross-Platform CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_safe = sub.add_parser("safety-check", help="Verify a folder passes 6S OS/program safety checks")
    p_safe.add_argument("target", help="Target directory path")

    p_init = sub.add_parser("init-rules", help="Initialize or update pre-operation 5s-rules.json")
    p_init.add_argument("target", help="Target directory path")
    p_init.add_argument("--preset", help="Optional path to a preset JSON file")
    p_init.add_argument("--exclude-ext", action="append", default=[], help="Add excluded file extension (repeatable)")
    p_init.add_argument("--exclude-subject", action="append", default=[], help="Add excluded subject keyword (repeatable)")
    p_init.add_argument("--exclude-folder", action="append", default=[], help="Add excluded folder name (repeatable)")
    p_init.add_argument("--stale-days", type=int, help="Days unmodified before Red-Tagging in Sort phase")

    p_plan = sub.add_parser("plan", help="Dry-run 5S Sort + Set in Order (no files modified)")
    p_plan.add_argument("target", help="Target directory path")
    p_plan.add_argument("--mode", choices=["full", "sort", "set-in-order"], default="full")
    p_plan.add_argument("--rules", help="Optional custom rules JSON path")
    p_plan.add_argument("--save-plan", help="Save plan JSON to a file path")

    p_apply = sub.add_parser("apply", help="Apply a 5S plan safely with rollback journal")
    p_apply.add_argument("target", help="Target directory path")
    p_apply.add_argument("--mode", choices=["full", "sort", "set-in-order"], default="full")
    p_apply.add_argument("--plan", help="Optional previously saved plan JSON file")
    p_apply.add_argument("--rules", help="Optional custom rules JSON path")
    p_apply.add_argument("--archive-zip", action="store_true", help="Bundle Red-Tagged files into a verified review ZIP")
    p_apply.add_argument("--confirm", action="store_true", required=True, help="Required explicit confirmation to move files")

    p_rt = sub.add_parser("redtag-list", help="List Red-Tag Holding Area items and deadlines")
    p_rt.add_argument("target", help="Target directory path")

    p_rtr = sub.add_parser("redtag-restore", help="Restore a Red-Tag item back to its original path")
    p_rtr.add_argument("target", help="Target directory path")
    p_rtr.add_argument("--id", required=True, help="Red-Tag item ID")

    p_shine = sub.add_parser("shine", help="Step 3 (Seiso): Run cleanliness & health inspection")
    p_shine.add_argument("target", help="Target directory path")
    p_shine.add_argument("--rules", help="Optional custom rules JSON path")

    p_std = sub.add_parser("standardize", help="Step 4 (Seiketsu): Generate 5S_SOP.md & checklists")
    p_std.add_argument("target", help="Target directory path")
    p_std.add_argument("--rules", help="Optional custom rules JSON path")

    p_aud = sub.add_parser("audit", help="Step 5 (Shitsuke): Run 5S Audit (0-100) & update streak")
    p_aud.add_argument("target", help="Target directory path")
    p_aud.add_argument("--rules", help="Optional custom rules JSON path")

    p_undo = sub.add_parser("undo", help="Rollback a previous 5S transaction")
    p_undo.add_argument("target", help="Target directory path")
    p_undo.add_argument("--tx", help="Specific transaction ID (defaults to latest applied)")

    p_tx = sub.add_parser("history", help="List applied/reverted transactions")
    p_tx.add_argument("target", help="Target directory path")

    p_ui = sub.add_parser("ui", help="Launch the local visual 5S Web Dashboard App")
    p_ui.add_argument("--target", help="Optional initial target directory")
    p_ui.add_argument("--port", type=int, default=8765, help="Localhost port (default 8765)")
    p_ui.add_argument("--no-browser", action="store_true", help="Do not auto-open the web browser")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_cli()
    args = parser.parse_args(argv)

    try:
        if args.command == "safety-check":
            target = Path(args.target).expanduser().resolve(strict=False)
            ok, reason = check_target_directory_safety(target)
            _print_json({
                "target": str(target),
                "safe": ok,
                "reason": reason,
                "policy": summarize_safety_policy(),
            })
            return 0 if ok else 2

        if args.command == "init-rules":
            target = _ensure_safe_target(Path(args.target))
            preset_path = Path(args.preset) if args.preset else None
            rules = load_rules(target, preset_path)
            if args.exclude_ext:
                existing = set(rules["exclusions"]["extensions"])
                for e in args.exclude_ext:
                    existing.add(e if e.startswith(".") else f".{e}")
                rules["exclusions"]["extensions"] = sorted(existing)
            if args.exclude_subject:
                existing = set(rules["exclusions"]["subjects"])
                existing.update(args.exclude_subject)
                rules["exclusions"]["subjects"] = sorted(existing)
            if args.exclude_folder:
                existing = set(rules["exclusions"]["folders"])
                existing.update(args.exclude_folder)
                rules["exclusions"]["folders"] = sorted(existing)
            if args.stale_days is not None:
                rules["sort_red_tag"]["stale_days"] = max(1, int(args.stale_days))
            saved = save_rules(target, rules)
            _print_json({"ok": True, "rules_path": str(saved), "rules": rules})
            return 0

        if args.command == "plan":
            rules_p = Path(args.rules) if args.rules else None
            plan = plan_organization(Path(args.target), mode=args.mode, custom_rules_path=rules_p)
            if args.save_plan:
                Path(args.save_plan).write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
            _print_json(plan)
            return 0

        if args.command == "apply":
            rules_p = Path(args.rules) if args.rules else None
            if args.plan:
                plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
            else:
                plan = plan_organization(Path(args.target), mode=args.mode, custom_rules_path=rules_p)
            result = apply_plan(
                Path(args.target),
                plan,
                archive_redtag_zip=True if args.archive_zip else None,
                custom_rules_path=rules_p,
            )
            _print_json(result)
            return 0

        if args.command == "redtag-list":
            _print_json(list_red_tag_items(Path(args.target)))
            return 0

        if args.command == "redtag-restore":
            res = restore_red_tag_item(Path(args.target), args.id)
            _print_json(res)
            return 0 if res.get("ok") else 1

        if args.command == "shine":
            rules_p = Path(args.rules) if args.rules else None
            _print_json(run_shine(Path(args.target), custom_rules_path=rules_p))
            return 0

        if args.command == "standardize":
            rules_p = Path(args.rules) if args.rules else None
            _print_json(run_standardize(Path(args.target), custom_rules_path=rules_p))
            return 0

        if args.command == "audit":
            rules_p = Path(args.rules) if args.rules else None
            _print_json(run_sustain_audit(Path(args.target), custom_rules_path=rules_p))
            return 0

        if args.command == "undo":
            res = undo_transaction(Path(args.target), tx_id=args.tx)
            _print_json(res)
            return 0 if res.get("ok") else 1

        if args.command == "history":
            _print_json({"transactions": list_transactions(Path(args.target))})
            return 0

        if args.command == "ui":
            from five_s_app import run_server
            run_server(port=args.port, initial_target=args.target, open_browser=not args.no_browser)
            return 0

    except PermissionError as exc:
        _print_json({"ok": False, "error": str(exc), "blocked_by_6s_safety": True})
        return 2
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
