// e2e web: forms, live log, run history, notifications. No framework, no build step.
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

// ---------------------------------------------------------------------------
// Text helpers
// ---------------------------------------------------------------------------

const STATUS_TEXT = { running: "berjalan", ok: "selesai", fail: "gagal", stopped: "dihentikan" };
const STATUS_TONE = { running: "primary", ok: "ok", fail: "fail", stopped: "warn" };
const STATUS_ICON = { running: "bolt", ok: "ok", fail: "fail", stopped: "alert" };
const HARI = ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"];
const BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"];

// "2026-12-07" -> "Senin, 7 Desember 2026" (parsed as a local date, not UTC)
function longDate(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return `${HARI[new Date(y, m - 1, d).getDay()]}, ${d} ${BULAN[m - 1]} ${y}`;
}
function ago(ts) {
  const s = Math.round((Date.now() - ts) / 1000);
  if (s < 60) return `${Math.max(s, 0)} dtk lalu`;
  if (s < 3600) return `${Math.round(s / 60)} mnt lalu`;
  return new Date(ts).toLocaleString("id-ID", { hour: "2-digit", minute: "2-digit", day: "numeric", month: "short" });
}
function clock(ms) {
  const s = Math.floor(ms / 1000);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(r)}` : `${pad(m)}:${pad(r)}`;
}
function duration(job) {
  const s = ((job.ended || Date.now()) - job.started) / 1000;
  return s < 60 ? `${s.toFixed(1)} dtk` : `${Math.floor(s / 60)} mnt ${Math.round(s % 60)} dtk`;
}
function icon(name) {
  const src = $(`#icon-tpl`)?.content.querySelector(`[data-icon="${name}"] svg`);
  return src ? src.cloneNode(true) : document.createElement("span");
}
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

// Same rules as server.js: "name", "!name", "name=a|b", "name!=a|b", "name~value"
function isSet(v) {
  if (Array.isArray(v)) return v.length > 0;
  if (typeof v === "boolean") return v;
  return v != null && String(v).trim() !== "";
}
function test(cond, values) {
  let m;
  if ((m = cond.match(/^(\w+)!=(.*)$/))) return !m[2].split("|").includes(String(values[m[1]] ?? ""));
  if ((m = cond.match(/^(\w+)=(.*)$/))) return m[2].split("|").includes(String(values[m[1]] ?? ""));
  if ((m = cond.match(/^(\w+)~(.*)$/))) return [].concat(values[m[1]] ?? []).includes(m[2]);
  if (cond.startsWith("!")) return !isSet(values[cond.slice(1)]);
  return isSet(values[cond]);
}

// ---------------------------------------------------------------------------
// API + server status
// ---------------------------------------------------------------------------

class ApiError extends Error {
  constructor(message, { status = 0, data = {}, offline = false } = {}) {
    super(message);
    Object.assign(this, { status, data, offline });
  }
}

async function api(path, body, { timeout = 15000 } = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);
  let res;
  try {
    res = await fetch(path, {
      signal: ctrl.signal,
      ...(body === undefined ? {} : {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      }),
    });
  } catch (e) {
    Server.set(false);
    throw new ApiError(e.name === "AbortError" ? "Server tidak menjawab (timeout)." : "Server tidak bisa dihubungi.", { offline: true });
  } finally {
    clearTimeout(timer);
  }
  Server.set(true);
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && data.login) {
    location.href = `/login/?next=${encodeURIComponent(location.pathname + location.search)}`;
    throw new ApiError(data.error, { status: 401, data });
  }
  if (!res.ok) throw new ApiError(data.error || `Kesalahan server (HTTP ${res.status})`, { status: res.status, data });
  return data;
}

const Server = {
  online: true,
  set(online) {
    if (online === this.online) return;
    this.online = online;
    $("[data-offline]")?.toggleAttribute("hidden", online);
    const pill = $("[data-server]");
    if (pill) {
      pill.dataset.state = online ? "on" : "off";
      $("[data-server-text]", pill).textContent = online ? "SERVER" : "OFFLINE";
    }
    if (online) toast({ tone: "ok", title: "Terhubung lagi", text: "Server kembali merespons.", timeout: 3000 });
  },
};

// ---------------------------------------------------------------------------
// Toasts, desktop notifications, title flash
// ---------------------------------------------------------------------------

function toast({ tone = "info", title, text = "", actions = [], timeout = 6000 }) {
  const stack = $("[data-toasts]");
  const tpl = $("#toast-tpl");
  if (!stack || !tpl) return;
  const node = tpl.content.firstElementChild.cloneNode(true);
  node.classList.add(`tone-${tone}`);
  node.setAttribute("role", tone === "fail" ? "alert" : "status");
  $("[data-toast-icon]", node).append(icon({ ok: "ok", fail: "fail", warn: "alert" }[tone] || "info"));
  $("[data-toast-title]", node).textContent = title;
  $("[data-toast-text]", node).textContent = text;
  const bar = $("[data-toast-actions]", node);
  for (const a of actions) {
    const b = el(a.href ? "a" : "button", "toast-action", a.label);
    if (a.href) b.href = a.href; else b.type = "button";
    b.addEventListener("click", (e) => { a.onClick?.(e); close(); });
    bar.append(b);
  }
  if (!actions.length) bar.remove();

  let timer, left = timeout, since;
  const close = () => {
    clearTimeout(timer);
    node.classList.add("leaving");
    setTimeout(() => node.remove(), 200);
  };
  const run = () => { since = Date.now(); if (timeout) timer = setTimeout(close, left); };
  node.addEventListener("mouseenter", () => { clearTimeout(timer); left -= Date.now() - since; node.classList.add("paused"); });
  node.addEventListener("mouseleave", () => { node.classList.remove("paused"); run(); });
  $("[data-toast-close]", node).addEventListener("click", close);
  if (timeout) $("[data-toast-timer]", node).style.animationDuration = `${timeout}ms`;
  else $("[data-toast-timer]", node).remove();

  stack.append(node);
  while (stack.children.length > 4) stack.firstElementChild.remove();
  run();
  return close;
}

