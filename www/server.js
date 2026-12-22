// e2e web — serves the 11ty site and runs the automation scripts.
//
//   node server.js          build the site once, then serve
//   node server.js --dev    rebuild on every change
//
// Only commands defined in src/_data/tools.json can run. Arguments are passed
// to the process as a list (no shell), and by default the server listens on
// 127.0.0.1 only.

import http from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import crypto from "node:crypto";
import { spawn } from "node:child_process";
import { StringDecoder } from "node:string_decoder";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");

// ---------------------------------------------------------------------------
// Terminal output: one line per event, time · symbol · what · detail
//   07.33.36  ▶  #1 Tarik + proses
//                run 2026-12-14 filling loss komponen
//   07.34.08  ✓  #1 Tarik + proses        selesai · 32.2 dtk
// ---------------------------------------------------------------------------

const COLOR = process.stdout.isTTY && !process.env.NO_COLOR;
const paint = (code) => (s) => (COLOR ? `\x1b[${code}m${s}\x1b[0m` : String(s));
const c = {
  dim: paint("2"), bold: paint("1"), blue: paint("38;2;94;124;255"),
  green: paint("32"), red: paint("31"), yellow: paint("33"), cyan: paint("36"),
};
const INDENT = " ".repeat(15);

function fit(text, room) {
  const max = Math.max(20, (process.stdout.columns || 120) - room);
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

function seconds(ms) {
  const s = ms / 1000;
  return s < 60 ? `${s.toFixed(1)} dtk` : `${Math.floor(s / 60)} mnt ${Math.round(s % 60)} dtk`;
}

/** say("ok", "#1 Tarik + proses", "selesai · 32.2 dtk", ["more detail"]) */
function say(kind, what, detail = "", extra = []) {
  const [sym, tone] = {
    start: ["▶", c.blue], ok: ["✓", c.green], fail: ["✗", c.red], stop: ["■", c.yellow],
    info: ["●", c.cyan], warn: ["!", c.yellow], error: ["✗", c.red], reload: ["↻", c.cyan],
  }[kind] || ["·", c.dim];
  const time = new Date().toLocaleTimeString("id-ID", { hour12: false });
  const head = detail ? `${what.padEnd(26)} ${tone(detail)}` : what;
  const lines = [`${c.dim(time)}  ${tone(sym)}  ${kind === "start" ? c.bold(head) : head}`];
  for (const line of extra) if (line) lines.push(`${INDENT}${c.dim(fit(line, INDENT.length))}`);
  (kind === "error" ? console.error : console.log)(lines.join("\n"));
}
const SITE = path.join(HERE, "_site");
const TOOLS_FILE = path.join(HERE, "src", "_data", "tools.json");

// --dev: this process only supervises. The real server runs as a child and is
// restarted whenever server.js or .env changes, so edits there take effect
// without a manual restart (11ty already rebuilds the pages on its own).
if (process.argv.includes("--dev") && !process.env.E2E_DEV_CHILD) {
  const watched = new Set(["server.js", ".env"]);
  let child = null, restarting = false, timer = null;
  const start = () => {
    child = spawn(process.execPath, process.argv.slice(1), {
      stdio: ["inherit", "inherit", "inherit", "ipc"],
      env: { ...process.env, E2E_DEV_CHILD: "1" },
    });
    child.on("exit", (code) => {
      child = null;
      if (restarting) { restarting = false; start(); }
      else if (code) say("error", "server berhenti karena error", "", ["simpan server.js / .env untuk mencoba lagi"]);
    });
  };
  const restart = () => {
    say("reload", "server dimulai ulang", "server.js / .env berubah");
    if (!child) return start();
    restarting = true;
    child.send("shutdown");
  };
  fs.watch(HERE, (_, file) => {
    if (!watched.has(String(file))) return;
    clearTimeout(timer);
    timer = setTimeout(restart, 200); // editors write in several steps
  });
  const stop = () => {
    if (child) child.send("shutdown");
    setTimeout(() => process.exit(0), 300);
  };
  process.on("SIGINT", stop);
  process.on("SIGTERM", stop);
  start();
  await new Promise(() => {}); // the child does the work from here
}

// www/.env (gitignored) holds local settings such as the login password.
if (fs.existsSync(path.join(HERE, ".env"))) process.loadEnvFile(path.join(HERE, ".env"));

const PORT = Number(process.env.PORT || 4321);
const HOST = process.env.HOST || "127.0.0.1";
const ALLOW_HOSTS = (process.env.ALLOW_HOSTS || "")
  .split(",")
  .map((h) => h.trim().toLowerCase())
  .filter(Boolean);
const DEV = process.argv.includes("--dev");
const IS_WIN = process.platform === "win32";

const MAX_LINES = 5000;
const MAX_JOBS = 30;
const ANSI = /\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07/g;

// ---------------------------------------------------------------------------
// tools.json -> command line
// ---------------------------------------------------------------------------

function loadTools() {
  const data = JSON.parse(fs.readFileSync(TOOLS_FILE, "utf8"));
  return new Map(data.items.map((t) => [t.id, t]));
}

function venvPython(dir) {
  const venv = IS_WIN
    ? path.join(ROOT, dir, ".venv", "Scripts", "python.exe")
    : path.join(ROOT, dir, ".venv", "bin", "python");
  if (fs.existsSync(venv)) return venv;
  return IS_WIN ? "python" : "python3";
}

let bashCache;
function findBash() {
  if (!IS_WIN) return "bash";
  if (bashCache) return bashCache;
  // C:\Windows\System32\bash.exe is WSL, not Git Bash: look next to git.exe instead
  const candidates = [];
  for (const dir of (process.env.PATH || "").split(";")) {
    if (dir && fs.existsSync(path.join(dir, "git.exe"))) {
      for (const rel of [
        "../bin",
        "../usr/bin",
        "../../bin",
        "../../usr/bin",
      ]) {
        candidates.push(path.join(dir, rel, "bash.exe"));
      }
    }
  }
  candidates.push("C:\\Program Files\\Git\\bin\\bash.exe");
  bashCache = candidates.find((p) => fs.existsSync(p)) || "bash";
  return bashCache;
}

function special(token) {
  const py = token.match(/^\{py:([^}]+)\}$/);
  if (py) return venvPython(py[1]);
  if (token === "{bash}") return findBash();
  return null;
}

