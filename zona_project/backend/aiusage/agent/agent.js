// StarGroup AI sarfi agenti (macOS, JXA: osascript -l JavaScript). Qo'shimcha dastur kerak emas.
// Claude Code loglaridan FAQAT token sonlarini o'qiydi va soatlik jami yuboradi. Suhbat matni, fayllar, tokenlar o'qilmaydi.
//   osascript -l JavaScript agent.js            — oddiy (launchd har 5 daqiqada)
//   osascript -l JavaScript agent.js statusline — Claude Code status satri (limits.raw -> limits.json, qisqa matn)
//   osascript -l JavaScript agent.js backfill   — oxirgi 30 kun
//   osascript -l JavaScript agent.js status     — holat
//   osascript -l JavaScript agent.js setup      — Claude Code telemetriyasini yoqish (o'rnatuvchi chaqiradi)
//   osascript -l JavaScript agent.js uninstall  — sozlamani olib tashlash (fayllarni o'rnatuvchi o'chiradi)
ObjC.import("Foundation");
const VERSION = "1.5.0";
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

// Claude desktop ilovasi (1.4.0): claude-code-sessions/<akkaunt uuid>/<tashkilot uuid>/local_*.json — desktop sessiyasining aniq akkaunti
// (cliSessionId = log fayli nomi); plan-usage-history.json — desktop yozadigan haqiqiy haftalik (sd) / 5 soatlik (fh) foiz. Faqat id va foiz.
function deskRoots() {
  const out = [];
  [HOME + "/Library/Application Support/Claude", HOME + "/Library/Application Support/Claude-Data"].forEach((r) => {
    if (!exists(r)) return;
    if (exists(r + "/claude-code-sessions") || exists(r + "/plan-usage-history.json")) out.push(r);
    ls(r).forEach((c) => { const p = r + "/" + c; if (isDir(p) && (exists(p + "/claude-code-sessions") || exists(p + "/plan-usage-history.json"))) out.push(p); });
  });
  return out;
}
function deskSessions(state, roots, acc) {
  if (!state.ds || Object.keys(state.ds).length > 5000) state.ds = {};
  const map = {}, orgAcct = {}, files = [];
  roots.forEach((r) => {
    const sb = r + "/claude-code-sessions";
    if (!exists(sb)) return;
    ls(sb).filter((a) => isDir(sb + "/" + a)).forEach((a) => {
      ls(sb + "/" + a).filter((o) => isDir(sb + "/" + a + "/" + o)).forEach((o) => {
        orgAcct[o] = o in orgAcct && orgAcct[o] !== a ? "" : a;
        if (!state.accts[a]) state.accts[a] = { email: "", account_uuid: a, organization_uuid: o, organization_name: "" };
        ls(sb + "/" + a + "/" + o).filter((f) => f.indexOf("local_") === 0 && f.slice(-5) === ".json").forEach((f) => {
          const fp = sb + "/" + a + "/" + o + "/" + f;
          files.push([fp, a]);
          let sid = state.ds[fp] || "";
          if (!sid) { const j = readJson(fp); sid = j && j.cliSessionId ? String(j.cliSessionId) : ""; if (sid) state.ds[fp] = sid; }
          if (sid) map[sid] = a;
        });
      });
    });
  });
  DESK.roots = roots; DESK.files = files;
  return { map: map, orgAcct: orgAcct };
}
// Claude desktop ilovasi (1.5.0): sessiyalar va ilova sozlamalari. local_*.json katta (~0.5 MB) — faqat o'zgargan fayl o'qiladi
// (desk-cache.json: fayl vaqti + qisqa yozuv), bir ishga tushishda ko'pi bilan 60 ta. Yuboriladi: sarlavha, model, effort, vaqtlar, turn soni,
// rejalashtirilgan vazifa nomi, xato (masalan limit), holat toifasi, connector / artifact / ilova nomlari. Yuborilmaydi: prompt, javob,
// xulosa matni, URL, fayl yo'li (faqat loyiha nomi), token (config.json dan faqat versiya va til).
const DESK = { roots: [], files: [] };
function mtime(p) {
  const a = fm.attributesOfItemAtPathError(p, null);
  if (a.isNil()) return 0;
  const d = a.objectForKey("NSFileModificationDate");
  return d.isNil() ? 0 : Math.round(Number(d.timeIntervalSince1970) * 1000);
}
const str = (v, n) => (typeof v === "string" ? v.slice(0, n) : "");
const cnt = (v) => (Array.isArray(v) ? v.length : 0);
function names(list, key, n, max) {
  const o = [];
  (Array.isArray(list) ? list : []).forEach((c) => { const s = c && typeof c[key] === "string" ? c[key].slice(0, n) : ""; if (s && o.length < max && o.indexOf(s) < 0) o.push(s); });
  return o;
}
function connUsed(j) {  // ishlatilgan connector'lar: chaqiruv soni (uuid -> nom remoteMcpServersConfig dan)
  const nm = {}, u = {};
  (Array.isArray(j.remoteMcpServersConfig) ? j.remoteMcpServersConfig : []).forEach((c) => { if (c && typeof c.uuid === "string" && typeof c.name === "string") nm[c.uuid] = c.name.slice(0, 60); });
  (Array.isArray(j.servedConnectorCalls) ? j.servedConnectorCalls : []).forEach((c) => { if (!c || !c.connectorCall) return; const k = nm[c.connectorCall.uuid] || "?"; u[k] = (u[k] || 0) + 1; });
  return Object.keys(u).slice(0, 10).map((k) => ({ name: k, calls: u[k] }));
}
function deskRec(j, acct) {
  const p = j.postTurnSummary || null, t = j.toolSurfaceSnapshot || {}, sp = j.spawnedFrom || null;
  return { id: str(j.sessionId, 64), cli: str(j.cliSessionId, 64), acct: acct, kind: str(j.recordKind, 20), title: str(j.title, 200), model: str(j.model, 60),
    effort: str(j.effort, 20), project: proj(j.cwd), created: Number(j.createdAt) || 0, last: Number(j.lastActivityAt) || 0, turns: Number(j.completedTurns) || 0,
    sched: str(j.scheduledTaskId, 80), archived: !!j.isArchived, mode: str(j.permissionMode, 30), error: str(j.error, 120), error_at: Number(j.errorAt) || 0,
    crashes: cnt(j.queryCrashes), status: p ? str(p.status_category, 30) : "", needs: !!(p && typeof p.needs_action === "string" && p.needs_action),
    chrome: j.chromeTabGroupId != null, remote: !!j.steeredByRemoteClient, spawned: !!sp, side: !!(sp && sp.sideSession),
    app: str(t.appVersion, 30), cli_ver: str(t.cliVersion, 30), conn_used: connUsed(j), artifacts: names(j.publishedArtifacts, "title", 100, 10),
    cu_apps: names(j.cuAllowedApps, "displayName", 60, 20) };
}
function desktop() {
  if (!DESK.roots.length) return null;
  const cachePath = DIR + "/desk-cache.json", cache = readJson(cachePath) || {}, since = Date.now() - 30 * 864e5, next = {}, recs = [], conn = [];
  let budget = 60;
  DESK.files.map((x) => [x[0], x[1], mtime(x[0])]).filter((x) => x[2] > since).sort((a, b) => b[2] - a[2]).forEach((x) => {
    const fp = x[0], c = cache[fp];
    if (c && c.m === x[2]) next[fp] = c;
    else if (budget > 0) { budget--; const j = readJson(fp); if (j && j.sessionId) next[fp] = { m: x[2], r: deskRec(j, x[1]), c: names(j.remoteMcpServersConfig, "name", 60, 40) }; }
    else if (c) next[fp] = c;  // o'zgargan, lekin navbati keyingi safar: eski yozuv turadi
    if (next[fp]) { recs.push(next[fp].r); if (recs.length <= 20) (next[fp].c || []).forEach((n) => { if (n && conn.indexOf(n) < 0) conn.push(n); }); }
  });
  try { writeText(cachePath, JSON.stringify(next)); } catch (e) { /* keyingi safar */ }
  const app = { version: "", first_launch: null, locale: "", prefs: {}, trusted_folders: 0, remote_control: 0, remote_spaces: 0, side_notes: 0,
                scheduled: [], artifact_apps: [], connectors: conn.sort() };
  const BOOL = ["ccRemoteControlDefaultEnabled", "ccdScheduledTasksEnabled", "coworkScheduledTasksEnabled", "coworkBrowserToolsEnabled", "coworkWebSearchEnabled", "coworkHipaaRestricted", "orgWorkAcrossAppsDisabled"];
  DESK.roots.forEach((r) => {
    const dc = readJson(r + "/config.json") || {};  // faqat versiya, til, birinchi ishga tushish (token keshi yuborilmaydi)
    if (dc.updaterLastSeenVersion) app.version = str(dc.updaterLastSeenVersion, 30);
    if (dc.first_launch_at) app.first_launch = Number(dc.first_launch_at) || null;
    if (dc.locale) app.locale = str(dc.locale, 20);
    const pr = (readJson(r + "/claude_desktop_config.json") || {}).preferences;
    if (pr) {
      BOOL.forEach((k) => { if (pr[k] != null) app.prefs[k] = !!pr[k]; });
      ["coworkPreferredBrowser", "sidebarMode"].forEach((k) => { if (typeof pr[k] === "string" && pr[k]) app.prefs[k] = pr[k].slice(0, 30); });
      app.trusted_folders = cnt(pr.localAgentModeTrustedFolders);
    }
    const rc = readJson(r + "/remote-control-state.json");
    if (rc && rc.identities) app.remote_control = Object.keys(rc.identities).length;
    ls(r).filter((f) => /^artifact-apps-installed-.*\.json$/.test(f)).forEach((f) => {
      const aa = readJson(r + "/" + f);
      ((aa && aa.apps) || []).forEach((x) => { const n = x && (typeof x.title === "string" ? x.title : x.name); if (typeof n === "string" && n) app.artifact_apps.push(n.slice(0, 80)); });
    });
    ls(r + "/side-session-notes").forEach((d) => { app.side_notes += ls(r + "/side-session-notes/" + d).filter((f) => /\.md$/.test(f)).length; });
    const lam = r + "/local-agent-mode-sessions";
    ls(lam).filter((a) => isDir(lam + "/" + a)).forEach((a) => ls(lam + "/" + a).filter((o) => isDir(lam + "/" + a + "/" + o)).forEach((o) => {
      const sj = readJson(lam + "/" + a + "/" + o + "/scheduled-tasks.json");
      ((sj && sj.scheduledTasks) || []).forEach((s) => {
        if (!s) return;
        app.scheduled.push({ name: str(typeof s.name === "string" ? s.name : typeof s.title === "string" ? s.title : s.id, 80),
                             schedule: typeof s.cron === "string" ? s.cron.slice(0, 60) : str(s.schedule, 60), enabled: s.enabled == null ? null : !!s.enabled });
      });
      const rs = readJson(lam + "/" + a + "/" + o + "/remote-session-spaces.json");
      if (rs) app.remote_spaces += cnt(rs.entries);
    }));
  });
  return { app: app, sessions: recs.sort((a, b) => b.last - a.last).slice(0, 300) };
}
// desktop ilovada hozir kirilgan akkaunt (config.json: lastKnownAccountUuid / lastActiveOrgUuid — faqat id'lar)
function deskAccount(state, roots, orgAcct) {
  for (const r of roots) {
    const c = readJson(r + "/config.json");
    if (c && c.lastKnownAccountUuid) {
      const a = { account_uuid: String(c.lastKnownAccountUuid), organization_uuid: String(c.lastActiveOrgUuid || "") };
      if (!state.accts[a.account_uuid]) state.accts[a.account_uuid] = { email: "", account_uuid: a.account_uuid, organization_uuid: a.organization_uuid, organization_name: "" };
      if (a.organization_uuid && !(a.organization_uuid in orgAcct)) orgAcct[a.organization_uuid] = a.account_uuid;
      return a;
    }
  }
  return {};
}
function planSamples(state, roots, orgAcct, acc) {
  state.plan_t = state.plan_t || {};
  const out = [], max = {};
  roots.forEach((r) => {
    const pf = r + "/plan-usage-history.json", pj = readJson(pf);
    if (!pj || !pj.samples) return;
    const last = Number(state.plan_t[pf] || 0);
    let m = last;
    pj.samples.forEach((x) => {
      const t = Number(x.t || 0);
      if (t <= last || !x.u) return;
      const org = String(x.org || "");
      out.push({ t: t, org: org, acct: orgAcct[org] || (org && org === acc.organization_uuid ? acc.account_uuid : ""), sd: x.u.sd, fh: x.u.fh });
      if (t > m) m = t;
    });
    max[pf] = m;
  });
  return { samples: out, max: max };
}