const Notify = {
  key: "e2e:notify",
  get on() { return localStorage.getItem(this.key) === "on" && "Notification" in window && Notification.permission === "granted"; },

  init() {
    const btn = $("[data-notify-toggle]");
    if (!btn) return;
    const sync = () => {
      btn.setAttribute("aria-pressed", String(this.on));
      btn.title = this.on ? "Notifikasi desktop: aktif" : "Notifikasi desktop: mati";
    };
    sync();
    btn.addEventListener("click", async () => {
      if (!("Notification" in window)) {
        return toast({ tone: "warn", title: "Tidak didukung", text: "Browser ini tidak mendukung notifikasi desktop." });
      }
      if (this.on) {
        localStorage.setItem(this.key, "off");
        toast({ tone: "info", title: "Notifikasi dimatikan", text: "Pemberitahuan tetap muncul di halaman ini.", timeout: 3000 });
      } else {
        const perm = Notification.permission === "default" ? await Notification.requestPermission() : Notification.permission;
        if (perm !== "granted") {
          toast({ tone: "warn", title: "Izin ditolak", text: "Izinkan notifikasi untuk situs ini di pengaturan browser, lalu coba lagi." });
        } else {
          localStorage.setItem(this.key, "on");
          toast({ tone: "ok", title: "Notifikasi aktif", text: "Anda diberi tahu saat proses selesai atau gagal, walau tab ini tidak dibuka.", timeout: 4000 });
        }
      }
      sync();
    });

    const original = document.title;
    document.addEventListener("visibilitychange", () => { if (!document.hidden) document.title = original; });
    this.flash = (text) => { if (document.hidden) document.title = `${text} · ${original}`; };
  },

  // Desktop notification + sound when the tab is not in front.
  desktop(job, detail) {
    if (!this.on || (!document.hidden && document.hasFocus())) return;
    try {
      const n = new Notification(`${job.title}: ${STATUS_TEXT[job.status]}`, {
        body: detail || `Selesai dalam ${duration(job)}.`, tag: `e2e-${job.id}-${job.started}`,
      });
      n.onclick = () => { window.focus(); location.href = `/t/${job.tool}/?job=${job.id}`; n.close(); };
    } catch { /* some browsers only allow notifications from a service worker */ }
    this.beep(job.status === "ok");
  },

  beep(ok) {
    try {
      const ctx = new AudioContext();
      const notes = ok ? [660, 880] : [330, 220];
      notes.forEach((f, i) => {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.type = "square"; o.frequency.value = f;
        g.gain.setValueAtTime(0.04, ctx.currentTime + i * 0.14);
        g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + i * 0.14 + 0.12);
        o.connect(g).connect(ctx.destination);
        o.start(ctx.currentTime + i * 0.14); o.stop(ctx.currentTime + i * 0.14 + 0.13);
      });
      setTimeout(() => ctx.close(), 600);
    } catch { /* audio blocked */ }
  },
};

// Announce a finished job once per browser (all open tabs share the list).
const Announce = {
  key: "e2e:announced",
  once(job) {
    const id = `${job.id}@${job.started}`;
    let seen;
    try { seen = JSON.parse(localStorage.getItem(this.key) || "[]"); } catch { seen = []; }
    if (seen.includes(id)) return false;
    localStorage.setItem(this.key, JSON.stringify([...seen, id].slice(-60)));
    return true;
  },
  job(job, detail) {
    if (!this.once(job)) return;
    const tone = { ok: "ok", fail: "fail", stopped: "warn" }[job.status] || "info";
    const here = $("[data-tool]")?.dataset.tool === job.tool;
    const title = { ok: "Selesai", fail: "Gagal", stopped: "Dihentikan" }[job.status] || "Selesai";
    toast({
      tone, title: `${job.title} · ${title}`,
      text: detail || `Kode ${job.code ?? "—"} · ${duration(job)}`,
      timeout: job.status === "ok" ? 7000 : 0,             // failures stay until closed
      actions: here ? [] : [{ label: "Lihat log", href: `/t/${job.tool}/?job=${job.id}` }],
    });
    Notify.flash?.(`${job.status === "ok" ? "✓" : "✗"} ${title}`);
    Notify.desktop(job, detail);
  },
};

// ---------------------------------------------------------------------------
// Confirm dialog
// ---------------------------------------------------------------------------

function confirmDialog(title, text, okLabel = "Ya") {
  const dlg = $("#confirm");
  if (!dlg) return Promise.resolve(window.confirm(`${title}\n\n${text}`));
  $("[data-confirm-title]", dlg).textContent = title;
  $("[data-confirm-text]", dlg).textContent = text;
  $("[data-confirm-ok] .btn-label", dlg).textContent = okLabel;
  dlg.returnValue = "";
  dlg.showModal();
  $("[data-confirm-ok]", dlg).focus();
  return new Promise((resolve) => dlg.addEventListener("close", () => resolve(dlg.returnValue === "ok"), { once: true }));
}

// ---------------------------------------------------------------------------
// Log viewer
// ---------------------------------------------------------------------------

const KEY_KINDS = new Set(["cmd", "head", "ok", "fail", "warn", "err", "end-ok", "end-fail"]);
const ERR_KINDS = new Set(["fail", "err", "end-fail"]);

// What kind of line the Python CLIs printed. stderr lines are "err" unless they look like a summary.
function classify(line) {
  const s = line.s;
  if (line.k === "cmd" || line.k === "end-ok" || line.k === "end-fail") return line.k;
  if (/^\s*(!!|✗)|\bgagal\b|\berror\b|exception|traceback|^\w+Error:|Gagal\s*:/i.test(s)) return "fail";
  if (line.k === "err") return "err";
  if (/^\s*(->|✓)|semua OK|\bOK\b|tersimpan|selesai\b/.test(s)) return "ok";
  if (/⚑|^\s*!\s|^\s*↻|peringatan|warning|dilewati/i.test(s)) return "warn";
  if (/^(={3,}|▍|┏━|┗━)|^\s*(Tanggal|Folder|Waktu|Status)\s*:/.test(s)) return "head";
  return "";
}
const PATH_RE = /^\s*(?:Folder|folder|output)\s*:?\s+((?:[A-Za-z]:\\|\/)[^\s].*?)\s*$/;