function isSet(v) {
  if (Array.isArray(v)) return v.length > 0;
  if (typeof v === "boolean") return v;
  return v != null && String(v).trim() !== "";
}

// "name", "!name", "name=a|b", "name!=a|b", "name~value" (array contains)
function test(cond, values) {
  let m;
  if ((m = cond.match(/^(\w+)!=(.*)$/)))
    return !m[2].split("|").includes(String(values[m[1]] ?? ""));
  if ((m = cond.match(/^(\w+)=(.*)$/)))
    return m[2].split("|").includes(String(values[m[1]] ?? ""));
  if ((m = cond.match(/^(\w+)~(.*)$/)))
    return [].concat(values[m[1]] ?? []).includes(m[2]);
  if (cond.startsWith("!")) return !isSet(values[cond.slice(1)]);
  return isSet(values[cond]);
}

function expand(item, values, keepEmpty) {
  const s = special(item);
  if (s) return [s];
  const whole = item.match(/^\{(\w+)\}$/);
  if (whole) {
    const v = values[whole[1]];
    if (Array.isArray(v)) return v.map(String);
    if (!isSet(v)) return keepEmpty ? [""] : null;
    return [String(v)];
  }
  let missing = false;
  const out = item.replace(/\{(\w+)\}/g, (_, k) => {
    if (!isSet(values[k])) missing = true;
    return isSet(values[k]) ? String(values[k]) : "";
  });
  return missing && !keepEmpty ? null : [out];
}