function hourOf(ts) { const d = new Date(ts); d.setUTCMinutes(0, 0, 0); return d.toISOString().slice(0, 19) + "Z"; }

function scan(state, backfill, accAt, chSess, dsess) {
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
        const key = m.id + "|" + j.requestId, prev = state.msgs[key];
        const sid = String(j.sessionId || "");
        // desktop sessiyasi — aniq akkaunti; aks holda shu vaqtda Claude Code'da kirilgan akkaunt (tarix bo'yicha)
        const au = sid && dsess && dsess[sid] ? dsess[sid] : prev && prev.length >= 10 && prev[9] ? prev[9] : accAt(t.toISOString().slice(0, 19) + "Z");
        state.msgs[key] = [h, String(m.model || ""), u.input_tokens || 0, u.output_tokens || 0,
          u.cache_creation_input_tokens || 0, (u.cache_creation || {}).ephemeral_1h_input_tokens || 0, u.cache_read_input_tokens || 0, proj(j.cwd), tool(j),
          au, sid, String(j.entrypoint || "")];
        changed[h] = 1;
        if (sid) chSess[sid] = 1;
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

function account(cj) {
  const oa = (cj && cj.oauthAccount) || {};
  return { email: oa.emailAddress || "", account_uuid: oa.accountUuid || "", organization_uuid: oa.organizationUuid || "", organization_name: oa.organizationName || "" };
}

// ------------------------------------------------------------------ Claude muhiti (faqat nomlar va qisqa tavsiflar; kalit, env, matn yo'q)
function ls(dir) { const a = fm.contentsOfDirectoryAtPathError(dir, null); return a.isNil() ? [] : ObjC.deepUnwrap(a).filter((x) => x[0] !== ".").sort(); }
function isDir(p) { const d = Ref(); return fm.fileExistsAtPathIsDirectory(p, d) && d[0]; }
function front(p) {
  const o = { name: "", description: "" };
  (readText(p) || "").split("\n").slice(0, 40).forEach((ln) => {
    let m = ln.match(/^name:\s*(.+)$/); if (m && !o.name) o.name = m[1].trim().replace(/^"|"$/g, "");
    m = ln.match(/^description:\s*(.+)$/); if (m && !o.description) o.description = m[1].trim().replace(/^"|"$/g, "").slice(0, 200);
  });
  return o;
}
function mdNames(dir) {
  if (!exists(dir)) return [];
  let out = "";
  try { out = sh("cd " + q(dir) + " && find . -name '*.md' -type f"); } catch (e) { return []; }
  return out.split("\r").join("\n").split("\n").filter(Boolean).map((x) => x.replace(/^\.\//, "").replace(/\.md$/, "")).sort().map((n) => ({ name: n }));
}
function usageCache(cj) {
  const c = cj && cj.cachedUsageUtilization, u = c && c.utilization;
  if (!u) return null;
  const bd = ((u.seven_day_breakdown || {}).rows || []).map((r) => ({ key: r.key, percent: r.percent, percent_of_limit: r.percent_of_limit }));
  return { account_uuid: c.accountUuid || "", fetched_at: c.fetchedAtMs, seven_day: u.seven_day ? { utilization: u.seven_day.utilization, resets_at: u.seven_day.resets_at } : null,
           five_hour: u.five_hour ? { utilization: u.five_hour.utilization, resets_at: u.five_hour.resets_at } : null, breakdown: bd };
}
function planInfo(cj) {
  const oa = cj && cj.oauthAccount;
  return oa ? { organization_type: oa.organizationType || "", rate_tier: oa.userRateLimitTier || oa.organizationRateLimitTier || "", seat_tier: oa.seatTier || "" } : null;
}
function inventory(cj, state) {
  const st = readJson(CLAUDE + "/settings.json") || {}, oa = (cj && cj.oauthAccount) || {}, inv = {};
  const live = []; let ver = "";
  const sdir = CLAUDE + "/sessions";
  const files = ls(sdir).filter((f) => /\.json$/.test(f)).map((f) => readJson(sdir + "/" + f)).filter((x) => x && x.sessionId);
  let alive = {};
  if (files.length) { try { sh("ps -o pid= -p " + files.map((x) => Number(x.pid) || 0).join(",")).split(/\s+/).filter(Boolean).forEach((p) => { alive[p] = 1; }); } catch (e) { alive = {}; } }
  files.forEach((x) => {
    if (String(x.version || "") > ver) ver = String(x.version);
    live.push({ session: x.sessionId, name: x.name || "", project: proj(x.cwd), entrypoint: x.entrypoint || "", kind: x.kind || "", version: x.version || "",
                status: x.status || "", started_at: x.startedAt || null, updated_at: x.updatedAt || null, alive: !!alive[String(x.pid)] });
  });
  inv.live = live.sort((a, b) => (a.session < b.session ? -1 : 1));
  inv.claude = { version: ver, first_start: String((cj && cj.firstStartTime) || ""), email: oa.emailAddress || "", organization: oa.organizationName || "",
    organization_type: oa.organizationType || "", role: oa.organizationRole || "", rate_tier: oa.organizationRateLimitTier || "", user_tier: oa.userRateLimitTier || "",
    seat_tier: oa.seatTier || "", billing: oa.billingType || "", extra_usage: !!oa.hasExtraUsageEnabled,
    accounts_seen: Object.keys(state.accts).map((k) => state.accts[k].email).sort() };
  const su = (cj && cj.skillUsage) || {}, sk = {};
  ls(CLAUDE + "/skills").forEach((d) => { if (!isDir(CLAUDE + "/skills/" + d)) return; const f = front(CLAUDE + "/skills/" + d + "/SKILL.md"); const n = f.name || d;
    sk[n] = { name: n, source: "user", description: f.description, uses: 0, last_used: null }; });
  Object.keys(su).sort().forEach((n) => { if (!sk[n]) sk[n] = { name: n, source: n.indexOf(":") >= 0 ? "plugin" : "other", description: "", uses: 0, last_used: null };
    sk[n].uses = su[n].usageCount || 0; sk[n].last_used = su[n].lastUsedAt || null; });
  inv.skills = Object.keys(sk).map((k) => sk[k]);
  const pu = (cj && cj.pluginUsage) || {}, ep = st.enabledPlugins || {};
  inv.plugins = Array.from(new Set(Object.keys(ep).concat(Object.keys(pu)))).sort().map((n) => ({ name: n, enabled: n in ep ? !!ep[n] : null,
    uses: pu[n] ? pu[n].usageCount || 0 : 0, last_used: pu[n] ? pu[n].lastUsedAt || null : null }));
  const mcp = [];
  const addMcp = (src, scope) => { Object.keys(src || {}).sort().forEach((n) => mcp.push({ name: n, type: src[n].type || (src[n].url ? "http" : "stdio"), scope: scope })); };
  if (cj) { addMcp(cj.mcpServers, "user"); Object.keys(cj.projects || {}).sort().forEach((p) => addMcp(cj.projects[p].mcpServers, "project:" + proj(p))); }
  addMcp(st.mcpServers, "settings");
  ((cj && cj.claudeAiMcpEverConnected) || []).slice().sort().forEach((n) => mcp.push({ name: String(n), type: "connector", scope: "claude.ai" }));
  inv.mcp = mcp;
  inv.agents = mdNames(CLAUDE + "/agents");
  inv.commands = mdNames(CLAUDE + "/commands");
  inv.scheduled = ls(CLAUDE + "/scheduled-tasks").filter((d) => isDir(CLAUDE + "/scheduled-tasks/" + d)).map((d) => { const f = front(CLAUDE + "/scheduled-tasks/" + d + "/SKILL.md"); return { name: f.name || d, description: f.description }; });
  inv.hooks = Object.keys(st.hooks || {}).sort().map((e) => ({ event: e, count: (st.hooks[e] || []).length }));
  inv.settings = { model: String(st.model || ""), output_style: String(st.outputStyle || ""), permission_mode: String((st.permissions || {}).defaultMode || ""),
    thinking: String(st.alwaysThinkingEnabled || ""), status_line: !!st.statusLine, telemetry: !!(st.env && st.env.CLAUDE_CODE_ENABLE_TELEMETRY === "1") };
  const pj = {};
  Object.keys((cj && cj.projects) || {}).sort().forEach((p) => { const n = proj(p); if (n && !pj[n]) pj[n] = { name: n, trusted: !!cj.projects[p].hasTrustDialogAccepted }; });
  inv.projects = Object.keys(pj).map((k) => pj[k]);
  const tk = { lists: 0, pending: 0, in_progress: 0, completed: 0 };
  ["todos", "tasks"].forEach((d) => { if (!exists(CLAUDE + "/" + d)) return; let out = "";
    try { out = sh("find " + q(CLAUDE + "/" + d) + " -name '*.json' -type f"); } catch (e) { return; }
    out.split("\r").join("\n").split("\n").filter(Boolean).forEach((f) => { const x = readJson(f); if (!x) return; tk.lists += 1;
      (Array.isArray(x) ? x : [x]).forEach((i) => { if (i && i.status in tk) tk[i.status] += 1; }); }); });
  inv.tasks = tk;
  let dk = null;
  try { dk = desktop(); state.desk_error = ""; } catch (e) { state.desk_error = String(e).slice(0, 200); }  // boshqa bo'limlar baribir yuboriladi
  if (dk) { inv.desktop = dk.app; inv.desktop_sessions = dk.sessions; }
  return inv;
}
function hash(str) {  // FNV-1a (2×32 bit) — faqat o'zgarishni aniqlash uchun
  let a = 0x811c9dc5, b = 0x01000193 ^ 0x5bd1e995;
  for (let i = 0; i < str.length; i++) { const c = str.charCodeAt(i); a = Math.imul(a ^ c, 16777619) >>> 0; b = Math.imul(b ^ c, 2246822519) >>> 0; }
  return ("0000000" + a.toString(16)).slice(-8) + ("0000000" + b.toString(16)).slice(-8);
}
function sendInventory(cfg, cj, state) {
  const inv = inventory(cj, state), hashes = {}, send = {};
  Object.keys(inv).forEach((n) => { hashes[n] = hash(JSON.stringify(inv[n])); if (state.inv[n] !== hashes[n]) send[n] = inv[n]; });
  const r = post(cfg, "inventory/", { sections: send, hashes: hashes });
  Object.keys(hashes).forEach((n) => { state.inv[n] = hashes[n]; });
  ((r && r.resend) || []).forEach((n) => { delete state.inv[n]; });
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
  ["offsets", "msgs", "pending", "accts", "inv"].forEach((k) => { state[k] = state[k] || {}; });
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
  // akkauntlar tarixi: har ishga tushishda hozirgi akkaunt yoziladi — almashtirib ishlatilganda har xabar o'z akkauntiga tushadi
  const cj = readJson(HOME + "/.claude.json");
  const acc = account(cj), cur = acc.account_uuid;
  state.tl = state.tl || [];
  if (cur) {
    state.accts[cur] = acc;
    if (!state.tl.length || state.tl[state.tl.length - 1][1] !== cur) state.tl.push([new Date().toISOString().slice(0, 19) + "Z", cur]);
    if (state.tl.length > 500) state.tl = state.tl.slice(-500);
  }
  const roots = deskRoots();
  const desk = deskSessions(state, roots, acc);
  const deskAcc = deskAccount(state, roots, desk.orgAcct);
  const accAt = (iso) => { let u = state.tl.length ? state.tl[0][1] : cur; for (const e of state.tl) { if (e[0] <= iso) u = e[1]; else break; } return u; };
  // o'z-o'zini tekshirish: avval qisqa heartbeat (loglarni o'qishdan oldin) — akkaunt darhol ko'rinadi, yangilanish keyingi bosqich xatosiga bog'liq emas
  let jsonl = 0, mb = 0;
  try { jsonl = Number(sh("find " + q(CLAUDE + "/projects") + " -name '*.jsonl' -type f 2>/dev/null | wc -l").trim()) || 0; } catch (e) { jsonl = -1; }
  try { mb = Math.round((Number(sh("du -sk " + q(CLAUDE + "/projects") + " 2>/dev/null | cut -f1").trim()) || 0) / 102.4) / 10; } catch (e) { mb = 0; }
  const diag = { stage: "start", os: "mac", claude_dir: !!exists(CLAUDE), claude_json: !!exists(HOME + "/.claude.json"), oauth: !!cur,
    config_dir: (() => { try { return !!ObjC.unwrap($.NSProcessInfo.processInfo.environment.objectForKey("CLAUDE_CONFIG_DIR")); } catch (e) { return false; } })(), jsonl: jsonl, mb: mb,
    prev_sent: state.last_sent || "", prev_error: state.last_error || "", error: "", scan_error: "", partial: false,
    desk: Object.keys(desk.map).length, desk_roots: roots.length };
  let updated = false;
  const updateSelf = (hb) => {
    if (updated || !hb || !hb.agent || !newer(hb.agent, VERSION)) return;
    updated = true;
    try {
      const tmp = DIR + "/agent.new.js";
      sh("curl -fsSL -m 60 -o " + q(tmp) + " " + q(cfg.base + "/api/aiusage/agent.js"));
      if ((readText(tmp) || "").indexOf('const VERSION = "' + hb.agent + '"') >= 0) sh("mv -f " + q(tmp) + " " + q(DIR + "/agent.js"));
      else sh("rm -f " + q(tmp));
    } catch (e) { /* keyingi safar */ }
  };
  try { updateSelf(post(cfg, "heartbeat/", { agent_version: VERSION, account: acc, diag: diag })); } catch (e) { diag.error = ("net: " + e).slice(0, 300); }
  try { return main(); } catch (e) {  // kutilmagan xato: sababi serverga yuboriladi, holat saqlanadi
    diag.stage = "crash"; diag.error = String(e && e.stack ? e + " | " + String(e.stack).slice(0, 200) : e).slice(0, 300);
    state.last_error = diag.error;
    try { writeText(statePath, JSON.stringify(state)); } catch (e2) { /* */ }
    try { post(cfg, "heartbeat/", { agent_version: VERSION, account: acc, diag: diag }); } catch (e2) { /* */ }
    return "Xato: " + diag.error;
  }
  function main() {
  const chSess = {};
  try { scan(state, backfill, accAt, chSess, desk.map); } catch (e) { diag.scan_error = String(e).slice(0, 300); }
  const agg = {}, sl = {};
  const add = (a, v) => { a.input += v[2]; a.output += v[3]; a.cache_write += v[4]; a.cache_write_1h += v[5]; a.cache_read += v[6]; a.requests += 1; };
  Object.keys(state.msgs).forEach((k) => {
    const v = state.msgs[k];
    if (!state.pending[v[0]]) return;
    const au = v.length >= 10 && v[9] ? v[9] : cur;
    const key = v[0] + "|" + v[1] + "|" + au;
    add(agg[key] || (agg[key] = { hour: v[0], model: v[1], account: (au && state.accts[au]) || acc, input: 0, output: 0, cache_write: 0, cache_write_1h: 0, cache_read: 0, requests: 0 }), v);
    if (v.length >= 9) [["project", v[7]], ["tool", v[8]]].forEach(([dim, kk]) => {
      const sk = v[0] + "|" + dim + "|" + kk + "|" + v[1];
      add(sl[sk] || (sl[sk] = { hour: v[0], dim: dim, key: kk, model: v[1], input: 0, output: 0, cache_write: 0, cache_write_1h: 0, cache_read: 0, requests: 0 }), v);
    });
  });
  const rows = Object.keys(agg).sort().map((k) => agg[k]);
  const slices = Object.keys(sl).sort().map((k) => sl[k]);
  const week = hourOf(new Date(Date.now() - 7 * 864e5).toISOString());
  // sessiyalar: shu safar o'zgarganlari to'liq jami bilan
  if (backfill) Object.keys(state.msgs).forEach((k) => { const v = state.msgs[k]; if (v.length >= 11 && v[10]) chSess[v[10]] = 1; });
  const ss = {};
  Object.keys(state.msgs).forEach((k) => {
    const v = state.msgs[k];
    if (v.length < 11 || !chSess[v[10]]) return;
    const x = ss[v[10]] || (ss[v[10]] = { id: v[10], project: v[7], entrypoint: v[11] || "", account: (v[9] && state.accts[v[9]]) || acc, first: v[0], last: v[0],
      requests: 0, input: 0, output: 0, cache_write: 0, cache_read: 0, models: {}, tools: {} });
    if (v[0] < x.first) x.first = v[0];
    if (v[0] > x.last) x.last = v[0];
    x.requests += 1; x.input += v[2]; x.output += v[3]; x.cache_write += v[4]; x.cache_read += v[6];
    const nt = v[2] + v[3] + v[4];
    x.models[v[1]] = (x.models[v[1]] || 0) + nt;
    x.tools[v[8]] = (x.tools[v[8]] || 0) + nt;
  });
  const sessions = Object.keys(ss).map((k) => ss[k]);
  try {
    // bo'laklar soat chegarasida — soat to'liq yuboriladi
    let chunk = [];
    rows.forEach((r, i) => {
      chunk.push(r);
      if (i === rows.length - 1 || (chunk.length >= 400 && rows[i + 1].hour !== r.hour)) {
        post(cfg, "ingest/", { rows: chunk, backfill: chunk.some((x) => x.hour < week), complete: true });
        chunk = [];
      }
    });
    for (let i = 0; i < sessions.length; i += 500) post(cfg, "ingest/", { sessions: sessions.slice(i, i + 500) });
    for (let i = 0; i < slices.length; i += 800) {
      const chunk = slices.slice(i, i + 800);
      post(cfg, "ingest/", { slices: chunk, backfill: chunk.some((r) => r.hour < week) });
    }
    rows.forEach((r) => { delete state.pending[r.hour]; });
    const s = readJson(CLAUDE + "/settings.json");
    const lj = readJson(DIR + "/limits.json");
    const limits = lj && lj.rate_limits ? { five_hour: lj.rate_limits.five_hour, seven_day: lj.rate_limits.seven_day, captured_at: lj.captured_at } : null;
    diag.stage = "done";
    const body = { agent_version: VERSION, diag: diag, otel: !!(s && s.env && s.env.CLAUDE_CODE_ENABLE_TELEMETRY === "1"), rows: rows.length, account: acc,
      limits: limits, usage_cache: usageCache(cj), plan_info: planInfo(cj), desktop_account: deskAcc, statusline: !!(s && s.statusLine && String(s.statusLine.command || "").indexOf("StarGroup") >= 0) };
    // 1.4.0: akkaunt almashish tarixi (o'zgarganda) va desktop ilovasining haqiqiy limit foizlari
    const tlKey = state.tl.length + "|" + (state.tl.length ? state.tl[state.tl.length - 1][0] : "") + "|" + Object.keys(state.accts).length;
    if (state.tl.length && state.tl_sent !== tlKey) { body.timeline = state.tl; body.accts = state.accts; }
    const ps = planSamples(state, roots, desk.orgAcct, acc);
    if (ps.samples.length) body.plan_samples = ps.samples;
    const hb = post(cfg, "heartbeat/", body);
    if (body.timeline) state.tl_sent = tlKey;
    Object.keys(ps.max).forEach((k) => { state.plan_t[k] = ps.max[k]; });
    try { sendInventory(cfg, cj, state); } catch (e) { state.inv_error = String(e).slice(0, 200); }
    updateSelf(hb);  // o'zini yangilash
    state.last_sent = new Date().toISOString(); state.last_error = "";
  } catch (e) {
    state.last_error = String(e).slice(0, 200);
  }
  writeText(statePath, JSON.stringify(state));
  return state.last_error ? "Xato: " + state.last_error + " — keyingi safar qayta yuboriladi" : "Yuborildi: " + rows.length + " qator";
  }
}
