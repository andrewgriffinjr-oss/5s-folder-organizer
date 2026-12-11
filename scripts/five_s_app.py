#!/usr/bin/env python3
"""
Visual 5S (+6S Safety) Digital Folder Organizer Web App.

Zero external dependencies — runs on Python 3 standard library (`http.server`)
across Windows, macOS, and Linux, bound strictly to 127.0.0.1 with a per-session
security token.
"""

from __future__ import annotations

import argparse
import html
import json
import secrets
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from five_s_engine import (  # noqa: E402
    apply_plan,
    list_red_tag_items,
    list_transactions,
    plan_organization,
    restore_red_tag_item,
    run_shine,
    run_standardize,
    run_sustain_audit,
    undo_transaction,
)
from rules import load_rules, save_rules  # noqa: E402
from safety import check_target_directory_safety, summarize_safety_policy  # noqa: E402


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>5S (+6S Safety) Digital Folder Organizer</title>
<style>
  :root {
    --bg: #0f172a;
    --surface: #1e293b;
    --surface-2: #273549;
    --border: #334155;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --primary: #38bdf8;
    --primary-strong: #0284c7;
    --green: #22c55e;
    --amber: #f59e0b;
    --red: #ef4444;
    --purple: #a855f7;
    --radius: 12px;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
  }
  header {
    background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
    border-bottom: 1px solid var(--border);
    padding: 18px 28px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .brand-badge {
    background: linear-gradient(135deg, var(--primary), var(--purple));
    color: #0b1120;
    font-weight: 800;
    font-size: 16px;
    padding: 8px 12px;
    border-radius: 10px;
    letter-spacing: 0.5px;
  }
  .brand h1 { margin: 0; font-size: 19px; }
  .brand p { margin: 0; font-size: 12px; color: var(--muted); }
  .safety-pill {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: rgba(34, 197, 94, 0.12);
    border: 1px solid rgba(34, 197, 94, 0.4);
    color: #86efac;
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
  }
  main { max-width: 1280px; margin: 0 auto; padding: 22px 24px 60px; }
  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 18px 20px;
    margin-bottom: 18px;
  }
  .card h2 { margin: 0 0 12px; font-size: 16px; display: flex; align-items: center; gap: 8px; }
  .card h3 { margin: 14px 0 8px; font-size: 14px; color: var(--primary); }
  .target-bar {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
  }
  input[type="text"], input[type="number"], select, textarea {
    background: #0b1220;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 9px 12px;
    font-size: 13px;
    font-family: inherit;
  }
  input[type="text"]:focus, input[type="number"]:focus, select:focus, textarea:focus {
    outline: none;
    border-color: var(--primary);
  }
  .target-bar input[type="text"] { flex: 1; min-width: 280px; font-family: ui-monospace, Consolas, monospace; }
  button {
    background: var(--surface-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 9px 14px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.15s ease;
  }
  button:hover { border-color: var(--primary); background: #2f4058; }
  button.primary { background: var(--primary-strong); border-color: var(--primary); color: #fff; }
  button.primary:hover { background: #0369a1; }
  button.success { background: #15803d; border-color: #22c55e; color: #fff; }
  button.success:hover { background: #166534; }
  button.warn { background: #b45309; border-color: #f59e0b; color: #fff; }
  button.danger { background: #b91c1c; border-color: #ef4444; color: #fff; }
  button:disabled { opacity: 0.45; cursor: not-allowed; }
  .status-banner {
    margin-top: 12px;
    padding: 10px 14px;
    border-radius: 8px;
    font-size: 13px;
    display: none;
  }
  .status-banner.show { display: block; }
  .status-banner.ok { background: rgba(34, 197, 94, 0.14); border: 1px solid rgba(34, 197, 94, 0.45); color: #bbf7d0; }
  .status-banner.err { background: rgba(239, 68, 68, 0.14); border: 1px solid rgba(239, 68, 68, 0.5); color: #fecaca; }
  .status-banner.info { background: rgba(56, 189, 248, 0.12); border: 1px solid rgba(56, 189, 248, 0.4); color: #bae6fd; }
  .tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 18px;
  }
  .tab {
    padding: 9px 14px;
    border-radius: 9px;
    background: var(--surface);
    border: 1px solid var(--border);
    color: var(--muted);
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  .tab.active {
    background: rgba(56, 189, 248, 0.16);
    border-color: var(--primary);
    color: var(--text);
  }
  .panel { display: none; }
  .panel.active { display: block; }
  .grid { display: grid; gap: 14px; }
  .grid-4 { grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
  .grid-2 { grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); }
  .kpi {
    background: #0f172a;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }
  .kpi .label { font-size: 12px; color: var(--muted); }
  .kpi .val { font-size: 26px; font-weight: 800; margin-top: 4px; }
  .kpi.red .val { color: #f87171; }
  .kpi.blue .val { color: #38bdf8; }
  .kpi.green .val { color: #4ade80; }
  .kpi.amber .val { color: #fbbf24; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; margin-top: 10px; }
  th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
  th { color: var(--muted); font-weight: 600; background: #142034; }
  code { font-family: ui-monospace, Consolas, monospace; font-size: 12px; color: #e2e8f0; }
  .pill {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
  }
  .pill.redtag { background: rgba(239, 68, 68, 0.2); color: #fca5a5; }
  .pill.seiton { background: rgba(56, 189, 248, 0.2); color: #7dd3fc; }
  .pill.safe { background: rgba(34, 197, 94, 0.2); color: #86efac; }
  .pill.excl { background: rgba(245, 158, 11, 0.2); color: #fcd34d; }
  .field { display: flex; flex-direction: column; gap: 5px; margin-bottom: 12px; }
  .field label { font-size: 12px; color: var(--muted); font-weight: 600; }
  .row-actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 10px; }
  .checkbox-row { display: flex; align-items: center; gap: 8px; font-size: 13px; margin: 6px 0; }
  .score-bar-wrap { background: #0b1220; border-radius: 999px; height: 10px; overflow: hidden; border: 1px solid var(--border); }
  .score-bar { height: 100%; background: linear-gradient(90deg, var(--primary), var(--green)); transition: width 0.3s ease; }
  .badge-list { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
  .badge-chip {
    background: rgba(168, 85, 247, 0.16);
    border: 1px solid rgba(168, 85, 247, 0.45);
    color: #e9d5ff;
    padding: 5px 11px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
  }
  .home-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; margin-top: 10px; }
  .home-box {
    background: #0f172a;
    border: 1px dashed #475569;
    border-radius: 10px;
    padding: 12px;
  }
  .home-box .folder { font-family: ui-monospace, Consolas, monospace; font-weight: 700; color: var(--primary); font-size: 13px; }
  .home-box .desc { font-size: 12px; color: var(--muted); margin-top: 4px; }
  .scroll-table { max-height: 420px; overflow: auto; border: 1px solid var(--border); border-radius: 8px; }
  .muted { color: var(--muted); font-size: 12.5px; }
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="brand-badge">5S + 6S</div>
    <div>
      <h1>5S Digital Folder Organizer</h1>
      <p>Sort &bull; Set in Order &bull; Shine &bull; Standardize &bull; Sustain &bull; Safety</p>
    </div>
  </div>
  <div class="safety-pill">&#128737; 6S Safety Active: OS &amp; Programs Protected &bull; Zero Permanent Deletion &bull; 1-Click Undo</div>
</header>

<main>
  <div class="card">
    <h2>Target Workspace Folder</h2>
    <div class="target-bar">
      <input id="targetPath" type="text" value="__INITIAL_TARGET__" placeholder="Paste a safe user folder path (e.g., C:\Users\You\Downloads or /Users/you/Work)">
      <button class="primary" onclick="verifySafety()">1. Verify 6S Safety</button>
      <button onclick="loadRulesUI()">Load Rules</button>
    </div>
    <div id="safetyBanner" class="status-banner"></div>
  </div>

  <div class="tabs">
    <div class="tab active" data-tab="rules" onclick="switchTab('rules')">0. Pre-Operation Rules</div>
    <div class="tab" data-tab="organize" onclick="switchTab('organize')">1 &amp; 2. Sort &amp; Set in Order</div>
    <div class="tab" data-tab="redtag" onclick="switchTab('redtag')">Red-Tag Holding Area</div>
    <div class="tab" data-tab="shine" onclick="switchTab('shine')">3. Shine Inspection</div>
    <div class="tab" data-tab="standardize" onclick="switchTab('standardize')">4. Standardize (SOP)</div>
    <div class="tab" data-tab="sustain" onclick="switchTab('sustain')">5. Sustain (Audit)</div>
    <div class="tab" data-tab="history" onclick="switchTab('history')">Rollback / Undo</div>
  </div>

  <!-- PANEL 0: PRE-OPERATION RULES -->
  <section id="panel-rules" class="panel active">
    <div class="card">
      <h2>Pre-Operation Exclusion &amp; Sort Rules</h2>
      <p class="muted">Configure what to exclude BEFORE running Sort or Set in Order. Hard 6S OS/program safety rules are always enforced automatically and cannot be disabled.</p>
      <div class="grid grid-2">
        <div>
          <h3>Exclusions (Never Touch These)</h3>
          <div class="field">
            <label>Excluded File Extensions (comma-separated, e.g. .lnk, .psd, .als)</label>
            <input id="exclExt" type="text" placeholder=".lnk, .url, .ini, .cfg">
          </div>
          <div class="field">
            <label>Excluded Subjects / Keywords (comma-separated, e.g. tax, passport, medical)</label>
            <input id="exclSubj" type="text" placeholder="tax, medical, client-secret">
          </div>
          <div class="field">
            <label>Excluded Folder Names (comma-separated, e.g. DoNotTouch, ActiveStudio)</label>
            <input id="exclFolders" type="text" placeholder="DoNotTouch, KeepAsIs">
          </div>
          <div class="field">
            <label>Excluded Glob Patterns (comma-separated, e.g. README*, LICENSE*)</label>
            <input id="exclGlobs" type="text" placeholder="README*, LICENSE*, 5S_SOP.md">
          </div>
        </div>
        <div>
          <h3>Sort (Red-Tag) &amp; Set in Order Thresholds</h3>
          <div class="field">
            <label>Red-Tag Stale Files Older Than (days)</label>
            <input id="staleDays" type="number" min="1" value="90">
          </div>
          <div class="field">
            <label>Red-Tag Review Deadline (days from tag date)</label>
            <input id="reviewDays" type="number" min="1" value="30">
          </div>
          <div class="field">
            <label>Active / Frequent Window for 01_Active_Frequent (days)</label>
            <input id="activeDays" type="number" min="0" value="14">
          </div>
          <div class="checkbox-row">
            <input id="rtDuplicates" type="checkbox" checked>
            <label for="rtDuplicates">Red-Tag exact SHA-256 duplicates (keep newest copy)</label>
          </div>
          <div class="checkbox-row">
            <input id="rtTemp" type="checkbox" checked>
            <label for="rtTemp">Red-Tag temp/backup clutter (*.tmp, *.bak, ~$*, Copy)</label>
          </div>
          <div class="checkbox-row">
            <input id="rtZip" type="checkbox">
            <label for="rtZip">Bundle Red-Tagged files into a verified Review ZIP archive by default</label>
          </div>
          <div class="checkbox-row">
            <input id="keepProjects" type="checkbox" checked>
            <label for="keepProjects">Keep cohesive project folders intact under 02_Projects/</label>
          </div>
        </div>
      </div>
      <div class="row-actions">
        <button class="primary" onclick="saveRulesUI()">Save Rules to _5S_System/5s-rules.json</button>
        <button onclick="loadRulesUI()">Reload Current Rules</button>
      </div>
      <div id="rulesBanner" class="status-banner"></div>
    </div>
  </section>

  <!-- PANEL 1 & 2: SORT & SET IN ORDER -->
  <section id="panel-organize" class="panel">
    <div class="card">
      <h2>Step 1 (Sort / Red-Tag) &amp; Step 2 (Set in Order)</h2>
      <div class="row-actions">
        <select id="planMode">
          <option value="full">Full 5S: Sort (Red-Tag) + Set in Order</option>
          <option value="sort">Step 1 Only: Sort (Archive to Red-Tag Review)</option>
          <option value="set-in-order">Step 2 Only: Set in Order (Visual Homes)</option>
        </select>
        <button class="primary" onclick="runPlan()">Preview Dry-Run Plan</button>
        <label class="checkbox-row" style="margin:0;">
          <input id="applyArchiveZip" type="checkbox"> Pack Red-Tag items into Review ZIP
        </label>
        <button id="applyBtn" class="success" onclick="applyCurrentPlan()" disabled>Apply Planned Moves</button>
      </div>
      <div id="planBanner" class="status-banner"></div>

      <div id="planKpis" class="grid grid-4" style="margin-top:14px; display:none;">
        <div class="kpi red"><div class="label">Sort &rarr; Red-Tag Review</div><div id="kpiRedTag" class="val">0</div></div>
        <div class="kpi blue"><div class="label">Set in Order Moves</div><div id="kpiSio" class="val">0</div></div>
        <div class="kpi green"><div class="label">6S Protected (Untouched)</div><div id="kpiProt" class="val">0</div></div>
        <div class="kpi amber"><div class="label">Pre-Op Excluded</div><div id="kpiExcl" class="val">0</div></div>
      </div>

      <div id="planTableWrap" style="display:none; margin-top:14px;">
        <h3>Planned Operations (Dry-Run Preview)</h3>
        <div class="scroll-table">
          <table>
            <thead>
              <tr><th>Phase</th><th>Source</th><th>Destination</th><th>Reason</th><th>Size</th></tr>
            </thead>
            <tbody id="planTableBody"></tbody>
          </table>
        </div>
        <h3>Protected (6S Safety) &amp; User-Excluded Items (Untouched)</h3>
        <div class="scroll-table" style="max-height:220px;">
          <table>
            <thead>
              <tr><th>Status</th><th>Path</th><th>Reason</th></tr>
            </thead>
            <tbody id="skippedTableBody"></tbody>
          </table>
        </div>
      </div>
    </div>
  </section>

  <!-- PANEL RED TAG -->
  <section id="panel-redtag" class="panel">
    <div class="card">
      <h2>Red-Tag Holding Area (_5S_RedTag_Review)</h2>
      <p class="muted">Questionable, stale, duplicate, or temp files sit safely here until you review them. Restore any item with one click.</p>
      <div class="row-actions">
        <button class="primary" onclick="loadRedTag()">Refresh Red-Tag Board</button>
      </div>
      <div id="redTagBanner" class="status-banner"></div>
      <div class="scroll-table" style="margin-top:12px;">
        <table>
          <thead>
            <tr><th>ID</th><th>Status</th><th>Original Path</th><th>Reason</th><th>Tagged</th><th>Review By</th><th>Action</th></tr>
          </thead>
          <tbody id="redTagBody">
            <tr><td colspan="7" class="muted">Click "Refresh Red-Tag Board" to inspect holding area.</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- PANEL 3: SHINE -->
  <section id="panel-shine" class="panel">
    <div class="card">
      <h2>Step 3: Shine (Seiso — Cleanliness &amp; Health Inspection)</h2>
      <p class="muted">Non-destructive inspection exposing exact duplicates, temp clutter, zero-byte files, empty folders, naming issues, long paths, and storage hotspots.</p>
      <div class="row-actions">
        <button class="primary" onclick="runShineUI()">Run Shine Inspection</button>
      </div>
      <div id="shineBanner" class="status-banner"></div>
      <div id="shineContent" style="margin-top:14px;"></div>
    </div>
  </section>

  <!-- PANEL 4: STANDARDIZE -->
  <section id="panel-standardize" class="panel">
    <div class="card">
      <h2>Step 4: Standardize (Seiketsu — Visual Map &amp; Written SOP)</h2>
      <p class="muted">Generates <code>_5S_System/5S_SOP.md</code> with your folder map, exclusion rules, naming convention, and Daily/Weekly/Monthly checklists.</p>
      <div class="row-actions">
        <button class="primary" onclick="runStandardizeUI()">Generate 5S_SOP.md &amp; Checklists</button>
      </div>
      <div id="stdBanner" class="status-banner"></div>
      <h3>Visual 5S Outlined Homes</h3>
      <div class="home-grid">
        <div class="home-box"><div class="folder">00_Inbox_ToSort/</div><div class="desc">Temporary landing zone for unsorted incoming files.</div></div>
        <div class="home-box"><div class="folder">01_Active_Frequent/</div><div class="desc">Recently used items kept closest to the user.</div></div>
        <div class="home-box"><div class="folder">02_Projects/</div><div class="desc">Cohesive project folders kept intact (items used together stay together).</div></div>
        <div class="home-box"><div class="folder">03_Documents/</div><div class="desc">Finance, Legal, Notes, Reports, Spreadsheets, Presentations.</div></div>
        <div class="home-box"><div class="folder">04_Media/</div><div class="desc">Images, Audio, Video, and Design files.</div></div>
        <div class="home-box"><div class="folder">05_Data_and_Code/</div><div class="desc">Datasets, JSON/CSV, and standalone scripts.</div></div>
        <div class="home-box"><div class="folder">06_Reference/</div><div class="desc">Manuals, Ebooks, and Reference Archives.</div></div>
        <div class="home-box"><div class="folder">99_Archive/</div><div class="desc">Completed long-term storage by year.</div></div>
        <div class="home-box" style="border-color:#ef4444;"><div class="folder" style="color:#fca5a5;">_5S_RedTag_Review/</div><div class="desc">Safe holding area &amp; RED_TAG_LOG.md for review before disposal.</div></div>
        <div class="home-box" style="border-color:#22c55e;"><div class="folder" style="color:#86efac;">_5S_System/</div><div class="desc">5S_SOP.md, 5s-rules.json, Audit History, and Rollback Logs.</div></div>
      </div>
    </div>
  </section>

  <!-- PANEL 5: SUSTAIN -->
  <section id="panel-sustain" class="panel">
    <div class="card">
      <h2>Step 5: Sustain (Shitsuke — 5S Audit Score &amp; Habits)</h2>
      <p class="muted">Scores your workspace across all 5 pillars (0&ndash;100), tracks your audit streak, awards milestone badges, and gives concrete next actions.</p>
      <div class="row-actions">
        <button class="primary" onclick="runAuditUI()">Run 5S Sustain Audit</button>
      </div>
      <div id="auditBanner" class="status-banner"></div>
      <div id="auditContent" style="margin-top:14px;"></div>
    </div>
  </section>

  <!-- PANEL HISTORY / UNDO -->
  <section id="panel-history" class="panel">
    <div class="card">
      <h2>Transaction Journal &amp; 1-Click Undo</h2>
      <p class="muted">Every applied 5S operation is journaled so you can reverse it safely at any time.</p>
      <div class="row-actions">
        <button class="primary" onclick="loadHistory()">Refresh History</button>
        <button class="warn" onclick="undoTx()">Undo Latest Transaction</button>
      </div>
      <div id="historyBanner" class="status-banner"></div>
      <div class="scroll-table" style="margin-top:12px;">
        <table>
          <thead>
            <tr><th>Transaction ID</th><th>Applied At</th><th>Mode</th><th>Moves</th><th>Status</th><th>Action</th></tr>
          </thead>
          <tbody id="historyBody">
            <tr><td colspan="6" class="muted">Click "Refresh History" to view transactions.</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</main>

<script>
const API_TOKEN = "__API_TOKEN__";
let currentPlan = null;
let loadedRules = null;

function esc(str) {
  return String(str ?? "").replace(/[&<>"']/g, s => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[s]));
}

function fmtBytes(b) {
  b = Number(b || 0);
  const u = ["B","KB","MB","GB","TB"];
  let i = 0;
  while (b >= 1024 && i < u.length - 1) { b /= 1024; i++; }
  return i === 0 ? `${b} B` : `${b.toFixed(1)} ${u[i]}`;
}

function getTarget() {
  return document.getElementById("targetPath").value.trim();
}

function showBanner(id, kind, msg) {
  const el = document.getElementById(id);
  el.className = `status-banner show ${kind}`;
  el.textContent = msg;
}

function switchTab(name) {
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === name));
  document.querySelectorAll(".panel").forEach(p => p.classList.toggle("active", p.id === `panel-${name}`));
  if (name === "redtag" && getTarget()) loadRedTag();
  if (name === "history" && getTarget()) loadHistory();
}

async function api(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-5S-Token": API_TOKEN },
    body: JSON.stringify(body || {})
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

async function verifySafety() {
  const target = getTarget();
  if (!target) return showBanner("safetyBanner", "err", "Enter a target directory path first.");
  try {
    const res = await api("/api/safety-check", { target });
    if (res.safe) {
      showBanner("safetyBanner", "ok", `SAFE: ${res.reason}`);
      loadRulesUI();
    } else {
      showBanner("safetyBanner", "err", res.reason);
    }
  } catch (e) {
    showBanner("safetyBanner", "err", e.message);
  }
}

async function loadRulesUI() {
  const target = getTarget();
  if (!target) return;
  try {
    const res = await api("/api/rules/load", { target });
    loadedRules = res.rules;
    const ex = loadedRules.exclusions || {};
    const rt = loadedRules.sort_red_tag || {};
    const sio = loadedRules.set_in_order || {};
    const saf = loadedRules.safety || {};
    document.getElementById("exclExt").value = (ex.extensions || []).join(", ");
    document.getElementById("exclSubj").value = (ex.subjects || []).join(", ");
    document.getElementById("exclFolders").value = (ex.folders || []).join(", ");
    document.getElementById("exclGlobs").value = (ex.glob_patterns || []).join(", ");
    document.getElementById("staleDays").value = rt.stale_days ?? 90;
    document.getElementById("reviewDays").value = rt.review_deadline_days ?? 30;
    document.getElementById("activeDays").value = sio.active_frequent_days ?? 14;
    document.getElementById("rtDuplicates").checked = !!rt.red_tag_duplicates;
    document.getElementById("rtTemp").checked = !!rt.red_tag_temp_artifacts;
    document.getElementById("rtZip").checked = !!rt.archive_to_zip;
    document.getElementById("applyArchiveZip").checked = !!rt.archive_to_zip;
    document.getElementById("keepProjects").checked = !!saf.keep_project_folders_intact;
    showBanner("rulesBanner", "info", `Loaded rules (${res.exists ? "from _5S_System/5s-rules.json" : "default 5S template"}).`);
  } catch (e) {
    showBanner("rulesBanner", "err", e.message);
  }
}

function splitCsv(val) {
  return val.split(",").map(s => s.trim()).filter(Boolean);
}

async function saveRulesUI() {
  const target = getTarget();
  if (!target) return showBanner("rulesBanner", "err", "Enter a target directory first.");
  const rules = loadedRules ? JSON.parse(JSON.stringify(loadedRules)) : {};
  rules.exclusions = Object.assign(rules.exclusions || {}, {
    extensions: splitCsv(document.getElementById("exclExt").value),
    subjects: splitCsv(document.getElementById("exclSubj").value),
    folders: splitCsv(document.getElementById("exclFolders").value),
    glob_patterns: splitCsv(document.getElementById("exclGlobs").value),
  });
  rules.sort_red_tag = Object.assign(rules.sort_red_tag || {}, {
    stale_days: Number(document.getElementById("staleDays").value || 90),
    review_deadline_days: Number(document.getElementById("reviewDays").value || 30),
    red_tag_duplicates: document.getElementById("rtDuplicates").checked,
    red_tag_temp_artifacts: document.getElementById("rtTemp").checked,
    archive_to_zip: document.getElementById("rtZip").checked,
  });
  rules.set_in_order = Object.assign(rules.set_in_order || {}, {
    active_frequent_days: Number(document.getElementById("activeDays").value || 14),
  });
  rules.safety = Object.assign(rules.safety || {}, {
    keep_project_folders_intact: document.getElementById("keepProjects").checked,
  });
  try {
    const res = await api("/api/rules/save", { target, rules });
    loadedRules = rules;
    document.getElementById("applyArchiveZip").checked = !!rules.sort_red_tag.archive_to_zip;
    showBanner("rulesBanner", "ok", `Saved pre-operation rules to ${res.rules_path}`);
  } catch (e) {
    showBanner("rulesBanner", "err", e.message);
  }
}

async function runPlan() {
  const target = getTarget();
  if (!target) return showBanner("planBanner", "err", "Enter a target directory first.");
  const mode = document.getElementById("planMode").value;
  try {
    const plan = await api("/api/plan", { target, mode });
    currentPlan = plan;
    const s = plan.summary;
    document.getElementById("planKpis").style.display = "grid";
    document.getElementById("planTableWrap").style.display = "block";
    document.getElementById("kpiRedTag").textContent = s.sort_red_tag_count;
    document.getElementById("kpiSio").textContent = s.set_in_order_count;
    document.getElementById("kpiProt").textContent = s.protected_count;
    document.getElementById("kpiExcl").textContent = s.excluded_count;
    document.getElementById("applyBtn").disabled = (s.total_actions === 0);

    const tbody = document.getElementById("planTableBody");
    if (plan.actions.length === 0) {
      tbody.innerHTML = '<tr><td colspan="5" class="muted">Workspace is already organized — 0 moves needed.</td></tr>';
    } else {
      tbody.innerHTML = plan.actions.map(a => `
        <tr>
          <td><span class="pill ${a.phase === 'sort_red_tag' ? 'redtag' : 'seiton'}">${a.phase === 'sort_red_tag' ? 'SORT / RED-TAG' : 'SET IN ORDER'}</span></td>
          <td><code>${esc(a.source)}</code></td>
          <td><code>${esc(a.destination)}</code></td>
          <td>${esc(a.reason)}</td>
          <td>${a.type === 'dir' ? 'Folder' : fmtBytes(a.size_bytes)}</td>
        </tr>`).join("");
    }

    const skipBody = document.getElementById("skippedTableBody");
    const skippedRows = [
      ...plan.protected_items.map(i => ({ kind: 'safe', label: '6S PROTECTED', path: i.path, reason: i.reason })),
      ...plan.excluded_items.map(i => ({ kind: 'excl', label: 'EXCLUDED RULE', path: i.path, reason: i.reason })),
    ];
    skipBody.innerHTML = skippedRows.length
      ? skippedRows.map(r => `<tr><td><span class="pill ${r.kind}">${r.label}</span></td><td><code>${esc(r.path)}</code></td><td>${esc(r.reason)}</td></tr>`).join("")
      : '<tr><td colspan="3" class="muted">None.</td></tr>';

    showBanner("planBanner", "info", `Dry-run complete (${s.total_actions} planned actions; 0 files modified yet). Review and click "Apply Planned Moves".`);
  } catch (e) {
    showBanner("planBanner", "err", e.message);
  }
}

async function applyCurrentPlan() {
  if (!currentPlan) return;
  const target = getTarget();
  const archiveZip = document.getElementById("applyArchiveZip").checked;
  try {
    const res = await api("/api/apply", { target, plan: currentPlan, archive_redtag_zip: archiveZip });
    document.getElementById("applyBtn").disabled = true;
    const zipMsg = res.zip_archive ? ` | Review ZIP: ${res.zip_archive}` : "";
    showBanner("planBanner", "ok", `Applied ${res.applied_count} move(s) (Transaction ${res.tx_id}${zipMsg}). You can revert anytime in Rollback / Undo.`);
    currentPlan = null;
  } catch (e) {
    showBanner("planBanner", "err", e.message);
  }
}

async function loadRedTag() {
  const target = getTarget();
  if (!target) return;
  try {
    const res = await api("/api/redtag/list", { target });
    const body = document.getElementById("redTagBody");
    const active = res.items.filter(i => i.status !== "restored");
    if (!active.length) {
      body.innerHTML = '<tr><td colspan="7" class="muted">No active Red-Tag items. Holding area is clean!</td></tr>';
    } else {
      body.innerHTML = active.map(i => `
        <tr>
          <td><code>${esc(i.id)}</code></td>
          <td><span class="pill redtag">${esc(i.status)}${i.overdue ? ' (OVERDUE)' : ''}</span></td>
          <td><code>${esc(i.original_path)}</code></td>
          <td>${esc(i.reason)}</td>
          <td>${esc(i.tagged_date)}</td>
          <td>${esc(i.review_deadline)}</td>
          <td><button onclick="restoreRT('${esc(i.id)}')">Restore</button></td>
        </tr>`).join("");
    }
    showBanner("redTagBanner", "info", `Pending: ${res.pending_review} | Zipped: ${res.archived_zip} | Overdue: ${res.overdue} | Restored: ${res.restored}`);
  } catch (e) {
    showBanner("redTagBanner", "err", e.message);
  }
}

async function restoreRT(id) {
  const target = getTarget();
  try {
    const res = await api("/api/redtag/restore", { target, id });
    showBanner("redTagBanner", "ok", `Restored item ${id} to ${res.restored_to}`);
    loadRedTag();
  } catch (e) {
    showBanner("redTagBanner", "err", e.message);
  }
}

async function runShineUI() {
  const target = getTarget();
  if (!target) return showBanner("shineBanner", "err", "Enter a target directory first.");
  try {
    const rep = await api("/api/shine", { target });
    const m = rep.metrics;
    const f = rep.findings;
    showBanner("shineBanner", "ok", `Shine inspection complete (${m.total_files} files, ${m.total_size_human}). Saved _5S_System/SHINE_REPORT.md.`);
    document.getElementById("shineContent").innerHTML = `
      <div class="grid grid-4">
        <div class="kpi blue"><div class="label">Files Scanned</div><div class="val">${m.total_files}</div></div>
        <div class="kpi red"><div class="label">Duplicate Groups</div><div class="val">${m.duplicate_group_count}</div></div>
        <div class="kpi amber"><div class="label">Loose Root / Inbox</div><div class="val">${m.loose_root_count} / ${m.inbox_backlog_count}</div></div>
        <div class="kpi green"><div class="label">Empty Dirs / Naming</div><div class="val">${m.empty_dir_count} / ${m.naming_issue_count}</div></div>
      </div>
      <h3>Top Largest Files</h3>
      <table><thead><tr><th>Path</th><th>Size</th></tr></thead><tbody>
        ${f.top_largest_files.length ? f.top_largest_files.map(x => `<tr><td><code>${esc(x.path)}</code></td><td>${esc(x.size_human)}</td></tr>`).join("") : '<tr><td colspan="2" class="muted">No files found.</td></tr>'}
      </tbody></table>
      <h3>Exact Duplicate Groups (Reclaimable: ${esc(m.duplicate_wasted_human)})</h3>
      <table><thead><tr><th>Hash</th><th>Size</th><th>Files</th></tr></thead><tbody>
        ${f.duplicate_groups.length ? f.duplicate_groups.map(g => `<tr><td><code>${esc(g.sha256_short)}</code></td><td>${esc(g.size_human)}</td><td>${g.files.map(x => `<code>${esc(x)}</code>`).join("<br>")}</td></tr>`).join("") : '<tr><td colspan="3" class="muted">No exact duplicates found.</td></tr>'}
      </tbody></table>
    `;
  } catch (e) {
    showBanner("shineBanner", "err", e.message);
  }
}

async function runStandardizeUI() {
  const target = getTarget();
  if (!target) return showBanner("stdBanner", "err", "Enter a target directory first.");
  try {
    const res = await api("/api/standardize", { target });
    showBanner("stdBanner", "ok", `Generated SOP: ${res.sop_path} and synced ${res.rules_path}`);
  } catch (e) {
    showBanner("stdBanner", "err", e.message);
  }
}

async function runAuditUI() {
  const target = getTarget();
  if (!target) return showBanner("auditBanner", "err", "Enter a target directory first.");
  try {
    const res = await api("/api/audit", { target });
    const a = res.latest;
    const p = a.pillars;
    showBanner("auditBanner", "ok", `5S Audit recorded! Score: ${a.total_score}/100 — ${a.grade} (Streak: ${a.streak})`);
    const pillarRows = [
      ["1. Sort (Seiri)", p.sort],
      ["2. Set in Order (Seiton)", p.set_in_order],
      ["3. Shine (Seiso)", p.shine],
      ["4. Standardize (Seiketsu)", p.standardize],
      ["5. Sustain (Shitsuke)", p.sustain],
    ];
    document.getElementById("auditContent").innerHTML = `
      <div class="grid grid-4">
        <div class="kpi green"><div class="label">Total 5S Score</div><div class="val">${a.total_score} / 100</div></div>
        <div class="kpi blue"><div class="label">Grade</div><div class="val" style="font-size:18px;padding-top:6px;">${esc(a.grade)}</div></div>
        <div class="kpi amber"><div class="label">Sustain Streak</div><div class="val">${a.streak}</div></div>
        <div class="kpi"><div class="label">Audits Logged</div><div class="val">${res.history_count}</div></div>
      </div>
      <div class="badge-list">${a.badges.map(b => `<span class="badge-chip">&#9733; ${esc(b)}</span>`).join("")}</div>
      <h3>Pillar Breakdown (20 pts each)</h3>
      <div class="grid" style="gap:10px;">
        ${pillarRows.map(([lbl, sc]) => `
          <div>
            <div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:4px;"><span>${lbl}</span><strong>${sc} / 20</strong></div>
            <div class="score-bar-wrap"><div class="score-bar" style="width:${(sc/20)*100}%;"></div></div>
          </div>`).join("")}
      </div>
      <h3>Actionable Next Steps</h3>
      <ul>${a.recommendations.map(r => `<li>${esc(r)}</li>`).join("")}</ul>
    `;
  } catch (e) {
    showBanner("auditBanner", "err", e.message);
  }
}

async function loadHistory() {
  const target = getTarget();
  if (!target) return;
  try {
    const res = await api("/api/history", { target });
    const body = document.getElementById("historyBody");
    if (!res.transactions.length) {
      body.innerHTML = '<tr><td colspan="6" class="muted">No transactions applied yet.</td></tr>';
      return;
    }
    body.innerHTML = res.transactions.map(t => `
      <tr>
        <td><code>${esc(t.tx_id)}</code></td>
        <td>${esc(t.applied_at)}</td>
        <td>${esc(t.mode)}</td>
        <td>${t.move_count}</td>
        <td><span class="pill ${t.status === 'applied' ? 'safe' : 'excl'}">${esc(t.status)}</span></td>
        <td>${t.status === 'applied' ? `<button class="warn" onclick="undoTx('${esc(t.tx_id)}')">Undo</button>` : '—'}</td>
      </tr>`).join("");
  } catch (e) {
    showBanner("historyBanner", "err", e.message);
  }
}

async function undoTx(txId) {
  const target = getTarget();
  if (!target) return;
  try {
    const res = await api("/api/undo", { target, tx_id: txId || null });
    showBanner("historyBanner", "ok", `Reverted ${res.tx_id}: restored ${res.restored_count} item(s).`);
    loadHistory();
  } catch (e) {
    showBanner("historyBanner", "err", e.message);
  }
}

if (getTarget()) { verifySafety(); }
</script>
</body>
</html>
"""


def create_handler(api_token: str, initial_target: str):
    rendered_html = (
        HTML_TEMPLATE
        .replace("__API_TOKEN__", api_token)
        .replace("__INITIAL_TARGET__", html.escape(initial_target, quote=True))
        .encode("utf-8")
    )

    class FiveSHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep terminal clean unless debugging
            pass

        def _send_json(self, payload: Dict[str, Any], status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(rendered_html)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(rendered_html)
                return
            if self.path == "/api/health":
                self._send_json({"ok": True, "policy": summarize_safety_policy()})
                return
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            if self.headers.get("X-5S-Token") != api_token:
                self._send_json({"error": "Invalid session token"}, status=HTTPStatus.FORBIDDEN)
                return

            length = int(self.headers.get("Content-Length", "0") or 0)
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
            except (OSError, json.JSONDecodeError) as exc:
                self._send_json({"error": f"Invalid JSON payload: {exc}"}, status=HTTPStatus.BAD_REQUEST)
                return

            try:
                target_str = str(body.get("target", "")).strip()
                target = Path(target_str).expanduser().resolve(strict=False) if target_str else Path("")

                if self.path == "/api/safety-check":
                    ok, reason = check_target_directory_safety(target)
                    self._send_json({"safe": ok, "reason": reason, "target": str(target)})
                    return

                if self.path == "/api/rules/load":
                    ok, reason = check_target_directory_safety(target)
                    if not ok:
                        raise PermissionError(reason)
                    from rules import get_rules_path
                    exists = get_rules_path(target).exists()
                    self._send_json({"exists": exists, "rules": load_rules(target)})
                    return

                if self.path == "/api/rules/save":
                    ok, reason = check_target_directory_safety(target)
                    if not ok:
                        raise PermissionError(reason)
                    saved = save_rules(target, body.get("rules", {}))
                    self._send_json({"ok": True, "rules_path": str(saved)})
                    return

                if self.path == "/api/plan":
                    mode = str(body.get("mode", "full"))
                    self._send_json(plan_organization(target, mode=mode))
                    return

                if self.path == "/api/apply":
                    plan = body.get("plan")
                    if not isinstance(plan, dict):
                        raise ValueError("Missing plan object.")
                    arch_zip = body.get("archive_redtag_zip")
                    self._send_json(apply_plan(target, plan, archive_redtag_zip=arch_zip))
                    return

                if self.path == "/api/redtag/list":
                    self._send_json(list_red_tag_items(target))
                    return

                if self.path == "/api/redtag/restore":
                    res = restore_red_tag_item(target, str(body.get("id", "")))
                    if not res.get("ok"):
                        self._send_json(res, status=HTTPStatus.BAD_REQUEST)
                        return
                    self._send_json(res)
                    return

                if self.path == "/api/shine":
                    self._send_json(run_shine(target))
                    return

                if self.path == "/api/standardize":
                    self._send_json(run_standardize(target))
                    return

                if self.path == "/api/audit":
                    self._send_json(run_sustain_audit(target))
                    return

                if self.path == "/api/history":
                    self._send_json({"transactions": list_transactions(target)})
                    return

                if self.path == "/api/undo":
                    res = undo_transaction(target, tx_id=body.get("tx_id"))
                    if not res.get("ok"):
                        self._send_json(res, status=HTTPStatus.BAD_REQUEST)
                        return
                    self._send_json(res)
                    return

                self._send_json({"error": f"Unknown endpoint: {self.path}"}, status=HTTPStatus.NOT_FOUND)
            except PermissionError as exc:
                self._send_json({"error": str(exc), "blocked_by_6s_safety": True}, status=HTTPStatus.FORBIDDEN)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)

    return FiveSHandler


def run_server(port: int = 8765, initial_target: Optional[str] = None, open_browser: bool = True) -> None:
    token = secrets.token_urlsafe(24)
    handler = create_handler(token, initial_target or "")
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"5S (+6S Safety) Visual Dashboard running at {url}")
    print("Press Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down 5S Visual Dashboard...")
    finally:
        server.server_close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch the local 5S Visual Web Dashboard")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--target", default="")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    run_server(port=args.port, initial_target=args.target, open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