function buildArgs(tool, values) {
  const out = [];
  for (const item of tool.run) {
    if (typeof item === "string") {
      out.push(...(expand(item, values, false) || []));
      continue;
    }
    if (item.when && !test(item.when, values)) continue;
    const parts = [];
    let complete = true;
    for (const a of item.args) {
      const r = expand(a, values, !!item.keepEmpty);
      if (!r) {
        complete = false;
        break;
      }
      parts.push(...r);
    }
    if (complete) out.push(...parts);
  }
  return out;
}

function normalize(tool, raw = {}) {
  const fields = tool.fields || [];
  const values = {};
  for (const f of fields) {
    let v = raw[f.name];
    if (f.type === "checkbox") v = v === true || v === "true" || v === "on";
    else if (f.type === "multi") {
      const allowed = new Set(f.options.map((o) => o.value));
      v = []
        .concat(v ?? [])
        .map(String)
        .filter((x) => allowed.has(x));
    } else {
      v = v == null ? "" : String(v).trim();
      if (f.type === "path") v = v.replace(/^["']+|["']+$/g, "");
      if (f.type === "datetime") v = v.replace("T", " ");
    }
    values[f.name] = v;
  }
  const errors = [];
  for (const f of fields) {
    if (f.showIf && !test(f.showIf, values)) {
      values[f.name] =
        f.type === "multi" ? [] : f.type === "checkbox" ? false : "";
      continue;
    }
    const v = values[f.name];
    if (f.required && !isSet(v)) errors.push(`${f.label} wajib diisi`);
    if (
      f.type === "select" &&
      v !== "" &&
      !f.options.some((o) => o.value === v)
    )
      errors.push(`${f.label}: pilihan tidak valid`);
    if (f.type === "number" && v !== "" && !Number.isFinite(Number(v)))
      errors.push(`${f.label} harus angka`);
    if (typeof v === "string" && v.startsWith("-"))
      errors.push(`${f.label} tidak boleh diawali tanda "-"`);
  }
  return { values, errors };
}

function quoteArg(a) {
  if (a === "") return '""';
  return /[\s"'&|<>^;$`]/.test(a) ? `"${a.replace(/"/g, '\\"')}"` : a;
}

function displayCommand(args) {
  // show venv paths relative to the repo, the rest as typed
  return args
    .map((a, i) =>
      quoteArg(i === 0 && a.startsWith(ROOT) ? path.relative(ROOT, a) : a),
    )
    .join(" ");
}

// ---------------------------------------------------------------------------
// Jobs
// ---------------------------------------------------------------------------

const jobs = new Map();
let seq = 0;

function summary(job) {
  const { lines, listeners, proc, ...rest } = job;
  return { ...rest, lineCount: lines.length };
}

function emit(job, event) {
  const payload = `data: ${JSON.stringify(event)}\n\n`;
  for (const res of job.listeners) res.write(payload);
}

function pushLine(job, kind, text) {
  const line = { k: kind, s: text, t: Date.now() - job.started };
  job.lines.push(line);
  if (job.lines.length > MAX_LINES)
    job.lines.splice(0, job.lines.length - MAX_LINES);
  emit(job, { type: "line", ...line });
}

function finish(job, code) {
  if (job.status !== "running") return;
  job.code = code;
  job.ended = Date.now();
  job.status = job.stopped ? "stopped" : code === 0 ? "ok" : "fail";
  const took = seconds(job.ended - job.started);
  const name = `#${job.id} ${job.title}`;
  if (job.status === "ok") say("ok", name, `selesai · ${took}`);
  else if (job.status === "stopped") say("stop", name, `dihentikan · ${took}`);
  else say("fail", name, `gagal (kode ${code}) · ${took}`, [failReason(job)]);
  emit(job, { type: "end", job: summary(job) });
  for (const res of job.listeners) res.end();
  job.listeners.clear();
}

/** Arguments without the interpreter (and "-m module"): what was asked, not how it runs. */
function shortCommand(args) {
  let rest = args.slice(1);
  if (rest[0] === "-m") rest = rest.slice(2);
  return rest.length ? rest.map(quoteArg).join(" ") : displayCommand(args);
}

/** The line that best says why a job failed (last "Gagal"/"!!"/exception line, else last stderr). */
function failReason(job) {
  const text = (l) => l.s.trim();
  const lines = job.lines.filter((l) => text(l) && l.k !== "cmd");
  const hit = [...lines].reverse().find((l) => /^(gagal|!!|error|\w*(error|exception)\b)/i.test(text(l)))
    || [...lines].reverse().find((l) => l.k === "err")
    || lines.at(-1);
  return hit ? text(hit) : "";
}

function pipeLines(job, stream, kind) {
  const decoder = new StringDecoder("utf8");
  let buffer = "";
  const flush = (text) =>
    pushLine(job, kind, text.replace(ANSI, "").split("\r").pop());
  stream.on("data", (chunk) => {
    buffer += decoder.write(chunk);
    const parts = buffer.split(/\r?\n/);
    buffer = parts.pop();
    parts.forEach(flush);
  });
  stream.on("end", () => {
    buffer += decoder.end();
    if (buffer) flush(buffer);
  });
}

function pruneJobs() {
  const done = [...jobs.values()].filter((j) => j.status !== "running");
  while (jobs.size > MAX_JOBS && done.length) jobs.delete(done.shift().id);
}

function startJob(tool, values) {
  const args = buildArgs(tool, values);
  const [cmd, ...rest] = args;
  const cwd = path.join(ROOT, tool.cwd || ".");
  const job = {
    id: String(++seq),
    tool: tool.id,
    title: tool.title,
    link: tool.link || null,
    command: displayCommand(args),
    cwd: path.relative(ROOT, cwd) || ".",
    status: "running",
    code: null,
    started: Date.now(),
    ended: null,
    stopped: false,
    lines: [],
    listeners: new Set(),
    proc: null,
  };
  jobs.set(job.id, job);
  say("start", `#${job.id} ${job.title}`, "", [shortCommand(args)]);
  pruneJobs();
  pushLine(job, "cmd", `$ ${job.command}`);

  const env = {
    ...process.env,
    PYTHONUNBUFFERED: "1",
    PYTHONIOENCODING: "utf-8",
    PYTHONUTF8: "1",
    NO_COLOR: "1",
    TERM: "dumb",
    COLUMNS: "110",
  };
  const proc = spawn(cmd, rest, {
    cwd,
    env,
    windowsHide: true,
    detached: !IS_WIN,
    stdio: ["ignore", "pipe", "pipe"],
  });
  job.proc = proc;
  proc.on("error", (e) => {
    pushLine(
      job,
      "err",
      e.code === "ENOENT"
        ? `tidak ditemukan: ${cmd} (sudah terpasang?)`
        : `gagal menjalankan: ${e.message}`,
    );
    finish(job, -1);
  });
  pipeLines(job, proc.stdout, "out");
  pipeLines(job, proc.stderr, "err");
  proc.on("close", (code) => finish(job, code ?? -1));
  return job;
}

function stopJob(job) {
  if (job.status !== "running" || !job.proc?.pid) return;
  job.stopped = true;
  if (IS_WIN)
    spawn("taskkill", ["/pid", String(job.proc.pid), "/T", "/F"], {
      windowsHide: true,
    });
  else {
    try {
      process.kill(-job.proc.pid, "SIGTERM");
    } catch {
      job.proc.kill("SIGTERM");
    }
  }
}

// ---------------------------------------------------------------------------
// Folder browser
// ---------------------------------------------------------------------------

function shortcuts() {
  const home = os.homedir();
  const list = [{ name: "Home", path: home }];
  for (const sub of ["Desktop", "Documents", "Downloads", "Pictures"]) {
    const p = path.join(home, sub);
    if (fs.existsSync(p)) list.push({ name: sub, path: p });
  }
  if (IS_WIN) {
    for (const letter of "CDEFGHIJKLMNOPQRSTUVWXYZ") {
      const p = `${letter}:\\`;
      if (fs.existsSync(p)) list.push({ name: `${letter}:`, path: p });
    }
  } else list.push({ name: "/", path: "/" });
  return list;
}

function listDir(target) {
  if (!target)
    return { path: "", parent: null, dirs: [], shortcuts: shortcuts() };
  const abs = path.resolve(target);
  const entries = fs.readdirSync(abs, { withFileTypes: true });
  const dirs = entries
    .filter(
      (e) =>
        e.isDirectory() && !e.name.startsWith(".") && !e.name.startsWith("$"),
    )
    .map((e) => ({ name: e.name, path: path.join(abs, e.name) }))
    .sort((a, b) =>
      a.name.localeCompare(b.name, undefined, {
        sensitivity: "base",
        numeric: true,
      }),
    );
  const files = entries.filter((e) => e.isFile()).length;
  const parent = path.dirname(abs) === abs ? "" : path.dirname(abs);
  return { path: abs, parent, dirs, files, shortcuts: shortcuts() };
}

function reveal(target) {
  const opener = IS_WIN
    ? "explorer.exe"
    : process.platform === "darwin"
      ? "open"
      : "xdg-open";
  spawn(opener, [target], {
    detached: true,
    stdio: "ignore",
    windowsHide: false,
  }).unref();
}

// ---------------------------------------------------------------------------
// HTTP
// ---------------------------------------------------------------------------

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
};

function send(res, status, body, type = "application/json") {
  res.writeHead(status, { "Content-Type": type, "Cache-Control": "no-store" });
  res.end(type === "application/json" ? JSON.stringify(body) : body);
}

// Blocks DNS rebinding and cross-site requests from other pages in the browser.
function allowed(req) {
  const host = (req.headers.host || "").toLowerCase();
  const local = /^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(host);
  if (!local && !ALLOW_HOSTS.includes(host)) return false;
  if (req.method !== "GET") {
    // "Origin: null" (sandboxed pages) and junk are not URLs: refuse, never throw
    const origin = req.headers.origin;
    if (origin && (!URL.canParse(origin) || new URL(origin).host.toLowerCase() !== host)) return false;
    if (!(req.headers["content-type"] || "").startsWith("application/json"))
      return false;
  }
  return true;
}

// ---------------------------------------------------------------------------
// Login: one account from the environment (E2E_USER / E2E_PASSWORD).
// Without E2E_PASSWORD the web UI stays open, as before.
// ---------------------------------------------------------------------------

const AUTH_USER = process.env.E2E_USER || "admin";
const AUTH_PASSWORD = process.env.E2E_PASSWORD || "";
const AUTH_ON = AUTH_PASSWORD !== "";
const SESSION_MS = Number(process.env.E2E_SESSION_HOURS || 12) * 3_600_000;
const COOKIE = "e2e_session";
const sessions = new Map(); // token -> { user, expires }
const failures = new Map(); // ip -> { count, until }
const MAX_FAILURES = 5;
const LOCK_MS = 5 * 60_000;

// Comparing hashes keeps the comparison constant-time whatever the input length.
function same(a, b) {
  const h = (v) => crypto.createHash("sha256").update(String(v)).digest();
  return crypto.timingSafeEqual(h(a), h(b));
}

function cookies(req) {
  const out = {};
  for (const part of (req.headers.cookie || "").split(";")) {
    const i = part.indexOf("=");
    if (i > 0) out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim());
  }
  return out;
}

function session(req) {
  if (!AUTH_ON) return { user: null };
  const token = cookies(req)[COOKIE];
  const s = token && sessions.get(token);
  if (!s) return null;
  if (s.expires < Date.now()) {
    sessions.delete(token);
    return null;
  }
  return s;
}

function sessionCookie(token, maxAge) {
  return `${COOKIE}=${token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=${maxAge}`;
}

async function login(req, res) {
  const ip = req.socket.remoteAddress || "?";
  const f = failures.get(ip);
  if (f && f.until > Date.now()) {
    const wait = Math.ceil((f.until - Date.now()) / 60_000);
    return send(res, 429, { error: `Terlalu banyak percobaan. Coba lagi ${wait} menit lagi.` });
  }
  const body = await readJson(req);
  if (!AUTH_ON) return send(res, 200, { ok: true, auth: false });
  const userOk = same(String(body.user ?? "").trim(), AUTH_USER);
  const passOk = same(String(body.password ?? ""), AUTH_PASSWORD);
  if (!userOk || !passOk) {
    const count = (f && f.until && f.until <= Date.now() ? 0 : f?.count || 0) + 1; // lock over: start again
    failures.set(ip, { count, until: count >= MAX_FAILURES ? Date.now() + LOCK_MS : 0 });
    const left = MAX_FAILURES - count;
    return send(res, 401, {
      error: left > 0 ? `Nama pengguna atau kata sandi salah. Sisa ${left} percobaan.` : "Terlalu banyak percobaan. Coba lagi 5 menit lagi.",
    });
  }
  failures.delete(ip);
  for (const [t, s] of sessions) if (s.expires < Date.now()) sessions.delete(t);
  const token = crypto.randomBytes(32).toString("base64url");
  sessions.set(token, { user: AUTH_USER, expires: Date.now() + SESSION_MS });
  res.setHeader("Set-Cookie", sessionCookie(token, Math.floor(SESSION_MS / 1000)));
  send(res, 200, { ok: true, user: AUTH_USER });
}

function logout(req, res) {
  const token = cookies(req)[COOKIE];
  if (token) sessions.delete(token);
  res.setHeader("Set-Cookie", sessionCookie("", 0));
  send(res, 200, { ok: true });
}

// Pages and files anyone may load: the login page and what it needs.
function isPublic(pathname) {
  return pathname === "/login/" || pathname === "/login/index.html" || pathname.startsWith("/assets/") || pathname === "/favicon.ico";
}

function redirect(res, location) {
  res.writeHead(302, { Location: location, "Cache-Control": "no-store" });
  res.end();
}

function readJson(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on("data", (c) => {
      size += c.length;
      if (size > 1_000_000) {
        reject(Object.assign(new Error("body terlalu besar"), { status: 413 }));
        req.destroy();
      } else chunks.push(c);
    });
    req.on("end", () => {
      try {
        const body = chunks.length ? JSON.parse(Buffer.concat(chunks).toString("utf8")) : {};
        if (!body || typeof body !== "object") throw new Error("not an object");
        resolve(body);
      } catch {
        reject(Object.assign(new Error("JSON tidak valid"), { status: 400 }));
      }
    });
  });
}

function serveStatic(req, res, pathname) {
  let rel = decodeURIComponent(pathname);
  if (rel.endsWith("/")) rel += "index.html";
  const file = path.resolve(SITE, "." + rel);
  if (!file.startsWith(SITE)) return send(res, 403, "forbidden", "text/plain");
  let target = file;
  if (fs.existsSync(target) && fs.statSync(target).isDirectory())
    target = path.join(target, "index.html");
  if (!fs.existsSync(target)) {
    const notFound = path.join(SITE, "404.html");
    return fs.existsSync(notFound)
      ? send(res, 404, fs.readFileSync(notFound), TYPES[".html"])
      : send(res, 404, "not found", "text/plain");
  }
  send(
    res,
    200,
    fs.readFileSync(target),
    TYPES[path.extname(target)] || "application/octet-stream",
  );
}

function stream(req, res, job) {
  res.writeHead(200, {
    "Content-Type": "text/event-stream",
    "Cache-Control": "no-store",
    Connection: "keep-alive",
  });
  res.write(
    `data: ${JSON.stringify({ type: "start", job: summary(job), lines: job.lines })}\n\n`,
  );
  if (job.status !== "running") {
    res.write(
      `data: ${JSON.stringify({ type: "end", job: summary(job) })}\n\n`,
    );
    return res.end();
  }
  job.listeners.add(res);
  const ping = setInterval(() => res.write(": ping\n\n"), 20000);
  req.on("close", () => {
    clearInterval(ping);
    job.listeners.delete(res);
  });
}

async function api(req, res, url) {
  const parts = url.pathname.split("/").filter(Boolean); // ["api", ...]
  const tools = loadTools();

  if (req.method === "POST" && (parts[1] === "run" || parts[1] === "preview")) {
    const body = await readJson(req);
    const tool = tools.get(body.tool);
    if (!tool) return send(res, 404, { error: "alat tidak dikenal" });
    const { values, errors } = normalize(tool, body.values);
    const command = displayCommand(buildArgs(tool, values));
    if (parts[1] === "preview")
      return send(res, 200, { command, errors, cwd: tool.cwd || "." });
    if (errors.length)
      return send(res, 400, { error: errors.join("; "), errors });
    if (tool.platform && tool.platform !== process.platform)
      return send(res, 400, { error: `alat ini hanya untuk ${tool.platform}` });
    const busy = [...jobs.values()].find(
      (j) => j.tool === tool.id && j.status === "running",
    );
    if (busy)
      return send(res, 409, { error: "alat ini masih berjalan", id: busy.id });
    return send(res, 200, summary(startJob(tool, values)));
  }

  if (parts[1] === "health") {
    const running = [...jobs.values()].filter(
      (j) => j.status === "running",
    ).length;
    return send(res, 200, {
      ok: true,
      platform: process.platform,
      uptime: Math.round(process.uptime()),
      running,
    });
  }

  if (parts[1] === "jobs") {
    if (parts.length === 2)
      return send(res, 200, [...jobs.values()].reverse().map(summary));
    const job = jobs.get(parts[2]);
    if (!job) return send(res, 404, { error: "job tidak ada" });
    if (parts[3] === "stream") return stream(req, res, job);
    if (parts[3] === "stop" && req.method === "POST") {
      stopJob(job);
      return send(res, 200, summary(job));
    }
    return send(res, 200, { ...summary(job), lines: job.lines });
  }

  if (parts[1] === "fs") {
    try {
      return send(res, 200, listDir(url.searchParams.get("path") || ""));
    } catch (e) {
      return send(res, 400, {
        error: `tidak bisa membuka folder: ${e.code || e.message}`,
      });
    }
  }

  if (parts[1] === "reveal" && req.method === "POST") {
    const { path: target } = await readJson(req);
    if (!target || !fs.existsSync(target))
      return send(res, 404, { error: "folder tidak ada" });
    reveal(path.resolve(target));
    return send(res, 200, { ok: true });
  }

  send(res, 404, { error: "tidak ada" });
}

const server = http.createServer((req, res) => {
  // last line of defence: one bad request must never take the server (and running jobs) down
  handle(req, res).catch((e) => {
    say("error", `${req.method} ${req.url}`, e.message || String(e));
    if (!res.headersSent) send(res, 500, { error: "kesalahan server" });
    else res.end();
  });
});

async function handle(req, res) {
  if (!allowed(req)) return send(res, 403, { error: "ditolak" });
  let url;
  try {
    url = new URL(req.url, "http://localhost");
  } catch {
    return send(res, 400, { error: "URL tidak valid" });
  }
  try {
    const p = url.pathname;
    if (p === "/api/login" && req.method === "POST") return await login(req, res);
    if (p === "/api/logout" && req.method === "POST") return logout(req, res);
    const who = session(req);
    if (p === "/api/session") return send(res, 200, { auth: AUTH_ON, user: who?.user || null });
    if (!who && !isPublic(p)) {
      if (p.startsWith("/api/")) return send(res, 401, { error: "Sesi berakhir. Silakan masuk lagi.", login: true });
      return redirect(res, `/login/?next=${encodeURIComponent(p + url.search)}`);
    }
    if (who && AUTH_ON && (p === "/login/" || p === "/login/index.html")) return redirect(res, "/");
    if (p.startsWith("/api/")) return await api(req, res, url);
    if (req.method !== "GET")
      return send(res, 405, { error: "metode tidak didukung" });
    serveStatic(req, res, url.pathname);
  } catch (e) {
    if (e.status !== 400 && e.status !== 413)
      say("error", `${req.method} ${url.pathname}`, e.message || String(e),
        String(e.stack || "").split("\n").slice(1, 4).map((l) => l.trim()));
    if (!res.headersSent)
      send(res, e.status || 500, { error: e.message || "kesalahan server" });
  }
}

/** 11ty's console output in the same one-line style: build summaries, changed files, problems. */
function eleventyLog() {
  let built = 0, changed = [];
  const clean = (args) => args.join(" ").replace(ANSI, "").split("\n")
    .map((l) => l.replace(/^\[11ty\]\s?/, "")).filter((l) => l.trim());
  const handle = (level) => (...args) => {
    const lines = clean(args);
    const first = lines[0] || "";
    const wrote = first.match(/Wrote (\d+) files?.* in ([\d.]+) seconds/);
    if (wrote) {
      const detail = `${wrote[1]} file · ${Number(wrote[2]).toFixed(1)} dtk`;
      if (!built) say("info", "halaman siap", detail);
      else if (Date.now() - built > 3000 || changed.length) // 11ty may build twice at start
        say("reload", "halaman dibangun ulang", detail, changed.length ? [changed.join(", ")] : []);
      built = Date.now();
      changed = [];
    } else if (/^Watching/.test(first)) {
      // nothing to say
    } else if (/^File (changed|added|deleted)/i.test(first)) {
      changed.push(...first.replace(/^File \w+:\s*/i, "").split(/,\s*/).map((f) => f.replace(/^\.\//, "")));
    } else if (level === "error" || level === "warn") {
      say(level === "error" ? "error" : "warn", "11ty", first, lines.slice(1, 6));
    } else if (first) {
      say("info", "11ty", first);
    }
  };
  return { log: handle("log"), info: handle("info"), warn: handle("warn"), error: handle("error") };
}

async function build() {
  process.chdir(HERE);
  fs.rmSync(SITE, { recursive: true, force: true }); // no stale pages from removed tools
  const { Eleventy } = await import("@11ty/eleventy");
  const eleventy = new Eleventy("src", "_site", {
    quietMode: true,
    configPath: "eleventy.config.js",
  });
  eleventy.logger.overrideLogger(eleventyLog());
  await eleventy.init();
  if (DEV)
    await eleventy.watch(); // builds once, then again on every change
  else await eleventy.write();
}

await build();
server.listen(PORT, HOST, () => {
  const url = `http://${HOST === "0.0.0.0" ? "localhost" : HOST}:${PORT}`;
  say("ok", `e2e web ${c.bold(c.blue(url))}`, "", [
    DEV ? "dev · halaman & server dimuat ulang otomatis" : "",
    AUTH_ON ? `login aktif · pengguna ${AUTH_USER}` : "",
    "Ctrl+C untuk berhenti",
  ]);
  if (!AUTH_ON) say("warn", "login MATI", "isi E2E_PASSWORD di www/.env untuk mengunci UI");
});

function shutdown() {
  for (const job of jobs.values()) stopJob(job);
  process.exit(0);
}
process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
process.on("message", (m) => m === "shutdown" && shutdown()); // from the --dev supervisor