function createLog(card, toolId) {
  const out = $("[data-console]", card);
  const summary = $("[data-summary]", card);
  const counts = Object.fromEntries($$("[data-count]", card).map((c) => [c.dataset.count, c]));
  const lineCount = $("[data-line-count]", card);
  const newBtn = $("[data-new-output]", card);
  const jumpErr = $("[data-jump-error]", card);
  const followBtn = $("[data-follow]", card);
  const wrapBtn = $("[data-wrap]", card);
  const search = $("[data-log-search]", card);
  const hits = $("[data-log-hits]", card);
  const placeholder = out.innerHTML;

  let n = 0, nKey = 0, nErr = 0, group = null, follow = true, folders = [], firstError = null, raw = [];

  function reset() {
    out.innerHTML = "";
    n = nKey = nErr = 0; group = null; folders = []; firstError = null; raw = [];
    summary.hidden = true; summary.innerHTML = "";
    jumpErr.disabled = true;
    updateCounts();
  }
  function empty() { reset(); out.innerHTML = placeholder; }

  function updateCounts() {
    counts.all.textContent = n; counts.key.textContent = nKey; counts.err.textContent = nErr;
    counts.err.parentElement.classList.toggle("has-err", nErr > 0);
    lineCount.textContent = `${n} baris`;
  }

  function nearBottom() { return out.scrollHeight - out.scrollTop - out.clientHeight < 60; }

  function add(line) {
    raw.push(line);
    const stick = follow && nearBottom();
    for (const text of line.s.split("\n")) addOne({ ...line, s: text });
    updateCounts();
    if (stick) out.scrollTop = out.scrollHeight;
    else if (!nearBottom()) newBtn.hidden = false;
  }

  function addOne(line) {
    const text = line.s;
    // Rich tracebacks: "┌──── Traceback ────┐" ... "└────┘" fold into one row
    if (!group && /^┌.*Traceback/.test(text)) {
      group = el("details", "tb");
      const sum = el("summary", "tb-sum");
      sum.append(icon("alert"), el("span", null, "Traceback"), el("span", "tb-n", ""));
      group.append(sum, el("div", "tb-body"));
      out.append(group);
      nErr++; if (!firstError) firstError = group;
    }
    const kind = group ? "dim" : classify(line);
    const row = el("div", `line k-${kind || "out"}`);
    row.append(el("span", "ln", String(++n)), el("span", "ts", line.t != null ? `+${(line.t / 1000).toFixed(1)}s` : ""));
    const tx = el("span", "tx", text || " ");
    row.append(tx);
    row._text = text;

    const m = text.match(PATH_RE);
    if (m && !group) {
      folders.push(m[1]);
      const open = el("button", "line-act");
      open.type = "button";
      open.append(icon("folder-open"), el("span", null, "Buka"));
      open.title = `Buka ${m[1]} di Explorer`;
      open.addEventListener("click", () => reveal(m[1]));
      row.append(open);
    }

    if (group) {
      $(".tb-body", group).append(row);
      $(".tb-n", group).textContent = `${$$(".line", group).length} baris`;
      if (/^└/.test(text)) group = null;
      return;
    }
    if (KEY_KINDS.has(kind)) nKey++;
    if (ERR_KINDS.has(kind)) { nErr++; if (!firstError) firstError = row; }
    jumpErr.disabled = !firstError;
    out.append(row);
  }

  function finish(job) {
    const tail = raw.map((l) => l.s);
    const failLine = [...tail].reverse().find((s) => /^\s*Gagal\s*:/.test(s))
      || [...tail].reverse().find((s) => /^\w+(Error|Exception):|^\s*(!!|✗)/.test(s));
    const okLine = tail.find((s) => /Status\s*:\s*semua OK/.test(s));
    summary.innerHTML = "";
    summary.className = `run-summary tone-${STATUS_TONE[job.status]}`;
    const head = el("div", "sum-head");
    head.append(icon(STATUS_ICON[job.status]),
      el("strong", null, { ok: "Berhasil", fail: "Gagal", stopped: "Dihentikan" }[job.status] || STATUS_TEXT[job.status]));
    const stats = el("dl", "sum-stats");
    for (const [k, v] of [["Durasi", duration(job)], ["Kode", job.code ?? "—"], ["Baris", n], ["Error", nErr]]) {
      const d = el("div"); d.append(el("dt", null, k), el("dd", null, String(v))); stats.append(d);
    }
    head.append(stats);
    summary.append(head);
    const msg = job.status === "ok" ? (okLine || "Perintah selesai tanpa error.")
      : job.status === "stopped" ? "Dihentikan sebelum selesai."
      : failLine || `Perintah keluar dengan kode ${job.code}. Lihat baris merah di bawah.`;
    summary.append(el("p", "sum-msg", msg.trim()));
    const acts = el("div", "sum-actions");
    const folder = folders.at(-1);
    if (folder) acts.append(actionBtn("folder-open", "Buka folder hasil", () => reveal(folder)));
    if (firstError && job.status !== "ok") acts.append(actionBtn("alert", "Lihat error pertama", jumpToError));
    if (acts.children.length) summary.append(acts);
    summary.hidden = false;
    return msg.trim();
  }

  function actionBtn(ic, label, fn) {
    const b = el("button", "btn sm");
    b.type = "button";
    b.append(icon(ic), el("span", "btn-label", label));
    b.addEventListener("click", fn);
    return b;
  }

  function jumpToError() {
    if (!firstError) return;
    setFilter("all");
    if (firstError.tagName === "DETAILS") firstError.open = true;
    firstError.scrollIntoView({ block: "center", behavior: "smooth" });
    firstError.classList.add("flash");
    setTimeout(() => firstError.classList.remove("flash"), 1400);
  }

  function setFilter(f) {
    out.dataset.filter = f;
    for (const b of $$("[data-filter]", card)) {
      b.classList.toggle("on", b.dataset.filter === f);
      b.setAttribute("aria-checked", String(b.dataset.filter === f));
    }
  }

  let hitList = [], hitAt = -1;
  const runSearch = debounce(() => {
    const q = search.value.trim().toLowerCase();
    hitList = [];
    hitAt = -1;
    for (const row of $$(".line", out)) {
      const tx = $(".tx", row);
      const t = row._text ?? tx.textContent;
      const i = q ? t.toLowerCase().indexOf(q) : -1;
      row.classList.toggle("hit", i >= 0);
      row.classList.remove("current");
      if (i >= 0) {
        tx.textContent = "";
        tx.append(t.slice(0, i), el("mark", null, t.slice(i, i + q.length)), t.slice(i + q.length));
        hitList.push(row);
      } else if (tx.firstElementChild) tx.textContent = t || " ";
    }
    out.classList.toggle("searching", !!q);
    hits.textContent = q ? `${hitList.length} hasil` : "";
    if (hitList.length) nextHit();
  }, 150);
  function nextHit() {
    if (!hitList.length) return;
    hitList[hitAt]?.classList.remove("current");
    hitAt = (hitAt + 1) % hitList.length;
    const row = hitList[hitAt];
    row.closest("details")?.setAttribute("open", "");
    row.classList.add("current");
    row.scrollIntoView({ block: "center" });
    hits.textContent = `${hitAt + 1}/${hitList.length}`;
  }

  function text() { return raw.map((l) => l.s).join("\n"); }

  // toolbar
  for (const b of $$("[data-filter]", card)) b.addEventListener("click", () => setFilter(b.dataset.filter));
  search.addEventListener("input", runSearch);
  search.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); nextHit(); }
    if (e.key === "Escape") { search.value = ""; runSearch(); }
  });
  jumpErr.addEventListener("click", jumpToError);
  wrapBtn.addEventListener("click", () => {
    const on = out.classList.toggle("wrap");
    wrapBtn.setAttribute("aria-pressed", String(on));
  });
  followBtn.addEventListener("click", () => {
    follow = !follow;
    followBtn.setAttribute("aria-pressed", String(follow));
    if (follow) { out.scrollTop = out.scrollHeight; newBtn.hidden = true; }
  });
  newBtn.addEventListener("click", () => { out.scrollTop = out.scrollHeight; newBtn.hidden = true; });
  out.addEventListener("scroll", () => { if (nearBottom()) newBtn.hidden = true; });

  return { reset, empty, add, finish, text, jumpToError, setFilter };
}

