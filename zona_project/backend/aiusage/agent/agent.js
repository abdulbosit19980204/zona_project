// StarGroup AI sarfi agenti (macOS, JXA: osascript -l JavaScript). Qo'shimcha dastur kerak emas.
// Claude Code loglaridan FAQAT token sonlarini o'qiydi va soatlik jami yuboradi. Suhbat matni, fayllar, tokenlar o'qilmaydi.
//   osascript -l JavaScript agent.js            — oddiy (launchd har 5 daqiqada)
//   osascript -l JavaScript agent.js statusline — Claude Code status satri (limits.raw -> limits.json, qisqa matn)
//   osascript -l JavaScript agent.js backfill   — oxirgi 30 kun
//   osascript -l JavaScript agent.js status     — holat
//   osascript -l JavaScript agent.js setup      — Claude Code telemetriyasini yoqish (o'rnatuvchi chaqiradi)
//   osascript -l JavaScript agent.js uninstall  — sozlamani olib tashlash (fayllarni o'rnatuvchi o'chiradi)
ObjC.import("Foundation");
const VERSION = "1.2.0";
const KEEP_DAYS = 31;
const SERVICE = "uz.stargroup.aiusage";
const app = Application.currentApplication();
app.includeStandardAdditions = true;
const fm = $.NSFileManager.defaultManager;
const HOME = ObjC.unwrap($.NSHomeDirectory());
const DIR = HOME + "/Library/Application Support/StarGroup/aiusage";
const CLAUDE = HOME + "/.claude";

