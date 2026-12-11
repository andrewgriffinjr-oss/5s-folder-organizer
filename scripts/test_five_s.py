#!/usr/bin/env python3
"""
Automated Verification Suite for the 5S (+6S Safety) Digital Folder Organizer.

Tests:
  1. 6S Safety Guardrails: blocks OS roots, Program Files, home dir, .exe/.dll/.sys,
     installed program directories, .git, node_modules, hidden files.
  2. Pre-Operation Exclusion Rules: excludes by extension, subject/keyword, and folder.
  3. Step 1 (Sort / Seiri): Red-Tags stale files, exact SHA-256 duplicates, temp clutter,
     and 0-byte files — both folder holding mode AND verified Review ZIP archive mode.
  4. Step 2 (Set in Order / Seiton): routes by subject, active/frequent proximity,
     extension home, and keeps cohesive project folders intact.
  5. Step 3 (Shine / Seiso): reports duplicates, empty folders, naming issues, hotspots.
  6. Step 4 (Standardize / Seiketsu): generates 5S_SOP.md and portable 5s-rules.json.
  7. Step 5 (Sustain / Shitsuke): computes 0-100 audit score, streak, badges, history.
  8. Recovery: Red-Tag single-item restore + full Transaction Undo (including from ZIP).
  9. Visual Web App HTTP API smoke test (health, safety-check, token enforcement).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import five_s_app
import five_s_engine as eng
from rules import load_rules, save_rules
from safety import check_item_safety, check_target_directory_safety


def _set_age_days(path: Path, days: float) -> None:
    ts = time.time() - (days * 86400.0)
    os.utime(path, (ts, ts))


class TestFiveSOrganizer(unittest.TestCase):
    def setUp(self) -> None:
        base = SCRIPT_DIR.parent / "_tmp_5s_test_runs"
        base.mkdir(parents=True, exist_ok=True)
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="sandbox_", dir=str(base)))
        self._test_base = base

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)
        try:
            if self._test_base.exists() and not any(self._test_base.iterdir()):
                self._test_base.rmdir()
        except OSError:
            pass

    def test_01_6s_safety_blocks_os_and_program_paths(self) -> None:
        # Home root must be blocked
        ok_home, _ = check_target_directory_safety(Path.home())
        self.assertFalse(ok_home, "Home root should be blocked by 6S safety")

        # OS / System roots (cross-platform check where present)
        if os.name == "nt":
            appdata = Path(os.environ.get("LOCALAPPDATA", "C:\\Windows"))
            for dangerous in (Path("C:\\"), Path("C:\\Windows"), Path("C:\\Program Files"), Path("C:\\Users"), appdata):
                if dangerous.exists():
                    ok, msg = check_target_directory_safety(dangerous)
                    self.assertFalse(ok, f"{dangerous} must be blocked!")
                    self.assertIn("6S SAFETY BLOCK", msg)
        else:
            for dangerous in (Path("/"), Path("/etc"), Path("/usr")):
                if dangerous.exists():
                    ok, _ = check_target_directory_safety(dangerous)
                    self.assertFalse(ok, f"{dangerous} must be blocked!")

        # Safe sandbox directory passes
        ok_sandbox, reason = check_target_directory_safety(self.tmp_dir)
        self.assertTrue(ok_sandbox, f"Expected safe sandbox, got: {reason}")

    def test_02_6s_item_safety_protects_programs_and_system_files(self) -> None:
        exe_file = self.tmp_dir / "tool.exe"
        dll_file = self.tmp_dir / "runtime.dll"
        sys_file = self.tmp_dir / "driver.sys"
        dot_file = self.tmp_dir / ".env"
        os_meta = self.tmp_dir / "desktop.ini"
        for f in (exe_file, dll_file, sys_file, dot_file, os_meta):
            f.write_text("do not touch", encoding="utf-8")

        # Installed program folder heuristic (contains exe + dll)
        prog_dir = self.tmp_dir / "MyPortableApp"
        prog_dir.mkdir()
        (prog_dir / "app.exe").write_bytes(b"MZ")
        (prog_dir / "core.dll").write_bytes(b"MZ")

        # Git folder
        git_dir = self.tmp_dir / ".git"
        git_dir.mkdir()
        (git_dir / "HEAD").write_text("ref: refs/heads/main", encoding="utf-8")

        for protected_item in (exe_file, dll_file, sys_file, dot_file, os_meta, prog_dir, git_dir):
            safe, reason = check_item_safety(protected_item, self.tmp_dir)
            self.assertFalse(safe, f"{protected_item.name} must be protected! Got: {reason}")

        # Normal user document should be safe
        doc = self.tmp_dir / "notes.txt"
        doc.write_text("hello 5s", encoding="utf-8")
        safe_doc, _ = check_item_safety(doc, self.tmp_dir)
        self.assertTrue(safe_doc)

    def test_03_pre_op_exclusions_and_full_5s_lifecycle_with_undo(self) -> None:
        # Build realistic messy folder
        # Protected program & system files (must NEVER move)
        (self.tmp_dir / "needed_app.exe").write_bytes(b"binary")
        (self.tmp_dir / "system_lib.dll").write_bytes(b"dll")

        # User-excluded by extension (.psd), subject ("confidential"), and folder ("DoNotTouch")
        (self.tmp_dir / "poster.psd").write_bytes(b"psd data")
        (self.tmp_dir / "2026_confidential_memo.pdf").write_bytes(b"secret")
        excl_dir = self.tmp_dir / "DoNotTouch"
        excl_dir.mkdir()
        (excl_dir / "keep.txt").write_text("stay here", encoding="utf-8")

        # Sort -> Red-Tag candidates: stale (>90d), duplicate, temp artifact, zero-byte
        stale_doc = self.tmp_dir / "old_report_2022.txt"
        stale_doc.write_text("very old report content", encoding="utf-8")
        _set_age_days(stale_doc, 150)

        dup_keep = self.tmp_dir / "photo_main.jpg"
        dup_copy = self.tmp_dir / "photo_duplicate.jpg"
        dup_keep.write_bytes(b"same-image-bytes-1234567890")
        dup_copy.write_bytes(b"same-image-bytes-1234567890")
        _set_age_days(dup_keep, 20)
        _set_age_days(dup_copy, 40)

        tmp_clutter = self.tmp_dir / "draft_backup.bak"
        tmp_clutter.write_text("backup junk", encoding="utf-8")

        zero_file = self.tmp_dir / "corrupt_empty.txt"
        zero_file.write_bytes(b"")

        # Set in Order candidates: subject route (Finance), recent active, media, cohesive project
        inv = self.tmp_dir / "2026_invoice_acme.pdf"
        inv.write_bytes(b"%PDF-1.4 invoice")
        _set_age_days(inv, 30)

        recent_note = self.tmp_dir / "today_scratchpad.md"
        recent_note.write_text("# Active work", encoding="utf-8")
        _set_age_days(recent_note, 1)

        proj_dir = self.tmp_dir / "WebAppProject"
        proj_dir.mkdir()
        (proj_dir / "package.json").write_text('{"name":"demo"}', encoding="utf-8")
        (proj_dir / "index.js").write_text("console.log(1);", encoding="utf-8")

        # Configure pre-operation rules
        rules = load_rules(self.tmp_dir)
        rules["exclusions"]["extensions"].append(".psd")
        rules["exclusions"]["subjects"].append("confidential")
        save_rules(self.tmp_dir, rules)

        # Dry-run plan
        plan = eng.plan_organization(self.tmp_dir, mode="full")
        self.assertEqual(plan["summary"]["protected_count"], 2)  # exe + dll
        self.assertEqual(plan["summary"]["excluded_count"], 3)   # psd + confidential + DoNotTouch
        self.assertEqual(plan["summary"]["sort_red_tag_count"], 4)  # stale, dup, bak, zero
        self.assertEqual(plan["summary"]["set_in_order_count"], 4)  # inv, recent_note, dup_keep, proj_dir

        # Apply WITH Review ZIP archive enabled!
        apply_res = eng.apply_plan(self.tmp_dir, plan, archive_redtag_zip=True)
        self.assertEqual(apply_res["error_count"], 0)
        self.assertEqual(apply_res["applied_count"], 8)
        self.assertIsNotNone(apply_res["zip_archive"])
        self.assertTrue((self.tmp_dir / apply_res["zip_archive"]).exists())

        # Verify protected and excluded items NEVER moved
        self.assertTrue((self.tmp_dir / "needed_app.exe").exists())
        self.assertTrue((self.tmp_dir / "system_lib.dll").exists())
        self.assertTrue((self.tmp_dir / "poster.psd").exists())
        self.assertTrue((self.tmp_dir / "2026_confidential_memo.pdf").exists())
        self.assertTrue((self.tmp_dir / "DoNotTouch" / "keep.txt").exists())

        # Verify Set in Order placements
        self.assertTrue((self.tmp_dir / "03_Documents" / "Finance" / "2026_invoice_acme.pdf").exists())
        self.assertTrue((self.tmp_dir / "01_Active_Frequent" / "today_scratchpad.md").exists())
        self.assertTrue((self.tmp_dir / "04_Media" / "Images" / "photo_main.jpg").exists())
        self.assertTrue((self.tmp_dir / "02_Projects" / "WebAppProject" / "package.json").exists())

        # Verify Red-Tag log created and item can be restored from ZIP
        rt_list = eng.list_red_tag_items(self.tmp_dir)
        self.assertEqual(rt_list["archived_zip"], 4)
        self.assertTrue((self.tmp_dir / "_5S_RedTag_Review" / "RED_TAG_LOG.md").exists())

        # Step 3: Shine
        shine = eng.run_shine(self.tmp_dir)
        self.assertEqual(shine["metrics"]["duplicate_group_count"], 0)
        self.assertTrue((self.tmp_dir / "_5S_System" / "SHINE_REPORT.md").exists())

        # Step 4: Standardize
        std = eng.run_standardize(self.tmp_dir)
        self.assertTrue(Path(std["sop_path"]).exists())

        # Step 5: Sustain Audit
        audit = eng.run_sustain_audit(self.tmp_dir)
        score = audit["latest"]["total_score"]
        self.assertGreaterEqual(score, 85, f"Expected organized workspace audit >=85, got {score}")
        self.assertEqual(audit["latest"]["streak"], 1)

        # Full Transaction Undo (restores both moved items AND zipped Red-Tag items!)
        undo_res = eng.undo_transaction(self.tmp_dir)
        self.assertTrue(undo_res["ok"])
        self.assertEqual(undo_res["restored_count"], 8)
        self.assertTrue((self.tmp_dir / "old_report_2022.txt").exists())
        self.assertTrue((self.tmp_dir / "2026_invoice_acme.pdf").exists())
        self.assertTrue((self.tmp_dir / "WebAppProject" / "package.json").exists())

    def test_04_single_redtag_restore_non_zip(self) -> None:
        stale = self.tmp_dir / "legacy_note.txt"
        stale.write_text("legacy", encoding="utf-8")
        _set_age_days(stale, 120)

        plan = eng.plan_organization(self.tmp_dir, mode="sort")
        eng.apply_plan(self.tmp_dir, plan, archive_redtag_zip=False)
        self.assertFalse(stale.exists())

        rt = eng.list_red_tag_items(self.tmp_dir)
        self.assertEqual(rt["pending_review"], 1)
        item_id = rt["items"][0]["id"]

        restored = eng.restore_red_tag_item(self.tmp_dir, item_id)
        self.assertTrue(restored["ok"])
        self.assertTrue(stale.exists())

    def test_05_web_app_api_smoke_and_security(self) -> None:
        token = "test-session-token-123"
        handler = five_s_app.create_handler(token, str(self.tmp_dir))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            # 1. GET / serves visual HTML
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp:
                body = resp.read().decode("utf-8")
                self.assertEqual(resp.status, 200)
                self.assertIn("5S Digital Folder Organizer", body)

            # 2. POST without token is rejected (403)
            req_no_tok = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/safety-check",
                data=json.dumps({"target": str(self.tmp_dir)}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req_no_tok)
            self.assertEqual(ctx.exception.code, 403)
            ctx.exception.close()

            # 3. POST with valid token succeeds
            req_ok = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/safety-check",
                data=json.dumps({"target": str(self.tmp_dir)}).encode("utf-8"),
                headers={"Content-Type": "application/json", "X-5S-Token": token},
                method="POST",
            )
            with urllib.request.urlopen(req_ok) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["safe"])
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