async function reveal(path) {
  try {
    await api("/api/reveal", { path });
    toast({ tone: "ok", title: "Folder dibuka", text: path, timeout: 3000 });
  } catch (e) {
    toast({ tone: "fail", title: "Tidak bisa membuka folder", text: e.status === 404 ? `Folder tidak ada: ${path}` : e.message });
  }
}

async function copyText(btn, text, what = "Teks") {
  try {
    await navigator.clipboard.writeText(text);
    const label = $(".btn-label", btn);
    if (label) {
      const old = label.textContent;
      label.textContent = "Tersalin";
      setTimeout(() => (label.textContent = old), 1200);
    } else toast({ tone: "ok", title: `${what} tersalin`, timeout: 2000 });
  } catch {
    toast({ tone: "fail", title: "Gagal menyalin", text: "Browser menolak akses clipboard." });
  }
}

// ---------------------------------------------------------------------------
// Tool page
// ---------------------------------------------------------------------------

function setupTool(root) {
  const toolId = root.dataset.tool;
  const form = $("[data-form]", root);
  const fields = $$("[data-field]", form);
  const meta = $("[data-meta]", root);
  const elapsed = $("[data-elapsed]", root);
  const status = $("[data-status]", root);
  const runBtn = $("[data-run]", root);
  const stopBtn = $("[data-stop]", root);
  const linkBtn = $("[data-open-link]", root);
  const errorBox = $("[data-error]", root);
  const preview = $("[data-preview]", root);
  const log = createLog($("[data-console-card]", root), toolId);
  const storeKey = `e2e:${toolId}`;
  const unsupported = runBtn.hasAttribute("data-unsupported");
  let source = null, current = null, tick = null, retries = 0;

  // ----- values
  function values() {
    const v = {};
    for (const f of fields) {
      const name = f.dataset.field, type = f.dataset.type;
      if (type === "checkbox") v[name] = $("input", f).checked;
      else if (type === "multi") v[name] = $$("input:checked", f).map((i) => i.value);
      else v[name] = $("input, select", f).value;
    }
    return v;
  }

  function restore() {
    let saved;
    try { saved = JSON.parse(localStorage.getItem(storeKey) || "null"); } catch { saved = null; }
    if (!saved) return;
    for (const f of fields) {
      const name = f.dataset.field, type = f.dataset.type;
      if (!(name in saved)) continue;
      if (type === "checkbox") $("input", f).checked = !!saved[name];
      else if (type === "multi") $$("input", f).forEach((i) => { i.checked = [].concat(saved[name]).includes(i.value); });
      else if (type !== "date") $("input, select", f).value = saved[name]; // dates start empty (= today)
    }
  }

  // ----- validation
  function setFieldError(f, msg) {
    const box = $("[data-field-error]", f);
    f.classList.toggle("invalid", !!msg);
    if (box) { box.hidden = !msg; $("span", box).textContent = msg || ""; }
    $("input:not([type=checkbox]), select", f)?.setAttribute("aria-invalid", String(!!msg));
  }
  function clearErrors() {
    fields.forEach((f) => setFieldError(f, ""));
    errorBox.hidden = true;
  }
  function validate(v) {
    const problems = [];
    for (const f of fields) {
      if (f.hidden) { setFieldError(f, ""); continue; }
      const name = f.dataset.field, label = f.dataset.label, val = v[name];
      let msg = "";
      if (f.hasAttribute("data-required") && !isSet(val)) msg = `${label} wajib diisi.`;
      else if (f.dataset.type === "number" && isSet(val)) {
        const input = $("input", f), num = Number(val);
        if (!Number.isFinite(num)) msg = `${label} harus angka.`;
        else if (input.min !== "" && num < Number(input.min)) msg = `${label} minimal ${input.min}.`;
        else if (input.max !== "" && num > Number(input.max)) msg = `${label} maksimal ${input.max}.`;
      }
      if (!msg && typeof val === "string" && val.trim().startsWith("-")) msg = `${label} tidak boleh diawali tanda "-".`;
      setFieldError(f, msg);
      if (msg) problems.push({ f, msg });
    }
    return problems;
  }
  function showError(title, text) {
    $(".callout-title", errorBox).textContent = title.toUpperCase();
    $("[data-callout-text]", errorBox).textContent = text;
    errorBox.hidden = false;
  }
  // server messages look like "<Label> wajib diisi"
  function mapServerErrors(list = []) {
    for (const msg of list) {
      const f = fields.find((x) => msg.startsWith(x.dataset.label));
      if (f) setFieldError(f, msg.endsWith(".") ? msg : `${msg}.`);
    }
  }

  // ----- live UI
  const dateLabel = $("[data-date-label]", form);
  function updateDateLabel() {
    if (!dateLabel) return;
    const field = dateLabel.closest(".field");
    const v = $("[data-date-value]", field).value;
    DatePicker.show(field);
    const help = $(".help", field)?.textContent.replace(/^Kosong = /, "").replace(/\.$/, "");
    dateLabel.textContent = v ? `→ ${longDate(v)}` : `→ kosong: ${help || "bawaan"}`;
  }

  function refresh() {
    updateDateLabel();
    const v = values();
    for (const f of fields) if (f.dataset.showIf) f.hidden = !test(f.dataset.showIf, v);
    updatePreview(v);
  }
  const updatePreview = debounce(async (v) => {
    try {
      const r = await api("/api/preview", { tool: toolId, values: v });
      preview.textContent = `${r.cwd}> ${r.command}`;
      preview.parentElement.classList.remove("stale");
    } catch {
      preview.parentElement.classList.add("stale");
    }
  }, 150);

  function setRunning(running, job) {
    runBtn.disabled = running || unsupported;
    runBtn.classList.toggle("busy", running);
    stopBtn.hidden = !running;
    if (linkBtn) linkBtn.hidden = !running;
    clearInterval(tick);
    elapsed.hidden = !running;
    if (running && job) {
      const upd = () => (elapsed.textContent = clock(Date.now() - job.started));
      upd();
      tick = setInterval(upd, 1000);
    }
    if (job) {
      status.dataset.state = job.status;
      status.textContent = STATUS_TEXT[job.status] + (job.status === "running" ? "" : ` · ${duration(job)}`);
    }
  }

  // ----- streaming
  function attach(id) {
    if (source) source.close();
    retries = 0;
    source = new EventSource(`/api/jobs/${id}/stream`);
    source.onmessage = (ev) => {
      let msg;
      try { msg = JSON.parse(ev.data); } catch { return; }
      retries = 0;
      if (msg.type === "start") {
        current = msg.job;
        log.reset();
        msg.lines.forEach(log.add);
        meta.textContent = `#${current.id} · ${new Date(current.started).toLocaleTimeString("id-ID")}`;
        setRunning(current.status === "running", current);
      } else if (msg.type === "line") {
        log.add(msg);
      } else if (msg.type === "end") {
        const wasLive = current?.status === "running";
        current = msg.job;
        source.close();
        source = null;
        log.add({ k: current.status === "ok" ? "end-ok" : "end-fail", s: `— ${STATUS_TEXT[current.status]} (kode ${current.code}) dalam ${duration(current)}` });
        const detail = log.finish(current);
        setRunning(false, current);
        if (wasLive) Announce.job(current, detail);
        Runs.refresh();
      }
    };
    source.onerror = () => {
      if (!source) return;
      if (source.readyState === EventSource.CONNECTING) {
        retries++;
        status.dataset.state = "stopped";
        status.textContent = `menyambung ulang… (${retries})`;
        if (retries >= 5) {
          source.close();
          source = null;
          status.dataset.state = "fail";
          status.textContent = "koneksi ke server terputus";
          setRunning(false);
          toast({ tone: "fail", title: "Koneksi log terputus", text: "Proses mungkin masih berjalan di server. Muat ulang halaman untuk melihatnya.", timeout: 0,
            actions: [{ label: "Muat ulang", onClick: () => location.reload() }] });
        }
      }
    };
  }

  // ----- actions
  async function run() {
    clearErrors();
    const v = values();
    const problems = validate(v);
    if (problems.length) {
      problems[0].f.querySelector("input, select")?.focus();
      showError("Periksa isian", problems.map((p) => p.msg).join(" "));
      return;
    }
    runBtn.disabled = true;
    try {
      const job = await api("/api/run", { tool: toolId, values: v });
      localStorage.setItem(storeKey, JSON.stringify(v));
      history.replaceState(null, "", `?job=${job.id}`);
      current = job;
      attach(job.id);
      toast({ tone: "info", title: `${job.title} dimulai`, text: `#${job.id} · ${job.command}`, timeout: 2500 });
      Runs.refresh();
    } catch (err) {
      runBtn.disabled = unsupported;
      if (err.status === 409 && err.data?.id) {
        toast({ tone: "warn", title: "Masih berjalan", text: "Alat ini sedang berjalan. Menampilkan run yang aktif." });
        attach(err.data.id);
        return;
      }
      mapServerErrors(err.data?.errors);
      showError(err.offline ? "Server tidak terhubung" : "Tidak bisa dijalankan", err.message);
      if (err.offline) toast({ tone: "fail", title: "Server tidak terhubung", text: err.message });
    }
  }

  form.addEventListener("input", (e) => { const f = e.target.closest(".field"); if (f) setFieldError(f, ""); refresh(); });
  form.addEventListener("change", refresh);
  form.addEventListener("submit", (e) => { e.preventDefault(); if (!runBtn.disabled) run(); });
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && !document.querySelector("dialog[open]")) {
      e.preventDefault();
      if (!runBtn.disabled) run();
    }
  });

  stopBtn.addEventListener("click", async () => {
    if (!current) return;
    const ok = await confirmDialog("Hentikan proses?", `${current.title} (#${current.id}) akan dihentikan paksa, termasuk Chrome/Excel yang dibuka olehnya. File yang sedang ditulis bisa tidak lengkap.`, "Hentikan");
    if (!ok) return;
    stopBtn.disabled = true;
    try { await api(`/api/jobs/${current.id}/stop`, {}); }
    catch (e) { toast({ tone: "fail", title: "Gagal menghentikan", text: e.message }); }
    finally { stopBtn.disabled = false; }
  });

  $("[data-copy]", root)?.addEventListener("click", (e) => copyText(e.currentTarget, preview.textContent.replace(/^[^>]*>\s/, ""), "Perintah"));
  $("[data-copy-log]", root)?.addEventListener("click", (e) => copyText(e.currentTarget, log.text(), "Log"));
  $("[data-download-log]", root)?.addEventListener("click", () => {
    const text = log.text();
    if (!text) return toast({ tone: "info", title: "Log kosong", text: "Belum ada output untuk diunduh.", timeout: 2500 });
    const stamp = new Date(current?.started || Date.now()).toISOString().slice(0, 16).replace(/[:T]/g, "-");
    const head = current ? `# ${current.title} #${current.id}\n# ${current.command}\n# status: ${STATUS_TEXT[current.status]} (kode ${current.code ?? "—"})\n\n` : "";
    const a = el("a");
    a.href = URL.createObjectURL(new Blob([head + text], { type: "text/plain" }));
    a.download = `${toolId}-${current?.id ?? "log"}-${stamp}.log`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });

  $("[data-reset]", root)?.addEventListener("click", () => {
    localStorage.removeItem(storeKey);
    form.reset();
    $$("[data-date-value]", form).forEach((i) => { i.value = ""; }); // hidden inputs ignore reset()
    clearErrors();
    refresh();
    toast({ tone: "info", title: "Isian direset", text: "Kembali ke nilai awal.", timeout: 2500 });
  });

  for (const btn of $$("[data-preset]", form)) {
    btn.addEventListener("click", () => {
      const input = $("input", btn.closest(".field"));
      if (btn.dataset.preset === "") input.value = "";
      else {
        const d = new Date();
        d.setDate(d.getDate() + Number(btn.dataset.preset));
        input.value = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
      }
      refresh();
    });
  }
  for (const btn of $$("[data-toggle-all]", form)) {
    btn.addEventListener("click", () => {
      const boxes = $$("input[type=checkbox]", btn.closest(".field"));
      const all = boxes.every((b) => b.checked);
      boxes.forEach((b) => (b.checked = !all));
      refresh();
    });
  }
  for (const btn of $$("[data-step]", form)) {
    btn.addEventListener("click", () => {
      const input = $("input", btn.closest(".number"));
      try { Number(btn.dataset.step) > 0 ? input.stepUp() : input.stepDown(); } catch { /* empty value */ }
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
  }
  for (const btn of $$("[data-browse]", form)) {
    btn.addEventListener("click", () => {
      const input = $("input", btn.closest(".field"));
      FolderBrowser.open(input.value, (picked) => { input.value = picked; setFieldError(btn.closest(".field"), ""); refresh(); });
    });
  }

  restore();
  refresh();

  // Show the requested run, else whatever is still running for this tool, else the latest one.
  (async () => {
    const wanted = new URLSearchParams(location.search).get("job");
    let jobs = [];
    try { jobs = await api("/api/jobs"); } catch { return; }
    const mine = jobs.filter((j) => j.tool === toolId);
    const pick = mine.find((j) => j.id === wanted) || mine.find((j) => j.status === "running") || mine[0];
    if (pick) attach(pick.id);
    else if (wanted) toast({ tone: "warn", title: "Run tidak ditemukan", text: `#${wanted} sudah tidak ada (server dimulai ulang?).` });
  })();

  return { attach, toolId };
}

// ---------------------------------------------------------------------------
// History, running markers, finished-job notifications (polled)
// ---------------------------------------------------------------------------

const Runs = {
  tool: null,
  last: null,          // job key -> status from the previous poll
  timer: null,

  schedule(ms) { clearTimeout(this.timer); this.timer = setTimeout(() => this.refresh(), ms); },

  async refresh() {
    let jobs;
    try { jobs = await api("/api/jobs", undefined, { timeout: 8000 }); }
    catch { return this.schedule(5000); }
    const running = jobs.filter((j) => j.status === "running");
    this.schedule(running.length ? 2000 : 5000);

    // notify jobs that finished since the last poll (any page, any tool)
    const now = new Map(jobs.map((j) => [`${j.id}@${j.started}`, j.status]));
    if (this.last) {
      for (const j of jobs) {
        const before = this.last.get(`${j.id}@${j.started}`);
        if (before === "running" && j.status !== "running" && j.tool !== this.tool?.toolId) Announce.job(j);
      }
    }
    this.last = now;

    // running dots + last result per tool
    const runningTools = new Set(running.map((j) => j.tool));
    const latest = {};
    for (const j of jobs) if (j.status !== "running" && !latest[j.tool]) latest[j.tool] = j.status;
    for (const a of $$("[data-tool-link]")) {
      a.classList.toggle("running", runningTools.has(a.dataset.toolLink));
      const mark = $("[data-last]", a);
      if (mark) mark.dataset.state = latest[a.dataset.toolLink] || "";
    }
    const live = $("[data-live]");
    if (live) {
      live.hidden = !running.length;
      $("[data-live-text]", live).textContent = `${running.length} BERJALAN`;
    }

    for (const list of $$("[data-runs]")) {
      const filter = list.dataset.filter;
      const items = jobs.filter((j) => !filter || j.tool === filter).slice(0, 12);
      if (!items.length) continue;
      list.innerHTML = "";
      for (const j of items) list.append(this.row(j, !!filter));
    }
  },

  row(j, compact) {
    const li = el("li", `run state-${j.status}`);
    const ic = el("span", "run-icon");
    ic.append(icon(STATUS_ICON[j.status]));
    const link = el("a", "run-title", compact ? `Run #${j.id}` : j.title);
    link.href = `/t/${j.tool}/?job=${j.id}`;
    if (this.tool && j.tool === this.tool.toolId) {
      link.addEventListener("click", (e) => {
        e.preventDefault();
        history.replaceState(null, "", `?job=${j.id}`);
        this.tool.attach(j.id);
        $("[data-console-card]")?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    }
    const cmd = el("code", "run-cmd", j.command.replace(/^\S*python(\.exe)?\s/, "python "));
    const badge = el("span", `badge tone-${STATUS_TONE[j.status]}`, STATUS_TEXT[j.status].toUpperCase());
    const when = el("span", "when");
    when.append(el("b", "", duration(j)), el("span", "", ago(j.started)));
    when.title = new Date(j.started).toLocaleString();
    const main = el("div", "run-main");
    main.append(link, cmd);
    if (compact) li.classList.add("compact");
    else li.append(el("span", "run-id", `#${j.id}`));
    li.append(ic, main, badge, when);
    return li;
  },
};

// ---------------------------------------------------------------------------
// Folder browser
// ---------------------------------------------------------------------------

const FolderBrowser = {
  dialog: null, current: "", parent: null, onPick: null,

  init() {
    this.dialog = $("#browser");
    if (!this.dialog) return;
    $("[data-up]", this.dialog).addEventListener("click", () => this.go(this.parent ?? ""));
    $("[data-choose]", this.dialog).addEventListener("click", () => {
      if (!this.current) return;
      this.onPick?.(this.current);
      this.dialog.close();
    });
  },

  open(start, onPick) {
    this.onPick = onPick;
    this.dialog.showModal();
    this.go(start || "");
  },

  async go(target) {
    const list = $("[data-list]", this.dialog);
    const info = $("[data-info]", this.dialog);
    list.classList.add("loading");
    let data;
    try { data = await api(`/api/fs?path=${encodeURIComponent(target)}`); }
    catch (e) {
      list.classList.remove("loading");
      if (target && !e.offline) {
        toast({ tone: "warn", title: "Folder tidak bisa dibuka", text: `${target}: ${e.message}`, timeout: 4000 });
        return this.go("");
      }
      info.textContent = e.message;
      return;
    }
    list.classList.remove("loading");
    this.current = data.path;
    this.parent = data.parent;
    $("[data-current]", this.dialog).textContent = data.path || "Pilih lokasi awal";
    $("[data-up]", this.dialog).disabled = data.parent === null;
    $("[data-choose]", this.dialog).disabled = !data.path;
    info.textContent = data.path ? `${data.dirs.length} folder · ${data.files} file` : "";

    const shortcuts = $("[data-shortcuts]", this.dialog);
    shortcuts.innerHTML = "";
    for (const s of data.shortcuts) {
      const b = el("button", `btn sm${s.path === data.path ? " primary" : ""}`);
      b.type = "button";
      b.append(el("span", "btn-label", s.name));
      b.addEventListener("click", () => this.go(s.path));
      shortcuts.append(b);
    }

    list.innerHTML = "";
    for (const d of data.dirs) {
      const li = el("li");
      const b = el("button");
      b.type = "button";
      b.append(icon("folder-open"), el("span", null, d.name));
      b.addEventListener("click", () => this.go(d.path));
      li.append(b);
      list.append(li);
    }
    if (data.path && !data.dirs.length) list.append(el("li", "empty", "Tidak ada subfolder."));
  },
};

// ---------------------------------------------------------------------------
// Chrome: theme toggle, sidebar search (Ctrl+K), scramble on hover
// ---------------------------------------------------------------------------

function setupTheme() {
  $("[data-theme-toggle]")?.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("e2e:theme", next);
  });
}

// Mobile: the sidebar (search + tool list) becomes a drawer under the top row.
function setupMenu() {
  const btn = $("[data-menu-toggle]");
  if (!btn) return;
  const mobile = matchMedia("(max-width: 820px)");
  const set = (open) => {
    document.body.classList.toggle("menu-open", open);
    btn.setAttribute("aria-expanded", String(open));
  };
  btn.addEventListener("click", () => {
    const open = !document.body.classList.contains("menu-open");
    set(open);
    if (open) $("[data-search-input]")?.focus({ preventScroll: true });
  });
  $("[data-side]")?.addEventListener("click", (e) => { if (e.target.closest("a")) set(false); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && document.body.classList.contains("menu-open")) { set(false); btn.focus(); }
  });
  mobile.addEventListener("change", () => set(false));
}