function q(s) { return "'" + String(s).replace(/'/g, "'\\''") + "'"; }
function sh(cmd) { return app.doShellScript(cmd); }
function exists(p) { return fm.fileExistsAtPath(p); }
function readText(p) {
  if (!exists(p)) return null;
  const s = $.NSString.stringWithContentsOfFileEncodingError(p, $.NSUTF8StringEncoding, null);
  return s.isNil() ? null : ObjC.unwrap(s);
}
function writeText(p, text) { $(text).writeToFileAtomicallyEncodingError(p, true, $.NSUTF8StringEncoding, null); }
function readJson(p) { const t = readText(p); try { return t ? JSON.parse(t) : null; } catch (e) { return null; } }
function size(p) { const a = fm.attributesOfItemAtPathError(p, null); return a.isNil() ? 0 : Number(ObjC.unwrap(a.objectForKey("NSFileSize"))); }

function token() { return sh("security find-generic-password -s " + SERVICE + " -w"); }
function post(cfg, path, body) {
  const tmp = DIR + "/.req.json", hdr = DIR + "/.hdr";
  writeText(tmp, JSON.stringify(body));
  writeText(hdr, "Authorization: Bearer " + token() + "\nContent-Type: application/json\n");  // token buyruq qatorida ko'rinmaydi
  sh("chmod 600 " + q(hdr));
  try {
    const out = sh("curl -sS -m 60 -f -X POST -H @" + q(hdr) + " --data-binary @" + q(tmp) + " " + q(cfg.base + "/api/aiusage/" + path));
    return out ? JSON.parse(out) : {};
  } finally { sh("rm -f " + q(hdr) + " " + q(tmp)); }
}

function otelKeys() {
  return ["CLAUDE_CODE_ENABLE_TELEMETRY", "OTEL_METRICS_EXPORTER", "OTEL_LOGS_EXPORTER", "OTEL_EXPORTER_OTLP_PROTOCOL",
          "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT", "OTEL_RESOURCE_ATTRIBUTES", "OTEL_METRIC_EXPORT_INTERVAL"];
}

function setup(cfg) {
  sh("mkdir -p " + q(CLAUDE));
  const sp = CLAUDE + "/settings.json";
  let s = {};
  if (exists(sp)) { sh("cp " + q(sp) + " " + q(sp + ".bak-aiusage")); s = readJson(sp) || {}; }
  s.env = Object.assign({}, s.env || {}, {
    CLAUDE_CODE_ENABLE_TELEMETRY: "1", OTEL_METRICS_EXPORTER: "otlp", OTEL_LOGS_EXPORTER: "none",
    OTEL_EXPORTER_OTLP_PROTOCOL: "http/json", OTEL_EXPORTER_OTLP_METRICS_ENDPOINT: cfg.base + "/api/aiusage/otlp/v1/metrics",
    OTEL_RESOURCE_ATTRIBUTES: "device.id=" + cfg.device, OTEL_METRIC_EXPORT_INTERVAL: "60000",
  });
  s.otelHeadersHelper = "\"" + DIR + "/headers.sh\"";  // sarlavha Keychain'dan olinadi — token sozlamada ochiq turmaydi
  writeText(sp, JSON.stringify(s, null, 2));
  ensure();
  return "Claude Code telemetriyasi yoqildi";
}

// status satri: Claude Code JSON'idan faqat rate_limits (haftalik / 5 soatlik foiz) saqlanadi
function ensure() {
  writeText(DIR + "/status.sh", "#!/bin/bash\nD=\"$HOME/Library/Application Support/StarGroup/aiusage\"\ncat > \"$D/limits.raw\"\n/usr/bin/osascript -l JavaScript \"$D/agent.js\" statusline 2>/dev/null\n");
  sh("chmod 700 " + q(DIR + "/status.sh"));
  const sp = CLAUDE + "/settings.json";
  const s = readJson(sp);
  if (s && !s.statusLine) { s.statusLine = { type: "command", command: "/bin/bash \"" + DIR + "/status.sh\"" }; writeText(sp, JSON.stringify(s, null, 2)); }
  const plist = HOME + "/Library/LaunchAgents/uz.stargroup.aiusage.plist";
  const t = readText(plist);
  if (t && t.indexOf("<integer>900</integer>") >= 0) writeText(plist, t.replace("<integer>900</integer>", "<integer>300</integer>"));  // keyingi yuklashda 5 daqiqa
}

function statusline() {
  const raw = readJson(DIR + "/limits.raw");
  const r = raw && raw.rate_limits;
  if (!r) return "";
  writeText(DIR + "/limits.json", JSON.stringify({ rate_limits: r, captured_at: Math.floor(Date.now() / 1000) }));
  const p = [];
  if (r.seven_day) p.push("Hafta " + Math.round(r.seven_day.used_percentage) + "%");
  if (r.five_hour) p.push("5 soat " + Math.round(r.five_hour.used_percentage) + "%");
  return p.join(" | ");
}

function uninstall() {
  const sp = CLAUDE + "/settings.json";
  const s = readJson(sp);
  if (s) {
    if (s.env) otelKeys().forEach((k) => delete s.env[k]);
    if (String(s.otelHeadersHelper || "").indexOf("StarGroup") >= 0) delete s.otelHeadersHelper;
    if (s.statusLine && String(s.statusLine.command || "").indexOf("StarGroup") >= 0) delete s.statusLine;
    writeText(sp, JSON.stringify(s, null, 2));
  }
  return "Sozlama olib tashlandi";
}

const GENERIC = ["backend", "frontend", "src", "app", "web", "server", "client", "api", "packages", "services"];
function proj(cwd) {  // loyiha = ish papkasi nomi
  if (!cwd) return "";
  const p = String(cwd).replace(/\\/g, "/").replace(/\/+$/, "");
  if (/\/scratch|Claude-Data|\/tmp\/|\/private\/var\//i.test(p)) return "(vaqtinchalik)";
  if (p === HOME) return "(uy papkasi)";
  const segs = p.split("/").filter(Boolean);
  while (segs.length > 1 && (GENERIC.indexOf(segs[segs.length - 1].toLowerCase()) >= 0 || /^_.*wt/.test(segs[segs.length - 1]))) segs.pop();
  return (segs[segs.length - 1] || "").slice(0, 60);
}
function tool(j) {
  if (j.isSidechain || j.agentName) return "subagent";
  if (j.attributionSkill) return "skill:" + j.attributionSkill;
  if (j.attributionMcpServer) return "mcp:" + j.attributionMcpServer;
  if (j.attributionPlugin) return "plugin:" + j.attributionPlugin;
  return "chat";
}

function hourOf(ts) { const d = new Date(ts); d.setUTCMinutes(0, 0, 0); return d.toISOString().slice(0, 19) + "Z"; }

function scan(state, backfill) {
  const cutoff = new Date(Date.now() - KEEP_DAYS * 864e5);
  const changed = {};
  let list = "";
  try { list = exists(CLAUDE + "/projects") ? sh("find " + q(CLAUDE + "/projects") + " -name '*.jsonl' -type f") : ""; } catch (e) { list = ""; }
  const nl = $("\n").dataUsingEncoding($.NSUTF8StringEncoding);
  list.split("\r").join("\n").split("\n").filter(Boolean).forEach((p) => {
    const len = size(p);
    let pos = backfill ? 0 : Number(state.offsets[p] || 0);
    if (len < pos) pos = 0;
    if (len === pos) return;
    const fh = $.NSFileHandle.fileHandleForReadingAtPath(p);
    if (fh.isNil()) return;
    let chunk = 8 * 1024 * 1024;
    while (pos < len) {
      fh.seekToFileOffset(pos);
      const data = fh.readDataOfLength(Math.min(chunk, len - pos));
      const n = Number(data.length);
      if (!n) break;
      const r = data.rangeOfDataOptionsRange(nl, $.NSDataSearchBackwards, $.NSMakeRange(0, n));
      if (Number(r.location) > n || r.length === 0) {  // NSNotFound
        if (pos + n >= len) break;  // qator hali tugamagan
        chunk *= 2; continue;
      }
      const end = Number(r.location) + 1;
      const text = ObjC.unwrap($.NSString.alloc.initWithDataEncoding(data.subdataWithRange($.NSMakeRange(0, end)), $.NSUTF8StringEncoding)) || "";
      pos += end;
      text.split("\n").forEach((line) => {
        if (line.indexOf('"usage"') < 0 || line.indexOf('"assistant"') < 0) return;
        let j;
        try { j = JSON.parse(line); } catch (e) { return; }
        const m = j && j.type === "assistant" ? j.message : null;
        if (!m || !m.usage || !j.timestamp) return;
        if (String(m.model || "").indexOf("synthetic") >= 0) return;  // Claude Code ichki yozuvi
        const t = new Date(j.timestamp);
        if (t < cutoff) return;
        const u = m.usage, h = hourOf(j.timestamp);
        state.msgs[m.id + "|" + j.requestId] = [h, String(m.model || ""), u.input_tokens || 0, u.output_tokens || 0,
          u.cache_creation_input_tokens || 0, (u.cache_creation || {}).ephemeral_1h_input_tokens || 0, u.cache_read_input_tokens || 0, proj(j.cwd), tool(j)];
        changed[h] = 1;
      });
    }
    fh.closeFile();
    state.offsets[p] = pos;
  });
  const old = hourOf(cutoff.toISOString());
  Object.keys(state.msgs).forEach((k) => { if (state.msgs[k][0] < old) delete state.msgs[k]; });
  Object.keys(changed).forEach((h) => { state.pending[h] = 1; });
  if (backfill) Object.keys(state.msgs).forEach((k) => { state.pending[state.msgs[k][0]] = 1; });
}

function newer(a, b) {
  const x = String(a).split(".").map(Number), y = String(b).split(".").map(Number);
  for (let i = 0; i < 3; i++) { if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); }
  return false;
}

function account() {
  const cj = readJson(HOME + "/.claude.json");
  const oa = (cj && cj.oauthAccount) || {};
  return { email: oa.emailAddress || "", account_uuid: oa.accountUuid || "", organization_uuid: oa.organizationUuid || "", organization_name: oa.organizationName || "" };
}

function run(argv) {
  const mode = (argv && argv[0]) || "";
  const cfg = readJson(DIR + "/config.json");
  if (!cfg) return "Agent o'rnatilmagan: " + DIR + "/config.json yo'q";
  if (mode === "setup") return setup(cfg);
  if (mode === "statusline") return statusline();
  if (mode === "uninstall") return uninstall();
  const statePath = DIR + "/state.json";
  const state = readJson(statePath) || {};
  ["offsets", "msgs", "pending"].forEach((k) => { state[k] = state[k] || {}; });
  if (mode === "status") {
    return ["Server: " + cfg.base, "Qurilma: " + cfg.device, "Oxirgi yuborish: " + (state.last_sent || "—") + "  Xato: " + (state.last_error || "—"),
            "Kutayotgan soatlar: " + Object.keys(state.pending).length + "  Xabarlar: " + Object.keys(state.msgs).length].join("\n");
  }
  let backfill = mode === "backfill";
  if (state.setup !== VERSION) {  // yangi versiya: sozlash; yangilanishda o'tmish qayta o'qiladi (loyiha bo'laklari uchun)
    try { ensure(); } catch (e) { /* keyingi safar */ }
    if (state.setup) backfill = true;
    state.setup = VERSION;
  }
  scan(state, backfill);
  const acc = account(), agg = {}, sl = {};
  const add = (a, v) => { a.input += v[2]; a.output += v[3]; a.cache_write += v[4]; a.cache_write_1h += v[5]; a.cache_read += v[6]; a.requests += 1; };
  Object.keys(state.msgs).forEach((k) => {
    const v = state.msgs[k];
    if (!state.pending[v[0]]) return;
    const key = v[0] + "|" + v[1];
    add(agg[key] || (agg[key] = { hour: v[0], model: v[1], account: acc, input: 0, output: 0, cache_write: 0, cache_write_1h: 0, cache_read: 0, requests: 0 }), v);
    if (v.length >= 9) [["project", v[7]], ["tool", v[8]]].forEach(([dim, kk]) => {
      const sk = v[0] + "|" + dim + "|" + kk + "|" + v[1];
      add(sl[sk] || (sl[sk] = { hour: v[0], dim: dim, key: kk, model: v[1], input: 0, output: 0, cache_write: 0, cache_write_1h: 0, cache_read: 0, requests: 0 }), v);
    });
  });
  const rows = Object.keys(agg).sort().map((k) => agg[k]);
  const slices = Object.keys(sl).sort().map((k) => sl[k]);
  const week = hourOf(new Date(Date.now() - 7 * 864e5).toISOString());
  try {
    for (let i = 0; i < rows.length; i += 400) {
      const chunk = rows.slice(i, i + 400);
      post(cfg, "ingest/", { rows: chunk, backfill: chunk.some((r) => r.hour < week) });
    }
    for (let i = 0; i < slices.length; i += 800) {
      const chunk = slices.slice(i, i + 800);
      post(cfg, "ingest/", { slices: chunk, backfill: chunk.some((r) => r.hour < week) });
    }
    rows.forEach((r) => { delete state.pending[r.hour]; });
    const s = readJson(CLAUDE + "/settings.json");
    const lj = readJson(DIR + "/limits.json");
    const limits = lj && lj.rate_limits ? { five_hour: lj.rate_limits.five_hour, seven_day: lj.rate_limits.seven_day, captured_at: lj.captured_at } : null;
    const hb = post(cfg, "heartbeat/", { agent_version: VERSION, otel: !!(s && s.env && s.env.CLAUDE_CODE_ENABLE_TELEMETRY === "1"), rows: rows.length, account: acc,
      limits: limits, statusline: !!(s && s.statusLine && String(s.statusLine.command || "").indexOf("StarGroup") >= 0) });
    if (hb && hb.agent && newer(hb.agent, VERSION)) {  // o'zini yangilash
      try {
        const tmp = DIR + "/agent.new.js";
        sh("curl -fsSL -m 60 -o " + q(tmp) + " " + q(cfg.base + "/api/aiusage/agent.js"));
        if ((readText(tmp) || "").indexOf('const VERSION = "' + hb.agent + '"') >= 0) sh("mv -f " + q(tmp) + " " + q(DIR + "/agent.js"));
        else sh("rm -f " + q(tmp));
      } catch (e) { /* keyingi safar */ }
    }
    state.last_sent = new Date().toISOString(); state.last_error = "";
  } catch (e) {
    state.last_error = String(e).slice(0, 200);
  }
  writeText(statePath, JSON.stringify(state));
  return state.last_error ? "Xato: " + state.last_error + " — keyingi safar qayta yuboriladi" : "Yuborildi: " + rows.length + " qator";
}
