// e2e web: form handling, live output and run history. No framework, no build step.

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.error || `HTTP ${res.status}`), { data });
  return data;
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

const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

function ago(ts) {
  const s = Math.round((Date.now() - ts) / 1000);
  if (s < 60) return `${s} dtk lalu`;
  if (s < 3600) return `${Math.round(s / 60)} mnt lalu`;
  return new Date(ts).toLocaleString("id-ID", { hour: "2-digit", minute: "2-digit", day: "numeric", month: "short" });
}
function duration(job) {
  const s = ((job.ended || Date.now()) - job.started) / 1000;
  return s < 60 ? `${s.toFixed(1)} dtk` : `${Math.floor(s / 60)} mnt ${Math.round(s % 60)} dtk`;
}
const STATUS_TEXT = { running: "berjalan", ok: "selesai", fail: "gagal", stopped: "dihentikan" };

// ---------------------------------------------------------------------------
// Tool page
// ---------------------------------------------------------------------------

function setupTool(root) {
  const toolId = root.dataset.tool;
  const form = $("[data-form]", root);
  const fields = $$("[data-field]", form);
  const out = $("[data-console]", root);
  const meta = $("[data-meta]", root);
  const status = $("[data-status]", root);
  const runBtn = $("[data-run]", root);
  const stopBtn = $("[data-stop]", root);
  const linkBtn = $("[data-open-link]", root);
  const errorBox = $("[data-error]", root);
  const preview = $("[data-preview]", root);
  const storeKey = `e2e:${toolId}`;
  let source = null;
  let current = null;

  function values() {
    const v = {};
    for (const f of fields) {
      const name = f.dataset.field;
      const type = f.dataset.type;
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
      const name = f.dataset.field;
      if (!(name in saved)) continue;
      const type = f.dataset.type;
      if (type === "checkbox") $("input", f).checked = !!saved[name];
      else if (type === "multi") $$("input", f).forEach((i) => { i.checked = saved[name].includes(i.value); });
      else if (type !== "date") $("input, select", f).value = saved[name]; // dates start empty (= today)
    }
  }

  function refresh() {
    const v = values();
    for (const f of fields) {
      if (f.dataset.showIf) f.hidden = !test(f.dataset.showIf, v);
    }
    updatePreview(v);
  }

  const updatePreview = debounce(async (v) => {
    try {
      const r = await api("/api/preview", { tool: toolId, values: v });
      preview.textContent = `${r.cwd}> ${r.command}`;
    } catch { preview.textContent = "—"; }
  }, 150);

  function setRunning(running, job) {
    runBtn.disabled = running || runBtn.hasAttribute("data-unsupported");
    stopBtn.hidden = !running;
    if (linkBtn) linkBtn.hidden = !running;
    if (job) {
      status.dataset.state = job.status;
      status.textContent = STATUS_TEXT[job.status] + (job.status === "running" ? "" : ` · ${duration(job)}`);
    }
  }

  function appendLine(line) {
    const nearBottom = out.scrollHeight - out.scrollTop - out.clientHeight < 40;
    const span = document.createElement("span");
    if (line.k !== "out") span.className = line.k;
    span.textContent = line.s + "\n";
    out.appendChild(span);
    if (nearBottom) out.scrollTop = out.scrollHeight;
  }

  function attach(id) {
    if (source) source.close();
    source = new EventSource(`/api/jobs/${id}/stream`);
    source.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.type === "start") {
        current = msg.job;
        out.textContent = "";
        msg.lines.forEach(appendLine);
        out.scrollTop = out.scrollHeight;
        meta.textContent = `#${current.id} · ${new Date(current.started).toLocaleTimeString("id-ID")}`;
        setRunning(current.status === "running", current);
      } else if (msg.type === "line") {
        appendLine(msg);
      } else if (msg.type === "end") {
        current = msg.job;
        source.close();
        source = null;
        const ok = current.status === "ok";
        appendLine({ k: ok ? "end-ok" : "end-fail", s: `\n— ${STATUS_TEXT[current.status]} (kode ${current.code}) dalam ${duration(current)}` });
        setRunning(false, current);
        Runs.refresh();
      }
    };
    source.onerror = () => {
      if (source && source.readyState === EventSource.CLOSED) {
        status.dataset.state = "fail";
        status.textContent = "koneksi ke server terputus";
        setRunning(false);
      }
    };
  }

  form.addEventListener("input", refresh);
  form.addEventListener("change", refresh);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorBox.hidden = true;
    const v = values();
    try {
      runBtn.disabled = true;
      const job = await api("/api/run", { tool: toolId, values: v });
      localStorage.setItem(storeKey, JSON.stringify(v));
      history.replaceState(null, "", `?job=${job.id}`);
      attach(job.id);
      Runs.refresh();
    } catch (err) {
      errorBox.textContent = err.message;
      errorBox.hidden = false;
      if (err.data?.id) attach(err.data.id);
      else runBtn.disabled = false;
    }
  });

  stopBtn.addEventListener("click", async () => {
    if (!current) return;
    stopBtn.disabled = true;
    try { await api(`/api/jobs/${current.id}/stop`, {}); } finally { stopBtn.disabled = false; }
  });

  $("[data-copy]", root)?.addEventListener("click", async (e) => {
    const text = preview.textContent.replace(/^[^>]*>\s/, "");
    await navigator.clipboard.writeText(text).catch(() => {});
    e.target.textContent = "Tersalin";
    setTimeout(() => (e.target.textContent = "Salin"), 1200);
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

  for (const btn of $$("[data-browse]", form)) {
    btn.addEventListener("click", () => {
      const input = $("input", btn.closest(".field"));
      FolderBrowser.open(input.value, (picked) => { input.value = picked; refresh(); });
    });
  }

  if (runBtn.disabled) runBtn.setAttribute("data-unsupported", "");
  restore();
  refresh();

  // Show the requested run, else whatever is still running for this tool, else the latest one.
  (async () => {
    const wanted = new URLSearchParams(location.search).get("job");
    const jobs = await api("/api/jobs").catch(() => []);
    const mine = jobs.filter((j) => j.tool === toolId);
    const pick = mine.find((j) => j.id === wanted) || mine.find((j) => j.status === "running") || mine[0];
    if (pick) attach(pick.id);
  })();

  return { attach, toolId };
}

// ---------------------------------------------------------------------------
// History + running indicators (polled)
// ---------------------------------------------------------------------------

const Runs = {
  tool: null,
  async refresh() {
    const jobs = await api("/api/jobs").catch(() => null);
    if (!jobs) return;
    const running = new Set(jobs.filter((j) => j.status === "running").map((j) => j.tool));
    for (const el of $$("[data-tool-link]")) el.classList.toggle("running", running.has(el.dataset.toolLink));

    for (const list of $$("[data-runs]")) {
      const filter = list.dataset.filter;
      const items = jobs.filter((j) => !filter || j.tool === filter).slice(0, 12);
      if (!items.length) continue;
      list.innerHTML = "";
      for (const j of items) {
        const li = document.createElement("li");
        const link = document.createElement("a");
        link.href = `/t/${j.tool}/?job=${j.id}`;
        link.textContent = filter ? `#${j.id}` : j.title;
        if (this.tool && j.tool === this.tool.toolId) {
          link.addEventListener("click", (e) => {
            e.preventDefault();
            history.replaceState(null, "", `?job=${j.id}`);
            this.tool.attach(j.id);
          });
        }
        const badge = document.createElement("span");
        badge.className = `badge ${j.status}`;
        badge.textContent = STATUS_TEXT[j.status];
        const when = document.createElement("span");
        when.className = "when";
        when.textContent = `${duration(j)} · ${ago(j.started)}`;
        li.append(link, badge, when);
        list.appendChild(li);
      }
    }
  },
};

// ---------------------------------------------------------------------------
// Folder browser (server lists the folders; the browser cannot see real paths)
// ---------------------------------------------------------------------------

const FolderBrowser = {
  dialog: null,
  current: "",
  onPick: null,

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
    let data;
    try { data = await api(`/api/fs?path=${encodeURIComponent(target)}`); }
    catch (e) {
      if (target) return this.go(""); // path typed by hand does not exist: start from the shortcuts
      info.textContent = e.message;
      return;
    }
    this.current = data.path;
    this.parent = data.parent;
    $("[data-current]", this.dialog).textContent = data.path || "Pilih lokasi awal";
    $("[data-up]", this.dialog).disabled = data.parent === null;
    $("[data-choose]", this.dialog).disabled = !data.path;
    info.textContent = data.path ? `${data.dirs.length} folder, ${data.files} file` : "";

    const shortcuts = $("[data-shortcuts]", this.dialog);
    shortcuts.innerHTML = "";
    for (const s of data.shortcuts) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn ghost sm";
      b.textContent = s.name;
      b.addEventListener("click", () => this.go(s.path));
      shortcuts.appendChild(b);
    }

    list.innerHTML = "";
    for (const d of data.dirs) {
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = d.name;
      b.addEventListener("click", () => this.go(d.path));
      li.appendChild(b);
      list.appendChild(li);
    }
    if (data.path && !data.dirs.length) list.innerHTML = '<li class="muted" style="padding:10px">Tidak ada subfolder.</li>';
  },
};

// ---------------------------------------------------------------------------

document.addEventListener("DOMContentLoaded", () => {
  FolderBrowser.init();
  const root = $("[data-tool]");
  if (root) Runs.tool = setupTool(root);
  Runs.refresh();
  setInterval(() => Runs.refresh(), 3000);
});