function setupSearch() {
  const input = $("[data-search-input]");
  if (!input) return;
  const empty = $("[data-search-empty]");
  const emptyMain = $("[data-search-empty-main]");
  input.addEventListener("input", () => {
    const q = input.value.trim().toLowerCase();
    let shown = 0;
    for (const group of $$(".nav-group")) {
      let any = false;
      for (const a of $$(".nav-item", group)) {
        const hit = !q || a.dataset.search.includes(q);
        a.parentElement.hidden = !hit;
        any ||= hit;
        shown += hit;
      }
      group.hidden = !any;
      if (q && any) group.open = true;
    }
    for (const tile of $$(".tile[data-search]")) tile.hidden = !!q && !tile.dataset.search.includes(q);
    let sections = 0;
    for (const sec of $$("[data-group]")) {
      sec.hidden = !!q && !$$(".tile", sec).some((t) => !t.hidden);
      sections += !sec.hidden;
    }
    if (empty) empty.hidden = shown > 0;
    if (emptyMain) emptyMain.hidden = sections > 0;
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { input.value = ""; input.dispatchEvent(new Event("input")); input.blur(); }
    if (e.key === "Enter") $$(".nav-item").find((a) => !a.parentElement.hidden)?.click();
  });
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); input.focus(); input.select(); }
  });
}

