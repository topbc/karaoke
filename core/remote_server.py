"""Built-in lightweight LAN Mobile Remote server (no Flask required)."""

from __future__ import annotations

import hmac
import json
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlparse

from core.queue_manager import QueueManager
from core.youtube_engine import YouTubeEngine, is_youtube_url

MAX_BODY_BYTES = 64 * 1024


def get_lan_ip() -> str:
    """Detect the primary LAN IPv4 address of this Windows machine."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.5)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    try:
        hostname = socket.gethostname()
        ip = socket.gethostbyname(hostname)
        if ip:
            return ip
    except Exception:
        pass
    return "127.0.0.1"


MOBILE_HTML = r"""<!DOCTYPE html>
<html lang="th">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>TOP.SARAWUT Karaoke</title>
<style>
  :root {
    --bg: #070913;
    --panel: #0f1426;
    --card: #151c36;
    --input: #0b1020;
    --border: #243059;
    --cyan: #00e5ff;
    --pink: #ff2e93;
    --purple: #a855f7;
    --green: #10b981;
    --danger: #ef4444;
    --text: #f1f5f9;
    --muted: #94a3b8;
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  body {
    margin: 0;
    padding: 0 0 24px;
    background: var(--bg);
    color: var(--text);
    font-family: "Leelawadee UI", "Segoe UI", Tahoma, sans-serif;
  }
  header {
    position: sticky;
    top: 0;
    z-index: 20;
    background: rgba(15, 20, 38, 0.96);
    border-bottom: 1px solid var(--border);
    padding: 12px 14px 10px;
    backdrop-filter: blur(8px);
  }
  .brand {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
  }
  .brand h1 {
    margin: 0;
    font-size: 18px;
    color: var(--cyan);
    letter-spacing: 0.3px;
  }
  .badge {
    font-size: 11px;
    font-weight: 700;
    padding: 3px 9px;
    border-radius: 999px;
    background: var(--card);
    color: var(--green);
    border: 1px solid var(--border);
  }
  .now-box {
    background: #1a1233;
    border: 1px solid var(--pink);
    border-radius: 10px;
    padding: 8px 10px;
    margin-bottom: 8px;
  }
  .now-title {
    font-size: 13px;
    font-weight: 700;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .now-sub {
    font-size: 11px;
    color: var(--cyan);
    margin-top: 2px;
  }
  .ctrl-row {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 6px;
    margin-bottom: 8px;
  }
  .ctrl-btn {
    border: 1px solid var(--border);
    background: var(--card);
    color: var(--text);
    border-radius: 8px;
    padding: 8px 4px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
  }
  .ctrl-btn.play { background: var(--pink); border-color: var(--pink); }
  .ctrl-btn.next { background: var(--purple); border-color: var(--purple); }
  .vol-row {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: var(--muted);
  }
  .vol-row input[type=range] {
    flex: 1;
    accent-color: var(--cyan);
  }
  .key-row {
    display: grid;
    grid-template-columns: 1fr 1fr auto;
    gap: 6px;
    margin-top: 8px;
  }
  .vocal-btn {
    border: 1px solid var(--border);
    background: var(--card);
    color: var(--text);
    border-radius: 8px;
    padding: 0 9px;
    font-size: 11px;
    font-weight: 700;
    cursor: pointer;
    white-space: nowrap;
  }
  .vocal-btn.on {
    background: var(--pink);
    border-color: var(--pink);
    color: #fff;
  }
  .key-pill {
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 3px 4px;
  }
  .key-btn {
    width: 28px;
    height: 26px;
    border: none;
    border-radius: 6px;
    background: transparent;
    color: var(--cyan);
    font-size: 16px;
    font-weight: 700;
    cursor: pointer;
  }
  .key-btn.plus { color: var(--pink); }
  .key-val {
    flex: 1;
    border: none;
    background: transparent;
    color: var(--text);
    font-size: 11px;
    font-weight: 700;
    text-align: center;
    cursor: pointer;
    padding: 2px 0;
  }
  .tabs {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    padding: 10px 14px 4px;
  }
  .tab-btn {
    border: 1px solid var(--border);
    background: var(--panel);
    color: var(--text);
    border-radius: 10px;
    padding: 10px;
    font-size: 14px;
    font-weight: 700;
    cursor: pointer;
  }
  .tab-btn.active-search {
    background: var(--cyan);
    color: var(--bg);
    border-color: var(--cyan);
  }
  .tab-btn.active-queue {
    background: var(--pink);
    color: #fff;
    border-color: var(--pink);
  }
  .wrap { padding: 8px 14px; }
  .input-box {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 10px;
    margin-bottom: 10px;
  }
  .label {
    font-size: 12px;
    color: var(--pink);
    font-weight: 700;
    margin-bottom: 4px;
    display: block;
  }
  input[type=text] {
    width: 100%;
    padding: 10px 12px;
    border-radius: 9px;
    border: 1px solid var(--border);
    background: var(--input);
    color: var(--text);
    font-size: 15px;
    outline: none;
  }
  input[type=text]:focus { border-color: var(--cyan); }
  .search-bar {
    display: flex;
    gap: 8px;
    margin-top: 8px;
  }
  .search-btn {
    background: var(--cyan);
    color: var(--bg);
    border: none;
    border-radius: 9px;
    padding: 0 16px;
    font-size: 14px;
    font-weight: 700;
    cursor: pointer;
    white-space: nowrap;
  }
  .chk-row {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-top: 8px;
    font-size: 13px;
    color: var(--text);
  }
  .chk-row input { width: 18px; height: 18px; accent-color: var(--pink); }
  .mode-row {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 5px;
    margin-top: 8px;
  }
  .mode-btn {
    border: 1px solid var(--border);
    background: var(--card);
    color: var(--text);
    border-radius: 8px;
    padding: 7px 2px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    text-align: center;
  }
  .mode-btn.active {
    background: var(--pink);
    border-color: var(--pink);
    color: #fff;
  }
  .sec-hdr {
    background: var(--input);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 7px 11px;
    margin: 12px 0 7px;
    font-size: 12px;
    font-weight: 700;
  }
  .sec-hdr.artist { color: var(--cyan); }
  .sec-hdr.related { color: #f59e0b; }
  .chips {
    display: flex;
    gap: 6px;
    overflow-x: auto;
    padding-bottom: 6px;
    margin-bottom: 6px;
  }
  .chip {
    background: var(--card);
    border: 1px solid var(--border);
    color: var(--cyan);
    border-radius: 999px;
    padding: 5px 11px;
    font-size: 12px;
    white-space: nowrap;
    cursor: pointer;
  }
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 11px;
    padding: 9px;
    margin-bottom: 9px;
    display: flex;
    gap: 10px;
    align-items: flex-start;
  }
  .thumb {
    width: 96px;
    height: 54px;
    border-radius: 7px;
    object-fit: cover;
    background: #0b0f1f;
    flex-shrink: 0;
  }
  .meta { flex: 1; min-width: 0; }
  .title {
    font-size: 13px;
    font-weight: 700;
    line-height: 1.3;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .sub {
    font-size: 11px;
    color: var(--muted);
    margin-top: 3px;
  }
  .actions {
    display: flex;
    gap: 6px;
    margin-top: 8px;
    flex-wrap: wrap;
  }
  .btn {
    border: none;
    border-radius: 7px;
    padding: 6px 11px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-add { background: var(--cyan); color: var(--bg); }
  .btn-next { background: var(--purple); color: #fff; }
  .btn-play { background: var(--pink); color: #fff; }
  .q-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 11px;
    padding: 10px;
    margin-bottom: 8px;
  }
  .q-card.first { border-color: var(--cyan); }
  .q-top { display: flex; align-items: center; gap: 8px; }
  .q-num {
    background: var(--input);
    color: var(--cyan);
    font-size: 12px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 6px;
  }
  .q-card.first .q-num { background: var(--pink); color: #fff; }
  .q-bottom {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: 8px;
    gap: 6px;
  }
  .q-btns { display: flex; gap: 6px; }
  .q-btn {
    min-width: 36px;
    height: 32px;
    border-radius: 7px;
    border: 1px solid var(--cyan);
    background: #23315c;
    color: var(--cyan);
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
  }
  .q-btn:disabled { opacity: 0.35; border-color: var(--border); color: var(--muted); }
  .q-btn.play { background: var(--pink); border-color: var(--pink); color: #fff; }
  .q-btn.del { background: #331626; border-color: var(--danger); color: #ff6b6b; }
  .empty { text-align: center; color: var(--muted); padding: 28px 10px; font-size: 13px; }
  .hidden { display: none !important; }
  #toast {
    position: fixed;
    bottom: 18px;
    left: 50%;
    transform: translateX(-50%);
    background: rgba(0, 229, 255, 0.95);
    color: #070913;
    font-weight: 700;
    font-size: 13px;
    padding: 9px 18px;
    border-radius: 999px;
    z-index: 50;
    display: none;
    box-shadow: 0 4px 18px rgba(0,0,0,0.45);
    max-width: 92vw;
    text-align: center;
  }
  #toast.warn {
    background: rgba(245, 158, 11, 0.96);
    color: #070913;
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>🎤 TOP.SARAWUT Karaoke</h1>
    <span class="badge" id="statusBadge">READY</span>
  </div>
  <div class="now-box">
    <div class="now-title" id="nowTitle">ยังไม่มีเพลงกำลังเล่น</div>
    <div class="now-sub" id="nowSinger">เลือกเพลงจากแท็บค้นหา</div>
  </div>
  <div class="ctrl-row">
    <button class="ctrl-btn play" onclick="sendCtrl('toggle_pause')" id="playBtn">▶ เล่น/พัก</button>
    <button class="ctrl-btn" onclick="sendCtrl('replay')">↺ ร้องซ้ำ</button>
    <button class="ctrl-btn next" onclick="sendCtrl('next')">⏭ ถัดไป</button>
    <button class="ctrl-btn" onclick="sendCtrl('stop')">■ หยุด</button>
  </div>
  <div class="vol-row">
    <button class="ctrl-btn" style="padding:4px 10px" onclick="sendCtrl('mute')" id="muteBtn">🔊</button>
    <input type="range" min="0" max="100" value="80" id="volSlider" oninput="onVolInput(this.value)">
    <span id="volVal">80%</span>
  </div>
  <div class="key-row" id="keyRow">
    <div class="key-pill">
      <button class="key-btn" onclick="stepTranspose(-1)">−</button>
      <button class="key-val" id="transposeVal" onclick="setTranspose(0)">Transpose 0</button>
      <button class="key-btn plus" onclick="stepTranspose(1)">+</button>
    </div>
    <div class="key-pill">
      <button class="key-btn" onclick="stepPitch(-0.1)">−</button>
      <button class="key-val" id="pitchVal" onclick="setPitchFine(0)">Pitch 0.0</button>
      <button class="key-btn plus" onclick="stepPitch(0.1)">+</button>
    </div>
    <button class="vocal-btn" id="vocalBtn" onclick="toggleVocalCut()">ตัดเสียง</button>
  </div>
</header>

<div class="tabs">
  <button class="tab-btn active-search" id="tabSearch" onclick="switchTab('search')">🔍 ค้นหาเพลง</button>
  <button class="tab-btn" id="tabQueue" onclick="switchTab('queue')">🎤 คิวเพลง (0)</button>
</div>

<div class="wrap" id="paneSearch">
  <div class="input-box">
    <label class="label">ชื่อผู้ร้อง</label>
    <input type="text" id="singerInput" placeholder="เช่น โต้ง, มิ้นท์, โต๊ะ 3" oninput="saveSinger()">
    <div class="search-bar">
      <input type="text" id="searchInput" placeholder="ค้นหาชื่อเพลง หรือวางลิงก์ YouTube..." oninput="onSearchType()" onkeydown="if(event.key==='Enter') runSearch()">
      <button class="search-btn" onclick="runSearch()">ค้นหา</button>
    </div>
    <div class="mode-row" id="modeRow">
      <button class="mode-btn active" data-mode="all" onclick="setSearchMode('all')">ทั้งหมด</button>
      <button class="mode-btn" data-mode="karaoke" onclick="setSearchMode('karaoke')">คาราโอเกะ</button>
      <button class="mode-btn" data-mode="lyrics" onclick="setSearchMode('lyrics')">เนื้อเพลง</button>
      <button class="mode-btn" data-mode="cover" onclick="setSearchMode('cover')">Cover/สด</button>
    </div>
  </div>
  <div class="chips">
    <button class="chip" onclick="quickSearch('เพลงไทยฮิต')">เพลงฮิตไทย</button>
    <button class="chip" onclick="quickSearch('เพลงลูกทุ่งฮิต')">ลูกทุ่ง</button>
    <button class="chip" onclick="quickSearch('เพลงร็อกไทย')">ร็อกไทย</button>
    <button class="chip" onclick="quickSearch('karaoke hits')">English Hits</button>
  </div>
  <div id="results"><div class="empty">พิมพ์ชื่อเพลงเพื่อค้นหาอัจฉริยะจาก YouTube</div></div>
</div>

<div class="wrap hidden" id="paneQueue">
  <div id="queueList"><div class="empty">คิวเพลงว่างอยู่</div></div>
</div>

<div id="toast"></div>

<script>
let currentTab = 'search';
let searchMode = 'all';
let searchTimer = null;
let lastVolDrag = 0;
let perms = {
  remote_disable_delete: false,
  remote_disable_insert: false,
  remote_disable_play_now: false,
  remote_disable_controls: false,
  remote_block_duplicates: false
};
let lastPermsKey = '';

const urlToken = new URLSearchParams(window.location.search).get('token');
if (urlToken) {
  sessionStorage.setItem('ktv_remote_token', urlToken);
}
const REMOTE_TOKEN = urlToken || sessionStorage.getItem('ktv_remote_token') || '';

function apiHeaders(extra) {
  return Object.assign({ 'X-Remote-Token': REMOTE_TOKEN }, extra || {});
}

const singerEl = document.getElementById('singerInput');
singerEl.value = localStorage.getItem('ktv_singer') || '';
function saveSinger() { localStorage.setItem('ktv_singer', singerEl.value); }
function getSinger() { return singerEl.value.trim() || 'Guest'; }

function toast(msg, isWarn) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = isWarn ? 'warn' : '';
  el.style.display = 'block';
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.style.display = 'none'; }, isWarn ? 3000 : 1800);
}

function switchTab(tab) {
  currentTab = tab;
  document.getElementById('paneSearch').classList.toggle('hidden', tab !== 'search');
  document.getElementById('paneQueue').classList.toggle('hidden', tab !== 'queue');
  document.getElementById('tabSearch').className = 'tab-btn' + (tab === 'search' ? ' active-search' : '');
  document.getElementById('tabQueue').className = 'tab-btn' + (tab === 'queue' ? ' active-queue' : '');
  if (tab === 'queue') fetchState();
}

function onSearchType() {
  clearTimeout(searchTimer);
  const q = document.getElementById('searchInput').value.trim();
  if (q.length < 2) return;
  searchTimer = setTimeout(runSearch, 650);
}

function setSearchMode(mode) {
  searchMode = mode;
  document.querySelectorAll('#modeRow .mode-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.mode === mode);
  });
  if (document.getElementById('searchInput').value.trim()) runSearch();
}

function quickSearch(q) {
  document.getElementById('searchInput').value = q;
  runSearch();
}

async function runSearch() {
  clearTimeout(searchTimer);
  const q = document.getElementById('searchInput').value.trim();
  if (!q) return;
  const box = document.getElementById('results');
  box.innerHTML = '<div class="empty">กำลังค้นหา "' + escapeHtml(q) + '"...</div>';
  try {
    const res = await fetch('/api/search?q=' + encodeURIComponent(q) + '&mode=' + encodeURIComponent(searchMode), {
      headers: apiHeaders(),
    });
    if (res.status === 401) {
      box.innerHTML = '<div class="empty">รหัสเชื่อมต่อไม่ถูกต้อง กรุณาสแกน QR Code ใหม่</div>';
      return;
    }
    const data = await res.json();
    if (!data.ok) {
      box.innerHTML = '<div class="empty">ค้นหาไม่สำเร็จ: ' + escapeHtml(data.error || '') + '</div>';
      return;
    }
    const items = data.results || [];
    if (!items.length) {
      box.innerHTML = '<div class="empty">ไม่พบผลลัพธ์</div>';
      return;
    }
    window._lastSongs = items;
    renderSearchResults();
  } catch (e) {
    box.innerHTML = '<div class="empty">เชื่อมต่อคอมพิวเตอร์ไม่ได้</div>';
  }
}

function renderSearchResults() {
  const box = document.getElementById('results');
  const items = window._lastSongs || [];
  if (!items.length) return;
  let lastGroup = 'direct';
  let html = '';
  items.forEach((s, i) => {
    const grp = s.group || 'direct';
    if (grp !== lastGroup && (grp === 'artist' || grp === 'related')) {
      const icon = grp === 'artist' ? '✨' : '🔥';
      const fallback = grp === 'artist' ? 'เพลงอื่นของศิลปินนี้' : 'เพลงฮิต / แนวเดียวกัน';
      html += `<div class="sec-hdr ${grp}">${icon} ${escapeHtml(s.group_label || fallback)}</div>`;
    }
    lastGroup = grp;
    html += `
      <div class="card">
        <img class="thumb" src="${escapeHtml(s.thumbnail || '')}" onerror="this.style.visibility='hidden'">
        <div class="meta">
          <div class="title">${escapeHtml(s.title)}</div>
          <div class="sub">${escapeHtml(s.channel || 'YouTube')} • ${escapeHtml(s.duration_str || '--:--')}</div>
          <div class="actions">
            <button class="btn btn-add" onclick="addSong(${i}, false)">+ คิว</button>
            ${perms.remote_disable_insert ? '' : `<button class="btn btn-next" onclick="addSong(${i}, true)">แทรกคิว</button>`}
            ${perms.remote_disable_play_now ? '' : `<button class="btn btn-play" onclick="playNow(${i})">▶ เล่นเลย</button>`}
          </div>
        </div>
      </div>
    `;
  });
  box.innerHTML = html;
}

let currentTranspose = 0;
let currentPitchFine = 0.0;
let currentVocalCut = false;

function applyPermissionsUI() {
  const ctrlRow = document.querySelector('.ctrl-row');
  const volRow = document.querySelector('.vol-row');
  const keyRow = document.getElementById('keyRow');
  if (ctrlRow) ctrlRow.classList.toggle('hidden', !!perms.remote_disable_controls);
  if (volRow) volRow.classList.toggle('hidden', !!perms.remote_disable_controls);
  if (keyRow) keyRow.classList.toggle('hidden', !!perms.remote_disable_controls);
  const key = JSON.stringify(perms);
  if (key !== lastPermsKey) {
    lastPermsKey = key;
    renderSearchResults();
  }
}

function updateKeyLabels() {
  const tEl = document.getElementById('transposeVal');
  if (tEl) {
    tEl.textContent = currentTranspose > 0 ? `Transpose +${currentTranspose}` : `Transpose ${currentTranspose}`;
    tEl.style.color = currentTranspose > 0 ? '#ff2e93' : (currentTranspose < 0 ? '#00e5ff' : '#f1f5f9');
  }
  const pEl = document.getElementById('pitchVal');
  if (pEl) {
    const f = Number(currentPitchFine || 0).toFixed(1);
    pEl.textContent = currentPitchFine > 0 ? `Pitch +${f}` : `Pitch ${f}`;
    pEl.style.color = currentPitchFine > 0 ? '#ff2e93' : (currentPitchFine < 0 ? '#00e5ff' : '#f1f5f9');
  }
  const vEl = document.getElementById('vocalBtn');
  if (vEl) {
    vEl.classList.toggle('on', !!currentVocalCut);
    vEl.textContent = currentVocalCut ? 'ตัดเสียง: เปิด' : 'ตัดเสียง';
  }
}

function stepTranspose(delta) {
  setTranspose(Math.max(-6, Math.min(6, currentTranspose + delta)));
}

async function setTranspose(val) {
  currentTranspose = Math.max(-6, Math.min(6, Math.round(val)));
  updateKeyLabels();
  const res = await postJson('/api/control', { action: 'transpose', value: currentTranspose });
  const data = await res.json().catch(() => ({}));
  if (!data.ok && res.status === 403) { toast(data.error || 'ไม่อนุญาตให้ปรับคีย์ผ่านมือถือ', true); return; }
  setTimeout(fetchState, 200);
}

function stepPitch(delta) {
  const next = Math.round((currentPitchFine + delta) * 10) / 10;
  setPitchFine(next);
}

async function setPitchFine(val) {
  let target = Math.round(Math.max(-0.5, Math.min(0.5, val)) * 10) / 10;
  if (Math.abs(target) < 0.05) target = 0.0;
  currentPitchFine = target;
  updateKeyLabels();
  const res = await postJson('/api/control', { action: 'pitch_fine', value: currentPitchFine });
  const data = await res.json().catch(() => ({}));
  if (!data.ok && res.status === 403) { toast(data.error || 'ไม่อนุญาตให้ปรับ Pitch ผ่านมือถือ', true); return; }
  setTimeout(fetchState, 200);
}

async function toggleVocalCut() {
  currentVocalCut = !currentVocalCut;
  updateKeyLabels();
  const res = await postJson('/api/control', { action: 'vocal_cut', value: currentVocalCut });
  const data = await res.json().catch(() => ({}));
  if (!data.ok && res.status === 403) { toast(data.error || 'ไม่อนุญาตให้ตัดเสียงร้องผ่านมือถือ', true); return; }
  toast(currentVocalCut ? '🎤 เปิดตัดเสียงร้องแล้ว' : '🎤 ปิดตัดเสียงร้อง (เสียงปกติ)');
  setTimeout(fetchState, 200);
}

async function addSong(idx, playNext) {
  const song = (window._lastSongs || [])[idx];
  if (!song) return;
  try {
    const res = await postJson('/api/queue/add', { song, singer: getSinger(), play_next: playNext });
    if (res.status === 401) return;
    const data = await res.json();
    if (!data.ok) {
      toast(data.error || 'เพิ่มคิวไม่สำเร็จ', true);
      return;
    }
    const qPos = data.queue_position || '';
    if (data.duplicate) {
      const dupPos = (data.duplicate_positions && data.duplicate_positions[0]) || '';
      if (playNext) {
        toast(`⚠ มีในคิวแล้ว (#${dupPos}) — แทรกซ้ำคิว #1`, true);
      } else {
        toast(`⚠ มีในคิวแล้ว (#${dupPos}) — เพิ่มซ้ำคิว #${qPos}`, true);
      }
    } else if (playNext) {
      toast('⚡ แทรกเป็นคิว #1 เรียบร้อย!');
    } else {
      toast(`✓ เพิ่มลงคิว #${qPos} เรียบร้อย!`);
    }
    fetchState();
  } catch (e) {
    toast('เชื่อมต่อคอมพิวเตอร์ไม่ได้', true);
  }
}

async function playNow(idx) {
  const song = (window._lastSongs || [])[idx];
  if (!song) return;
  const res = await postJson('/api/queue/play_now', { song, singer: getSinger() });
  const data = await res.json().catch(() => ({}));
  if (!data.ok) { toast(data.error || 'ไม่อนุญาตให้เล่นเลยผ่านมือถือ', true); return; }
  toast('กำลังเริ่มเล่น...');
  fetchState();
}

async function sendCtrl(action, value) {
  const res = await postJson('/api/control', { action, value });
  const data = await res.json().catch(() => ({}));
  if (!data.ok && res.status === 403) { toast(data.error || 'ไม่อนุญาตให้ควบคุมเครื่องเล่นผ่านมือถือ', true); return; }
  setTimeout(fetchState, 200);
}

function onVolInput(v) {
  lastVolDrag = Date.now();
  document.getElementById('volVal').textContent = v + '%';
  sendCtrl('volume', Number(v));
}

async function queuePlay(uid) {
  const res = await postJson('/api/queue/play', { uid });
  const data = await res.json().catch(() => ({}));
  if (!data.ok) { toast(data.error || 'ไม่อนุญาตให้กดเล่นทันทีผ่านมือถือ', true); return; }
  toast('กำลังเล่นเพลงที่เลือก...');
  fetchState();
}

async function queueMove(uid, dir) {
  const res = await postJson('/api/queue/move', { uid, dir });
  const data = await res.json().catch(() => ({}));
  if (!data.ok) { toast(data.error || 'ไม่อนุญาตให้เลื่อนคิวผ่านมือถือ', true); return; }
  fetchState();
}

async function queueRemove(uid) {
  const res = await postJson('/api/queue/remove', { uid });
  const data = await res.json().catch(() => ({}));
  if (!data.ok) { toast(data.error || 'ไม่อนุญาตให้ลบคิวผ่านมือถือ', true); return; }
  fetchState();
}

async function postJson(url, body) {
  const res = await fetch(url, {
    method: 'POST',
    headers: apiHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(body),
  });
  if (res.status === 401) {
    toast('รหัสเชื่อมต่อไม่ถูกต้อง กรุณาสแกน QR ใหม่');
  }
  return res;
}

async function fetchState() {
  try {
    const res = await fetch('/api/state', { headers: apiHeaders() });
    if (res.status === 401) {
      document.getElementById('statusBadge').textContent = 'LOCKED';
      document.getElementById('nowTitle').textContent = 'รหัสเชื่อมต่อไม่ถูกต้อง';
      document.getElementById('nowSinger').textContent = 'กรุณาสแกน QR Code จากหน้าจอคอมใหม่';
      return;
    }
    const data = await res.json();
    if (data.permissions && typeof data.permissions === 'object') {
      perms = Object.assign({}, perms, data.permissions);
      applyPermissionsUI();
    }
    const now = data.now_playing;
    document.getElementById('nowTitle').textContent = now ? now.title : 'ยังไม่มีเพลงกำลังเล่น';
    document.getElementById('nowSinger').textContent = now
      ? '🎤 ' + (now.singer || 'Guest') + ' • ' + (now.duration_str || '--:--')
      : 'เลือกเพลงจากแท็บค้นหา';
    const st = (data.state || 'idle').toUpperCase();
    document.getElementById('statusBadge').textContent = st;
    document.getElementById('playBtn').textContent = data.state === 'playing' ? '⏸ พักเพลง' : '▶ เล่น/พัก';
    document.getElementById('muteBtn').textContent = data.muted ? '🔇' : '🔊';
    if (Date.now() - lastVolDrag > 1500 && typeof data.volume === 'number') {
      document.getElementById('volSlider').value = data.volume;
      document.getElementById('volVal').textContent = data.volume + '%';
    }
    if (typeof data.transpose === 'number') {
      currentTranspose = data.transpose;
    }
    if (typeof data.pitch_fine === 'number') {
      currentPitchFine = data.pitch_fine;
    }
    if (typeof data.vocal_cut === 'boolean') {
      currentVocalCut = data.vocal_cut;
    }
    updateKeyLabels();
    const q = data.queue || [];
    document.getElementById('tabQueue').textContent = `🎤 คิวเพลง (${q.length})`;
    const qBox = document.getElementById('queueList');
    if (!q.length) {
      qBox.innerHTML = '<div class="empty">คิวเพลงว่างอยู่</div>';
    } else {
      qBox.innerHTML = q.map((item, i) => `
        <div class="q-card ${i === 0 ? 'first' : ''}">
          <div class="q-top">
            <span class="q-num">#${i + 1}</span>
            <div class="title" style="flex:1">${escapeHtml(item.title)}</div>
          </div>
          <div class="q-bottom">
            <div class="sub">🎤 ${escapeHtml(item.singer || 'Guest')} • ${escapeHtml(item.duration_str || '--:--')}</div>
            <div class="q-btns">
              ${perms.remote_disable_play_now ? '' : `<button class="q-btn play" onclick="queuePlay('${item.uid}')">▶</button>`}
              ${perms.remote_disable_insert ? '' : `<button class="q-btn" ${i === 0 ? 'disabled' : ''} onclick="queueMove('${item.uid}','up')">▲</button>`}
              ${perms.remote_disable_insert ? '' : `<button class="q-btn" ${i === q.length - 1 ? 'disabled' : ''} onclick="queueMove('${item.uid}','down')">▼</button>`}
              ${perms.remote_disable_delete ? '' : `<button class="q-btn del" onclick="queueRemove('${item.uid}')">✕</button>`}
            </div>
          </div>
        </div>
      `).join('');
    }
  } catch (e) {}
}

function escapeHtml(s) {
  return String(s || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

fetchState();
setInterval(fetchState, 2000);
</script>
</body>
</html>
"""


class RemoteServer:
    """Lightweight LAN HTTP server enabling phone control over Wi-Fi."""

    def __init__(
        self,
        yt_engine: YouTubeEngine,
        queue_manager: QueueManager,
        get_player_status: Callable[[], dict],
        on_action: Callable[[str, dict], None],
        get_settings: Callable[[], dict] | None = None,
        port: int = 8765,
    ) -> None:
        self._yt = yt_engine
        self._qm = queue_manager
        self._get_player_status = get_player_status
        self._on_action = on_action
        self._get_settings = get_settings
        self.port = port
        self.lan_ip = get_lan_ip()
        self.token: str = ""
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def _get_permissions(self) -> dict:
        if self._get_settings is None:
            return {}
        try:
            data = self._get_settings() or {}
            return {
                "remote_disable_delete": bool(data.get("remote_disable_delete", False)),
                "remote_disable_insert": bool(data.get("remote_disable_insert", False)),
                "remote_disable_play_now": bool(data.get("remote_disable_play_now", False)),
                "remote_disable_controls": bool(data.get("remote_disable_controls", False)),
                "remote_block_duplicates": bool(data.get("remote_block_duplicates", False)),
                "remote_max_queue_per_singer": max(0, int(data.get("remote_max_queue_per_singer", 0) or 0)),
            }
        except Exception:
            return {}

    @property
    def is_running(self) -> bool:
        return self._server is not None

    @property
    def base_url(self) -> str:
        return f"http://{self.lan_ip}:{self.port}"

    @property
    def url(self) -> str:
        if self.token:
            return f"http://{self.lan_ip}:{self.port}/?token={self.token}"
        return self.base_url

    def start(self) -> str:
        if self._server is not None:
            return self.url

        self.lan_ip = get_lan_ip()
        self.token = secrets.token_hex(3).upper()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _format, *_args):
                # Silence noisy HTTP console logs
                return

            def _send_json(self, payload: dict, status: int = 200) -> None:
                data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)

            def _send_html(self, html: str) -> None:
                data = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _is_authorized(self, parsed) -> bool:
                if not owner.token:
                    return False
                supplied = (self.headers.get("X-Remote-Token") or "").strip()
                if not supplied:
                    qs = parse_qs(parsed.query)
                    supplied = (qs.get("token") or [""])[0].strip()
                return hmac.compare_digest(supplied.upper(), owner.token.upper())

            def _read_json(self) -> dict | None:
                raw_len = (self.headers.get("Content-Length") or "0").strip()
                try:
                    length = int(raw_len)
                except ValueError:
                    return {}
                if length <= 0:
                    return {}
                if length > MAX_BODY_BYTES:
                    return None
                raw = self.rfile.read(length)
                try:
                    parsed = json.loads(raw.decode("utf-8"))
                    return parsed if isinstance(parsed, dict) else {}
                except Exception:
                    return {}

            def do_GET(self):
                parsed = urlparse(self.path)
                path = parsed.path

                if path in ("/", "/index.html"):
                    self._send_html(MOBILE_HTML)
                    return

                if path.startswith("/api/") and not self._is_authorized(parsed):
                    self._send_json({"ok": False, "error": "Unauthorized"}, status=401)
                    return

                if path == "/api/state":
                    snap = owner._qm.get_snapshot()
                    p_status = owner._get_player_status()
                    snap.update(p_status)
                    snap["permissions"] = owner._get_permissions()
                    self._send_json(snap)
                    return

                if path == "/api/search":
                    qs = parse_qs(parsed.query)
                    raw_q = (qs.get("q") or [""])[0].strip()
                    if not raw_q:
                        self._send_json({"ok": True, "results": []})
                        return
                    mode_param = (qs.get("mode") or [""])[0].strip().lower()
                    if not mode_param:
                        mode_param = "karaoke" if (qs.get("karaoke") or ["0"])[0] == "1" else "all"
                    try:
                        if is_youtube_url(raw_q):
                            results = owner._yt._lookup_single_url(raw_q)
                            effective_q = raw_q
                        else:
                            lowered = raw_q.lower()
                            queries = [raw_q]
                            smart_suffix = ""
                            if mode_param == "karaoke":
                                if "คาราโอเกะ" not in raw_q and "karaoke" not in lowered:
                                    queries = [f"{raw_q} คาราโอเกะ", f"{raw_q} karaoke"]
                                smart_suffix = "คาราโอเกะ"
                            elif mode_param == "lyrics":
                                if "เนื้อเพลง" not in raw_q and "lyric" not in lowered:
                                    queries = [f"{raw_q} เนื้อเพลง", f"{raw_q} lyrics"]
                                smart_suffix = "เนื้อเพลง"
                            elif mode_param == "cover":
                                queries = [f"{raw_q} cover", f"{raw_q} live"]
                                smart_suffix = "cover"
                            effective_q = queries[0]
                            results = owner._yt._run_smart_search(
                                queries, direct_max=14, smart_suffix=smart_suffix
                            )
                        self._send_json({"ok": True, "query": effective_q, "results": results})
                    except Exception as exc:
                        self._send_json({"ok": False, "error": str(exc)}, status=500)
                    return

                self._send_json({"ok": False, "error": "Not found"}, status=404)

            def do_POST(self):
                parsed = urlparse(self.path)
                path = parsed.path

                if path.startswith("/api/") and not self._is_authorized(parsed):
                    self._send_json({"ok": False, "error": "Unauthorized"}, status=401)
                    return

                body = self._read_json()
                if body is None:
                    self._send_json({"ok": False, "error": "Payload too large"}, status=413)
                    return

                perms = owner._get_permissions()

                if path == "/api/queue/add":
                    song = body.get("song") or {}
                    singer = str(body.get("singer") or "Guest")
                    play_next = bool(body.get("play_next", False))
                    if play_next and perms.get("remote_disable_insert"):
                        self._send_json({"ok": False, "error": "ปิดใช้งานการแทรกคิวผ่านมือถืออยู่"}, status=403)
                        return
                    vid = str(song.get("id") or "").strip()
                    url = str(song.get("url") or "").strip()
                    existing_queue = owner._qm.get_snapshot()["queue"]
                    dup_positions = [
                        i + 1
                        for i, q_item in enumerate(existing_queue)
                        if (vid and str(q_item.get("id") or "").strip() == vid)
                        or (not vid and url and str(q_item.get("url") or "").strip() == url)
                    ]
                    if dup_positions and perms.get("remote_block_duplicates"):
                        self._send_json(
                            {"ok": False, "error": f"เพลงนี้อยู่ในคิวแล้ว (#{dup_positions[0]})"},
                            status=409,
                        )
                        return
                    max_per_singer = int(perms.get("remote_max_queue_per_singer", 0) or 0)
                    if max_per_singer > 0:
                        singer_key = singer.strip().lower()
                        singer_count = sum(
                            1
                            for q_item in existing_queue
                            if str(q_item.get("singer") or "Guest").strip().lower() == singer_key
                        )
                        if singer_count >= max_per_singer:
                            self._send_json(
                                {
                                    "ok": False,
                                    "error": f"คิวของ \"{singer}\" ครบสูงสุดแล้ว ({max_per_singer} เพลง)",
                                },
                                status=429,
                            )
                            return
                    item = owner._qm.add_song(song, singer=singer, play_next=play_next)
                    queue_pos = 1 if play_next else len(existing_queue) + 1
                    self._send_json(
                        {
                            "ok": True,
                            "item": item,
                            "duplicate": bool(dup_positions),
                            "duplicate_positions": dup_positions,
                            "queue_position": queue_pos,
                        }
                    )
                    return

                if path == "/api/queue/play_now":
                    if perms.get("remote_disable_play_now"):
                        self._send_json({"ok": False, "error": "ปิดใช้งานการกดเล่นเลยผ่านมือถืออยู่"}, status=403)
                        return
                    song = body.get("song") or {}
                    singer = str(body.get("singer") or "Guest")
                    owner._on_action("play_now", {"song": song, "singer": singer})
                    self._send_json({"ok": True})
                    return

                if path == "/api/queue/play":
                    if perms.get("remote_disable_play_now"):
                        self._send_json({"ok": False, "error": "ปิดใช้งานการกดเล่นตัดคิวผ่านมือถืออยู่"}, status=403)
                        return
                    uid = str(body.get("uid") or "")
                    owner._on_action("play_queue_item", {"uid": uid})
                    self._send_json({"ok": True})
                    return

                if path == "/api/queue/move":
                    if perms.get("remote_disable_insert"):
                        self._send_json({"ok": False, "error": "ปิดใช้งานการเลื่อนคิวผ่านมือถืออยู่"}, status=403)
                        return
                    uid = str(body.get("uid") or "")
                    direction = body.get("dir")
                    if direction == "up":
                        owner._qm.move_up(uid)
                    elif direction == "down":
                        owner._qm.move_down(uid)
                    self._send_json({"ok": True})
                    return

                if path == "/api/queue/remove":
                    if perms.get("remote_disable_delete"):
                        self._send_json({"ok": False, "error": "ปิดใช้งานการลบคิวผ่านมือถืออยู่"}, status=403)
                        return
                    uid = str(body.get("uid") or "")
                    owner._qm.remove_song(uid)
                    self._send_json({"ok": True})
                    return

                if path == "/api/queue/clear":
                    if perms.get("remote_disable_delete"):
                        self._send_json({"ok": False, "error": "ปิดใช้งานการล้างคิวผ่านมือถืออยู่"}, status=403)
                        return
                    owner._qm.clear_queue()
                    self._send_json({"ok": True})
                    return

                if path == "/api/control":
                    if perms.get("remote_disable_controls"):
                        self._send_json({"ok": False, "error": "ปิดใช้งานการควบคุมเครื่องเล่นผ่านมือถืออยู่"}, status=403)
                        return
                    action = str(body.get("action") or "")
                    owner._on_action(action, {"value": body.get("value")})
                    self._send_json({"ok": True})
                    return

                self._send_json({"ok": False, "error": "Not found"}, status=404)

        # Try configured port, falling back to next few ports if already in use
        last_err: Exception | None = None
        for p in range(self.port, self.port + 10):
            try:
                srv = ThreadingHTTPServer(("0.0.0.0", p), Handler)
                self.port = p
                self._server = srv
                break
            except OSError as exc:
                last_err = exc

        if self._server is None:
            raise RuntimeError(f"ไม่สามารถเปิดพอร์ต Mobile Remote ได้: {last_err}")

        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True, name="remote-http")
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        self.token = ""