const GLYPHS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#%&*+=<>/";
function scramble(target) {
  if (target.dataset.busy || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const final = (target.dataset.text ??= target.textContent);
  target.dataset.busy = "1";
  let frame = 0;
  const total = 14;
  const step = () => {
    frame++;
    const done = Math.floor((frame / total) * final.length);
    target.textContent = [...final].map((c, i) => (i < done || c === " " ? c : GLYPHS[(Math.random() * GLYPHS.length) | 0])).join("");
    if (frame < total) setTimeout(step, 28);   // timers, not rAF: rAF stalls in background tabs
    else { target.textContent = final; delete target.dataset.busy; }
  };
  setTimeout(step, 28);
}
function setupScramble() {
  document.addEventListener("pointerover", (e) => {
    const host = e.target.closest?.(".tile, .nav-item, .btn");
    if (!host || host.contains(e.relatedTarget) || host.disabled) return;
    const t = $("[data-scramble]", host);
    if (t) scramble(t);
  });
}

// Pixel icons only look sharp when their box starts on a whole device pixel. Text widths and
// centring often leave them at x.4 / y.5, so shift each one (via `translate`, which leaves
// `transform` free for hover effects) to the nearest device pixel.
// ---------------------------------------------------------------------------
// Date picker: calendar popover for [data-datepicker] fields
// ---------------------------------------------------------------------------

const DatePicker = {
  open: null, // { group, focus: iso of the highlighted day }

  iso(d) {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  },
  parse(iso) {
    const [y, m, d] = iso.split("-").map(Number);
    return new Date(y, m - 1, d);
  },

  // keep the trigger text in step with the hidden value (called from refresh)
  show(scope) {
    const group = $("[data-datepicker]", scope);
    if (!group) return;
    const v = $("[data-date-value]", group).value;
    const text = $("[data-date-text]", group);
    text.textContent = v ? v.split("-").reverse().join("/") : "dd/mm/yyyy";
    text.classList.toggle("empty", !v);
  },

  init() {
    for (const group of $$("[data-datepicker]")) {
      const trigger = $("[data-date-trigger]", group);
      const pop = $("[data-date-pop]", group);
      trigger.addEventListener("click", () => (this.open?.group === group ? this.close() : this.openFor(group)));
      trigger.addEventListener("keydown", (e) => {
        if (e.key === "ArrowDown") { e.preventDefault(); this.openFor(group); }
      });
      for (const b of $$("[data-dp-step]", pop)) b.addEventListener("click", () => this.step(Number(b.dataset.dpStep)));
      $("[data-dp-title]", pop).addEventListener("click", () => { this.open.focus = this.iso(new Date()); this.render(); });
      $("[data-dp-today]", pop).addEventListener("click", () => this.pick(this.iso(new Date())));
      $("[data-dp-clear]", pop).addEventListener("click", () => this.pick(""));
      $("[data-dp-grid]", pop).addEventListener("click", (e) => {
        const day = e.target.closest("[data-iso]");
        if (day) this.pick(day.dataset.iso);
      });
      pop.addEventListener("keydown", (e) => this.key(e));
      this.show(group.parentElement);
    }
    document.addEventListener("pointerdown", (e) => {
      if (this.open && !this.open.group.contains(e.target)) this.close(false);
    });
  },

  openFor(group) {
    this.close(false);
    const v = $("[data-date-value]", group).value;
    this.open = { group, focus: v || this.iso(new Date()) };
    const pop = $("[data-date-pop]", group);
    const trigger = $("[data-date-trigger]", group);
    pop.hidden = false;
    pop.classList.remove("up");
    trigger.setAttribute("aria-expanded", "true");
    this.render();
    // flip upward when there is no room below but there is above (below the sticky top row on mobile);
    // otherwise open downward and scroll it into view
    const r = pop.getBoundingClientRect();
    const rail = $(".rail");
    const top = rail && getComputedStyle(rail).flexDirection === "row" ? rail.offsetHeight : 0;
    if (r.bottom > window.innerHeight - 8) {
      if (r.height + 8 < trigger.getBoundingClientRect().top - top) pop.classList.add("up");
      else pop.scrollIntoView({ block: "nearest" });
    }
    $(".dp-day.focus", pop)?.focus();
  },

  close(refocus = true) {
    if (!this.open) return;
    const { group } = this.open;
    $("[data-date-pop]", group).hidden = true;
    const trigger = $("[data-date-trigger]", group);
    trigger.setAttribute("aria-expanded", "false");
    this.open = null;
    if (refocus) trigger.focus();
  },

  pick(iso) {
    const input = $("[data-date-value]", this.open.group);
    input.value = iso;
    this.close();
    input.dispatchEvent(new Event("input", { bubbles: true }));
  },

  step(months) {
    const f = this.parse(this.open.focus);
    const target = new Date(f.getFullYear(), f.getMonth() + months, 1);
    const last = new Date(target.getFullYear(), target.getMonth() + 1, 0).getDate();
    target.setDate(Math.min(f.getDate(), last));
    this.open.focus = this.iso(target);
    this.render();
  },

  key(e) {
    const moves = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 };
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); return this.close(); }
    if (e.key === "PageUp" || e.key === "PageDown") {
      e.preventDefault();
      this.step(e.key === "PageUp" ? -1 : 1);
    } else if (e.key in moves && e.target.closest(".dp-grid")) {
      e.preventDefault();
      const d = this.parse(this.open.focus);
      d.setDate(d.getDate() + moves[e.key]);
      this.open.focus = this.iso(d);
      this.render();
    } else return;
    $(".dp-day.focus", this.open.group)?.focus();
  },

  render() {
    const { group, focus } = this.open;
    const selected = $("[data-date-value]", group).value;
    const today = this.iso(new Date());
    const f = this.parse(focus);
    const first = new Date(f.getFullYear(), f.getMonth(), 1);
    $("[data-dp-title]", group).textContent = `${BULAN[f.getMonth()]} ${f.getFullYear()}`;
    const grid = $("[data-dp-grid]", group);
    grid.replaceChildren();
    // weeks start on Monday; always 6 rows so the popover keeps its height
    const start = new Date(first);
    start.setDate(1 - ((first.getDay() + 6) % 7));
    for (let i = 0; i < 42; i++) {
      const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
      const iso = this.iso(d);
      const b = el("button", "dp-day", String(d.getDate()));
      b.type = "button";
      b.dataset.iso = iso;
      b.tabIndex = iso === focus ? 0 : -1;
      b.setAttribute("aria-label", longDate(iso));
      if (d.getMonth() !== f.getMonth()) b.classList.add("out");
      if (d.getDay() === 0) b.classList.add("sun");
      if (iso === today) b.classList.add("today");
      if (iso === selected) { b.classList.add("selected"); b.setAttribute("aria-pressed", "true"); }
      if (iso === focus) b.classList.add("focus");
      grid.append(b);
    }
  },
};

const PixelSnap = {
  run() {
    const dpr = window.devicePixelRatio || 1;
    const icons = $$("svg.ico");
    for (const s of icons) s.style.translate = "";          // measure the natural position first
    const rects = icons.map((s) => s.getBoundingClientRect());
    icons.forEach((s, i) => {
      const r = rects[i];
      if (!r.width) return;
      const dx = Math.round(r.x * dpr) / dpr - r.x;
      const dy = Math.round(r.y * dpr) / dpr - r.y;
      if (Math.abs(dx) > 0.01 || Math.abs(dy) > 0.01) s.style.translate = `${dx.toFixed(3)}px ${dy.toFixed(3)}px`;
    });
  },
  init() {
    const later = debounce(() => this.run(), 60);
    later();
    document.fonts?.ready.then(later);
    window.addEventListener("resize", later);
    new MutationObserver(later).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden", "open", "class"] });
    // scrolling containers keep integer offsets, so no need to listen to scroll
  },
};

// ---------------------------------------------------------------------------

window.addEventListener("error", (e) => toast({ tone: "fail", title: "Kesalahan di halaman", text: e.message, timeout: 8000 }));
window.addEventListener("unhandledrejection", (e) => {
  if (e.reason instanceof ApiError) return; // already reported where it happened
  toast({ tone: "fail", title: "Kesalahan di halaman", text: String(e.reason?.message || e.reason), timeout: 8000 });
});

// ---------------------------------------------------------------------------
// Login page + logout button
// ---------------------------------------------------------------------------

function setupLogin() {
  const form = $("[data-login]");
  const error = $("[data-login-error]");
  const submit = $("[data-login-submit]");
  const pass = $("input[name=password]", form);
  const showError = (msg) => {
    $("span", error).textContent = msg;
    error.hidden = !msg;
  };
  $("[data-reveal]", form).addEventListener("click", (e) => {
    const show = pass.type === "password";
    pass.type = show ? "text" : "password";
    e.currentTarget.textContent = show ? "SEMBUNYI" : "LIHAT";
    e.currentTarget.setAttribute("aria-pressed", String(show));
  });
  form.addEventListener("input", () => showError(""));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const user = form.user.value.trim(), password = pass.value;
    if (!user || !password) {
      showError("Isi pengguna dan kata sandi.");
      (user ? pass : form.user).focus();
      return;
    }
    submit.disabled = true;
    submit.classList.add("busy");
    try {
      await api("/api/login", { user, password });
      const next = new URLSearchParams(location.search).get("next") || "/";
      location.replace(next.startsWith("/") && !next.startsWith("//") ? next : "/");
    } catch (err) {
      showError(err.message);
      pass.select();
      submit.disabled = false;
      submit.classList.remove("busy");
    }
  });
  form.user.focus();
}

async function setupLogout() {
  const btn = $("[data-logout]");
  if (!btn) return;
  try {
    const s = await api("/api/session");
    if (!s.auth) return;
    btn.hidden = false;
    btn.title = `Keluar (${s.user})`;
  } catch { return; }
  btn.addEventListener("click", async () => {
    try { await api("/api/logout", {}); } catch {}
    location.href = "/login/";
  });
}

document.addEventListener("DOMContentLoaded", () => {
  setupTheme();
  if (document.body.dataset.page === "login") return setupLogin();
  setupLogout();
  setupMenu();
  setupSearch();
  setupScramble();
  Notify.init();
  FolderBrowser.init();
  DatePicker.init();
  PixelSnap.init();
  const root = $("[data-tool]");
  if (root) Runs.tool = setupTool(root);
  Runs.refresh();
});
