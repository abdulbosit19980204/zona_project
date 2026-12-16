<#
  StarGroup AI sarfi agenti (Windows). Claude Code loglaridan FAQAT token sonlarini o'qiydi va soatlik jami yuboradi.
  Hech qachon o'qilmaydi va yuborilmaydi: suhbat matni, fayl mazmuni, .credentials.json, tokenlar.

  agent.ps1               - oddiy ishga tushish (Task Scheduler har 5 daqiqada)
  agent.ps1 -Backfill     - oxirgi 30 kunni qayta yuborish
  agent.ps1 -Status       - holat
  agent.ps1 -Uninstall    - vazifa, sozlama va fayllarni olib tashlash
#>
param([switch]$Backfill, [switch]$Status, [switch]$Uninstall, [switch]$DryRun,
      [string]$Dir = "$env:LOCALAPPDATA\StarGroup\aiusage", [string]$ClaudeDir = "")
if (-not $ClaudeDir) { $ClaudeDir = $(if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { "$env:USERPROFILE\.claude" }) }
$ErrorActionPreference = 'Stop'
$Version = '1.5.0'
$TaskName = 'StarGroup AI sarfi'
$KeepDays = 31

function Read-Json($path) {
  if (-not (Test-Path -LiteralPath $path)) { return $null }
  $text = [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)
  if ($PSVersionTable.PSVersion.Major -ge 6) { return $text | ConvertFrom-Json -AsHashtable }
  return $script:Ser.DeserializeObject($text)
}
function Write-Json($path, $obj) {
  $tmp = "$path.tmp"
  [IO.File]::WriteAllText($tmp, (ConvertTo-Json $obj -Depth 12 -Compress), (New-Object Text.UTF8Encoding($false)))
  Move-Item -LiteralPath $tmp -Destination $path -Force
}
if ($PSVersionTable.PSVersion.Major -lt 6) {
  Add-Type -AssemblyName System.Web.Extensions
  $script:Ser = New-Object Web.Script.Serialization.JavaScriptSerializer
  $script:Ser.MaxJsonLength = [int]::MaxValue
}
function Parse-Line($line) {
  try {
    if ($PSVersionTable.PSVersion.Major -ge 6) { return $line | ConvertFrom-Json -AsHashtable }
    return $script:Ser.DeserializeObject($line)
  } catch { return $null }
}
function N($v) { if ($null -eq $v) { return [long]0 } return [long]$v }
# 1.4.0: uzun yo'llar (> 260 belgi — Claude desktop ilovasi sessiyalari: projects\C--Users-…-Claude-Data-…-scratch-workspaces-…) —
# Windows PowerShell 5.1 ularni oddiy yo'l bilan ocholmaydi («Не удалось найти часть пути»); \\?\ prefiksi bilan ochiladi.
function Get-LongPath($p) { $p = "$p"; if ($p.StartsWith('\\?\')) { return $p }; if ($p.StartsWith('\\')) { return '\\?\UNC\' + $p.Substring(2) }; return '\\?\' + $p }
function Get-PlainPath($p) { $p = "$p"; if ($p.StartsWith('\\?\UNC\')) { return '\\' + $p.Substring(8) }; if ($p.StartsWith('\\?\')) { return $p.Substring(4) }; return $p }

$cfg = Read-Json "$Dir\config.json"
if (-not $cfg) { Write-Host "Agent o'rnatilmagan: $Dir\config.json yo'q"; exit 1 }
$Base = $cfg['base']

function Get-Token {
  $enc = [IO.File]::ReadAllText("$Dir\token.dat").Trim()
  $sec = ConvertTo-SecureString $enc  # DPAPI: faqat shu Windows foydalanuvchisi ochadi
  $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
  try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
}
function Post($path, $body) {
  $json = ConvertTo-Json $body -Depth 8 -Compress
  $bytes = [Text.Encoding]::UTF8.GetBytes($json)
  return Invoke-RestMethod -Uri "$Base/api/aiusage/$path" -Method Post -Body $bytes -ContentType 'application/json; charset=utf-8' `
    -Headers @{ Authorization = "Bearer $(Get-Token)" } -TimeoutSec 60 -UseBasicParsing
}

# ------------------------------------------------------------------ olib tashlash
if ($Uninstall) {
  try { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction Stop } catch {}
  $sp = "$ClaudeDir\settings.json"
  $s = Read-Json $sp
  if ($s) {
    if ($s['statusLine'] -and "$($s['statusLine']['command'])" -like "*StarGroup*") { $null = $s.Remove('statusLine') }
    if ($s['env']) { foreach ($k in @($cfg['otel_keys'])) { if ($k) { $null = $s['env'].Remove($k) } } }
    if ($s['otelHeadersHelper'] -and "$($s['otelHeadersHelper'])" -like "*StarGroup*") { $null = $s.Remove('otelHeadersHelper') }
    Write-Json $sp $s
  }
  Remove-Item -LiteralPath $Dir -Recurse -Force
  Write-Host "AI sarfi agenti olib tashlandi. Serverdagi qurilmani administrator bekor qiladi."
  exit 0
}

$statePath = "$Dir\state.json"
$state = Read-Json $statePath
if (-not $state) { $state = @{} }
foreach ($k in 'offsets', 'msgs', 'pending', 'accts', 'inv') { if (-not $state[$k]) { $state[$k] = @{} } }

if ($Status) {
  $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  Write-Host "Server:      $Base"
  Write-Host "Qurilma:     $($cfg['device'])"
  Write-Host "Vazifa:      $(if ($task) { $task.State } else { 'yo''q' })"
  Write-Host "Oxirgi yuborish: $($state['last_sent'])  Xato: $($state['last_error'])"
  Write-Host "Kutayotgan soatlar: $($state['pending'].Count)  Xabarlar: $($state['msgs'].Count)"
  exit 0
}

# ------------------------------------------------------------------ sozlash (yangi versiyada bir marta): status satri, 5 daqiqalik vazifa
# Status satri Claude Code beradigan JSON'dan faqat rate_limits (haftalik / 5 soatlik foiz) ni limits.json ga yozadi.
$statusPs = @'
$raw = [Console]::In.ReadToEnd()
try {
  $j = $raw | ConvertFrom-Json
  $r = $j.rate_limits
  if ($r) {
    $o = @{ rate_limits = $r; captured_at = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() } | ConvertTo-Json -Depth 5 -Compress
    [IO.File]::WriteAllText("$env:LOCALAPPDATA\StarGroup\aiusage\limits.json", $o)
    $p = @()
    if ($r.seven_day) { $p += "Hafta $([math]::Round($r.seven_day.used_percentage))%" }
    if ($r.five_hour) { $p += "5 soat $([math]::Round($r.five_hour.used_percentage))%" }
    $p -join ' | '
  }
} catch {}
'@
function Ensure-Setup {
  [IO.File]::WriteAllText("$Dir\status.ps1", $statusPs, (New-Object Text.UTF8Encoding($true)))
  $sp = "$ClaudeDir\settings.json"
  $s = Read-Json $sp
  if ($s -and -not $s['statusLine']) {
    $s['statusLine'] = @{ type = 'command'; command = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Dir\status.ps1`"" }
    Write-Json $sp $s
  }
  try {
    $action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "`"$Dir\run.vbs`""
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration (New-TimeSpan -Days 3650)
    $set = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) { Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $set -Force | Out-Null }
  } catch {}
}
if ($state['setup'] -ne $Version) {
  try { Ensure-Setup } catch {}
  if ($state['setup']) { $Backfill = [switch]$true }  # yangilanish: loyiha/vosita bo'laklari uchun o'tmish qayta o'qiladi
  $state['setup'] = $Version
}

# ------------------------------------------------------------------ akkaunt (faqat identifikatorlar)
$account = @{}
$cj = Read-Json "$env:USERPROFILE\.claude.json"
if ($cj -and $cj['oauthAccount']) {
  $oa = $cj['oauthAccount']
  $account = @{ email = "$($oa['emailAddress'])"; account_uuid = "$($oa['accountUuid'])"; organization_uuid = "$($oa['organizationUuid'])"; organization_name = "$($oa['organizationName'])" }
}
# akkauntlar tarixi: har ishga tushishda (5 daqiqa) hozirgi akkaunt yoziladi — almashtirib ishlatilganda har xabar o'z akkauntiga tushadi
$curUuid = "$($account['account_uuid'])"
if (-not $state['tl']) { $state['tl'] = @() }
$tl = @($state['tl'])
if ($curUuid) {
  $state['accts'][$curUuid] = $account
  if (-not $tl.Count -or "$($tl[-1][1])" -ne $curUuid) { $tl += ,@((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'), $curUuid) }
  if ($tl.Count -gt 500) { $tl = @($tl[-500..-1]) }
  $state['tl'] = $tl
}
function AccAt($iso) {
  $u = $curUuid
  if ($tl.Count) { $u = "$($tl[0][1])" }
  foreach ($e in $tl) { if ("$($e[0])" -le $iso) { $u = "$($e[1])" } else { break } }
  return $u
}

# loyiha = ish papkasi nomi (backend/frontend/src kabi umumiy oxirlar tashlanadi); vosita = skill / MCP / subagent / oddiy suhbat
$generic = @('backend', 'frontend', 'src', 'app', 'web', 'server', 'client', 'api', 'packages', 'services')
$homeDir = "$env:USERPROFILE".Replace('\', '/').TrimEnd('/').ToLower()
function Proj($cwd) {
  if (-not $cwd) { return '' }
  $p = "$cwd".Replace('\', '/').TrimEnd('/')
  if ($p -match '(?i)/scratch|Claude-Data|/Temp/|/tmp/') { return '(vaqtinchalik)' }
  if ($p.ToLower() -eq $homeDir) { return '(uy papkasi)' }
  $segs = @($p.Split('/') | Where-Object { $_ -and $_ -notmatch ':$' })
  while ($segs.Count -gt 1 -and (($generic -contains $segs[-1].ToLower()) -or $segs[-1] -match '^_.*wt')) { $segs = @($segs[0..($segs.Count - 2)]) }
  if (-not $segs.Count) { return '' }
  $n = $segs[-1]; if ($n.Length -gt 60) { $n = $n.Substring(0, 60) }
  return $n
}
function Tool($j) {
  if ($j['isSidechain'] -or $j['agentName']) { return 'subagent' }
  if ($j['attributionSkill']) { return "skill:$($j['attributionSkill'])" }
  if ($j['attributionMcpServer']) { return "mcp:$($j['attributionMcpServer'])" }
  if ($j['attributionPlugin']) { return "plugin:$($j['attributionPlugin'])" }
  return 'chat'
}

# ------------------------------------------------------------------ loglarni o'qish (faqat yangi qismi)
$cutoff = (Get-Date).ToUniversalTime().AddDays(-$KeepDays)
$changed = @{}
$chSess = @{}
$files = @()
if (Test-Path -LiteralPath "$ClaudeDir\projects") {
  try { $files = @([IO.Directory]::EnumerateFiles((Get-LongPath "$ClaudeDir\projects"), '*.jsonl', [IO.SearchOption]::AllDirectories) | ForEach-Object { New-Object IO.FileInfo($_) }) }
  catch { $files = @(Get-ChildItem -LiteralPath "$ClaudeDir\projects" -Recurse -Filter *.jsonl -File -ErrorAction SilentlyContinue) }
}
$longN = @($files | Where-Object { (Get-PlainPath $_.FullName).Length -ge 260 }).Count

# ------------------------------------------------------------------ Claude desktop ilovasi (1.4.0): sessiya -> akkaunt, haqiqiy limit tarixi
# claude-code-sessions\<akkaunt uuid>\<tashkilot uuid>\local_*.json (cliSessionId = log fayli nomi) — desktop'dagi har sessiya qaysi
# akkauntda ishlatilgani aniq; plan-usage-history.json — desktop o'zi yozadigan haftalik (sd) / 5 soatlik (fh) foiz. Faqat id va foiz o'qiladi.
$deskRoots = @()
foreach ($r in @("$env:LOCALAPPDATA\Claude-Data", "$env:APPDATA\Claude")) {
  if (-not (Test-Path -LiteralPath $r)) { continue }
  if ((Test-Path -LiteralPath "$r\claude-code-sessions") -or (Test-Path -LiteralPath "$r\plan-usage-history.json")) { $deskRoots += $r }
  foreach ($c in @(Get-ChildItem -LiteralPath $r -Directory -ErrorAction SilentlyContinue)) {
    if ((Test-Path -LiteralPath "$($c.FullName)\claude-code-sessions") -or (Test-Path -LiteralPath "$($c.FullName)\plan-usage-history.json")) { $deskRoots += $c.FullName }
  }
}
if (-not $state['ds'] -or $state['ds'].Count -gt 5000) { $state['ds'] = @{} }
$dsess = @{}; $orgAcct = @{}; $deskFiles = New-Object Collections.ArrayList
foreach ($r in $deskRoots) {
  $sb = "$r\claude-code-sessions"
  if (-not (Test-Path -LiteralPath $sb)) { continue }
  foreach ($a in @(Get-ChildItem -LiteralPath $sb -Directory -ErrorAction SilentlyContinue)) {
    foreach ($o in @(Get-ChildItem -LiteralPath $a.FullName -Directory -ErrorAction SilentlyContinue)) {
      if ($orgAcct.ContainsKey($o.Name) -and $orgAcct[$o.Name] -ne $a.Name) { $orgAcct[$o.Name] = '' } else { $orgAcct[$o.Name] = $a.Name }
      if (-not $state['accts'][$a.Name]) { $state['accts'][$a.Name] = @{ email = ''; account_uuid = $a.Name; organization_uuid = $o.Name; organization_name = '' } }
      foreach ($sf in @(Get-ChildItem -LiteralPath $o.FullName -Filter 'local_*.json' -File -ErrorAction SilentlyContinue)) {
        $null = $deskFiles.Add(@($sf, $a.Name, $o.Name))
        $sid = "$($state['ds'][$sf.FullName])"
        if (-not $sid) {
          try { $sj = Read-Json $sf.FullName; $sid = "$($sj['cliSessionId'])" } catch { $sid = '' }
          if ($sid) { $state['ds'][$sf.FullName] = $sid }
        }
        if ($sid) { $dsess[$sid] = $a.Name }
      }
    }
  }
}
# desktop ilovada hozir kirilgan akkaunt (config.json: lastKnownAccountUuid / lastActiveOrgUuid — faqat id'lar; email va token yo'q):
# Claude Code'ga kirilmagan, faqat desktop ishlatiladigan kompyuterda ham qurilmaning akkaunti ma'lum bo'ladi
$deskAcc = @{}
foreach ($r in $deskRoots) {
  $dc = Read-Json "$r\config.json"
  if ($dc -and $dc['lastKnownAccountUuid']) {
    $deskAcc = @{ account_uuid = "$($dc['lastKnownAccountUuid'])"; organization_uuid = "$($dc['lastActiveOrgUuid'])" }
    if (-not $state['accts'][$deskAcc.account_uuid]) { $state['accts'][$deskAcc.account_uuid] = @{ email = ''; account_uuid = $deskAcc.account_uuid; organization_uuid = $deskAcc.organization_uuid; organization_name = '' } }
    if ($deskAcc.organization_uuid -and -not $orgAcct.ContainsKey($deskAcc.organization_uuid)) { $orgAcct[$deskAcc.organization_uuid] = $deskAcc.account_uuid }
    break
  }
}
$script:PlanMax = @{}
function PlanSamples {
  $out = New-Object Collections.ArrayList
  if (-not $state['plan_t']) { $state['plan_t'] = @{} }
  foreach ($r in $deskRoots) {
    $pf = "$r\plan-usage-history.json"
    if (-not (Test-Path -LiteralPath $pf)) { continue }
    $pj = Read-Json $pf
    if (-not $pj -or -not $pj['samples']) { continue }
    $last = [long](N $state['plan_t'][$pf]); $max = $last
    foreach ($x in @($pj['samples'])) {
      $t = [long](N $x['t'])
      if ($t -le $last -or -not $x['u']) { continue }
      $org = "$($x['org'])"
      $acct = if ($orgAcct[$org]) { $orgAcct[$org] } elseif ($org -and $org -eq "$($account['organization_uuid'])") { $curUuid } else { '' }
      $null = $out.Add(@{ t = $t; org = $org; acct = $acct; sd = $x['u']['sd']; fh = $x['u']['fh'] })
      if ($t -gt $max) { $max = $t }
    }
    $script:PlanMax[$pf] = $max
  }
  return @($out)
}

# ------------------------------------------------------------------ o'z-o'zini tekshirish: avval qisqa heartbeat (loglarni o'qishdan oldin)
# Shu sabab akkaunt va holat darhol ko'rinadi, yangi versiya esa keyingi bosqichlarda xato bo'lsa ham o'rnatiladi.
$diag = [ordered]@{ stage = 'start'; ps = "$($PSVersionTable.PSVersion)"; culture = "$([Globalization.CultureInfo]::CurrentCulture.Name)";
  claude_dir = [bool](Test-Path -LiteralPath $ClaudeDir); claude_json = [bool](Test-Path -LiteralPath "$env:USERPROFILE\.claude.json"); oauth = [bool]$curUuid;
  long = $longN; desk = $dsess.Count; desk_roots = $deskRoots.Count;
  config_dir = [bool]$env:CLAUDE_CONFIG_DIR; jsonl = $files.Count; mb = [Math]::Round((($files | Measure-Object -Property Length -Sum).Sum) / 1MB, 1);
  prev_sent = "$($state['last_sent'])"; prev_error = "$($state['last_error'])"; error = ''; scan_error = ''; partial = $false }
$script:Updated = $false
function Update-Self($hb) {
  if ($script:Updated -or -not $hb -or -not $hb.agent -or -not ([version]$hb.agent -gt [version]$Version)) { return }
  $script:Updated = $true
  try {
    $tmp = "$Dir\agent.new.ps1"
    Invoke-WebRequest -Uri "$Base/api/aiusage/agent.ps1" -OutFile $tmp -UseBasicParsing -TimeoutSec 60
    if ((Get-Content -LiteralPath $tmp -Raw) -match "Version = '$([regex]::Escape($hb.agent))'") { Move-Item -LiteralPath $tmp -Destination "$Dir\agent.ps1" -Force }
    else { Remove-Item -LiteralPath $tmp -Force }
  } catch {}
}
if (-not $DryRun) {
  try { Update-Self (Post 'heartbeat/' @{ agent_version = $Version; account = $account; diag = $diag }) } catch { $diag.error = "net: $($_.Exception.Message)" }
}
# kutilmagan xato: sababi serverga yuboriladi va holat saqlanadi (keyingi safar shu joydan davom etadi)
trap {
  if (-not $diag) { $diag = [ordered]@{} }
  $diag.stage = 'crash'
  $diag.error = ("$($_.Exception.Message) @$($_.InvocationInfo.ScriptLineNumber)").Substring(0, [Math]::Min(300, ("$($_.Exception.Message) @$($_.InvocationInfo.ScriptLineNumber)").Length))
  try { $state['last_error'] = $diag.error; Write-Json $statePath $state } catch {}
  if (-not $DryRun) { try { $null = Post 'heartbeat/' @{ agent_version = $Version; account = $account; diag = $diag } } catch {} }
  Write-Host "Xato: $($diag.error)"
  exit 3
}

$nl = [byte]10
$deadline = (Get-Date).AddMinutes(10)  # katta loglar: har safar 10 daqiqagacha o'qiladi, qolgani keyingi safar (o'qilgan joy saqlanadi)
foreach ($f in $files) {
  if ((Get-Date) -gt $deadline) { $diag.partial = $true; break }
  try {
  $fk = Get-PlainPath $f.FullName
  $pos = [long](N $state['offsets'][$fk])
  if ($Backfill -or $f.Length -lt $pos) { $pos = 0 }
  if ($f.Length -eq $pos) { continue }
  if ($f.LastWriteTimeUtc -lt $cutoff) { $state['offsets'][$fk] = $f.Length; continue }
  $fs = [IO.File]::Open((Get-LongPath $f.FullName), 'Open', 'Read', 'ReadWrite')
  try {
    $null = $fs.Seek($pos, 'Begin')
    $size = 8MB
    while ($pos -lt $f.Length) {
      $buf = New-Object byte[] ([Math]::Min($size, $f.Length - $pos))
      $n = $fs.Read($buf, 0, $buf.Length)
      if ($n -le 0) { break }
      $last = [Array]::LastIndexOf($buf, $nl, $n - 1)
      if ($last -lt 0) {
        if ($n -lt $buf.Length -or $pos + $n -ge $f.Length) { break }  # qator hali tugamagan
        $size *= 2; $null = $fs.Seek($pos, 'Begin'); continue
      }
      $text = [Text.Encoding]::UTF8.GetString($buf, 0, $last + 1)
      $pos += $last + 1
      $null = $fs.Seek($pos, 'Begin')
      foreach ($line in $text.Split("`n")) {
        if (-not $line.Contains('"usage"') -or -not $line.Contains('"assistant"')) { continue }
        $j = Parse-Line $line
        if (-not $j -or $j['type'] -ne 'assistant') { continue }
        $m = $j['message']
        if (-not $m -or -not $m['usage'] -or -not $j['timestamp']) { continue }
        if ("$($m['model'])" -like '*synthetic*') { continue }  # Claude Code ichki yozuvi, API so'rovi emas
        $u = $m['usage']
        $t = [DateTime]::Parse($j['timestamp']).ToUniversalTime()
        if ($t -lt $cutoff) { continue }
        $h = $t.ToString('yyyy-MM-ddTHH:00:00Z')
        $w1 = 0
        if ($u['cache_creation']) { $w1 = N $u['cache_creation']['ephemeral_1h_input_tokens'] }
        $key = "$($m['id'])|$($j['requestId'])"
        # takror qatorlar: oxirgi nusxa to'liq - ustidan yoziladi
        $prev = $state['msgs'][$key]
        $sid = "$($j['sessionId'])"
        # desktop sessiyasi — aniq akkaunti (papka nomi); aks holda shu vaqtda Claude Code'da kirilgan akkaunt (tarix bo'yicha)
        $au = if ($sid -and $dsess[$sid]) { "$($dsess[$sid])" } elseif ($prev -and $prev.Count -ge 10 -and $prev[9]) { "$($prev[9])" } else { AccAt ($t.ToString('yyyy-MM-ddTHH:mm:ssZ')) }
        $state['msgs'][$key] = @($h, "$($m['model'])", (N $u['input_tokens']), (N $u['output_tokens']), (N $u['cache_creation_input_tokens']), $w1, (N $u['cache_read_input_tokens']), (Proj $j['cwd']), (Tool $j), $au, $sid, "$($j['entrypoint'])")
        $changed[$h] = 1
        if ($sid) { $chSess[$sid] = 1 }
      }
    }
  } finally { $fs.Close() }
  $state['offsets'][$fk] = $pos
  } catch { $diag.scan_error = ("$($f.Name): $($_.Exception.Message) @$($_.InvocationInfo.ScriptLineNumber)").Substring(0, [Math]::Min(300, ("$($f.Name): $($_.Exception.Message) @$($_.InvocationInfo.ScriptLineNumber)").Length)) }
}

# eski xabarlar xotiradan chiqariladi
$old = $cutoff.ToString('yyyy-MM-ddTHH:00:00Z')
foreach ($k in @($state['msgs'].Keys)) { if ("$($state['msgs'][$k][0])" -lt $old) { $null = $state['msgs'].Remove($k) } }
foreach ($h in $changed.Keys) { $state['pending'][$h] = 1 }
if ($Backfill) { foreach ($k in $state['msgs'].Keys) { $state['pending']["$($state['msgs'][$k][0])"] = 1 } }

# ------------------------------------------------------------------ Claude muhiti (faqat nomlar va qisqa tavsiflar; kalit, env, matn yo'q)
function Front($path) {
  $o = [ordered]@{ name = ''; description = '' }
  try {
    foreach ($ln in [IO.File]::ReadLines($path)) {
      if ($ln -match '^name:\s*(.+)$') { $o.name = $Matches[1].Trim().Trim('"') }
      elseif ($ln -match '^description:\s*(.+)$') { $d = $Matches[1].Trim().Trim('"'); if ($d.Length -gt 200) { $d = $d.Substring(0, 200) }; $o.description = $d }
      if ($o.name -and $o.description) { break }
    }
  } catch {}
  return $o
}
function MdNames($dir) {
  if (-not (Test-Path -LiteralPath $dir)) { return @() }
  return @(Get-ChildItem -LiteralPath $dir -Recurse -Filter *.md -File -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName.Substring($dir.Length + 1).Replace('\', '/') -replace '\.md$', '' } | Sort-Object)
}
function UsageCache {
  if (-not $cj -or -not $cj['cachedUsageUtilization']) { return $null }
  $c = $cj['cachedUsageUtilization']; $u = $c['utilization']
  if (-not $u) { return $null }
  $bd = @()
  if ($u['seven_day_breakdown'] -and $u['seven_day_breakdown']['rows']) { foreach ($r in $u['seven_day_breakdown']['rows']) { $bd += [ordered]@{ key = $r['key']; percent = $r['percent']; percent_of_limit = $r['percent_of_limit'] } } }
  $f = $null; if ($u['five_hour']) { $f = [ordered]@{ utilization = $u['five_hour']['utilization']; resets_at = $u['five_hour']['resets_at'] } }
  $w = $null; if ($u['seven_day']) { $w = [ordered]@{ utilization = $u['seven_day']['utilization']; resets_at = $u['seven_day']['resets_at'] } }
  return [ordered]@{ account_uuid = "$($c['accountUuid'])"; fetched_at = $c['fetchedAtMs']; seven_day = $w; five_hour = $f; breakdown = $bd }
}
function PlanInfo {
  if (-not $cj -or -not $cj['oauthAccount']) { return $null }
  $oa = $cj['oauthAccount']
  return [ordered]@{ organization_type = "$($oa['organizationType'])"; rate_tier = "$(if ($oa['userRateLimitTier']) { $oa['userRateLimitTier'] } else { $oa['organizationRateLimitTier'] })"; seat_tier = "$($oa['seatTier'])" }
}
# ------------------------------------------------------------------ Claude desktop ilovasi (1.5.0): sessiyalar va ilova sozlamalari
# local_*.json katta (~0.5 MB) — faqat o'zgargan fayl o'qiladi (desk-cache.json: fayl vaqti + qisqa yozuv), bir ishga tushishda ko'pi bilan 25 ta.
# Yuboriladi: sarlavha, model, effort, vaqtlar, turn soni, rejalashtirilgan vazifa nomi, xato (masalan limit), holat toifasi, connector /
# artifact / ilova nomlari. Yuborilmaydi: prompt, javob, xulosa matni, URL, fayl yo'li (faqat loyiha nomi), token (config.json dan faqat versiya va til).
function Cnt($v) { if ($null -eq $v) { return 0 }; return @($v).Count }
function Short($v, [int]$n) { $s = "$v"; if ($s.Length -gt $n) { $s = $s.Substring(0, $n) }; return $s }
function Str($v, [int]$n) { if ($v -is [string]) { return (Short $v $n) }; return '' }
function Names($list, $key, [int]$n, [int]$max) {
  $o = @()
  foreach ($c in @($list)) { if ($c -and ($c[$key] -is [string]) -and $c[$key] -and $o.Count -lt $max) { $s = Short $c[$key] $n; if ($o -notcontains $s) { $o += $s } } }
  return ,$o
}
function ConnUsed($j) {  # ishlatilgan connector'lar: chaqiruv soni (uuid -> nom remoteMcpServersConfig dan)
  $nm = @{}; foreach ($c in @($j['remoteMcpServersConfig'])) { if ($c -and ($c['uuid'] -is [string]) -and ($c['name'] -is [string])) { $nm[$c['uuid']] = Short $c['name'] 60 } }
  $u = [ordered]@{}
  foreach ($c in @($j['servedConnectorCalls'])) {
    if (-not $c -or -not $c['connectorCall']) { continue }
    $k = $(if ($nm[$c['connectorCall']['uuid']]) { $nm[$c['connectorCall']['uuid']] } else { '?' })
    $u[$k] = 1 + [int]$u[$k]
  }
  return ,@($u.Keys | Select-Object -First 10 | ForEach-Object { [ordered]@{ name = $_; calls = $u[$_] } })
}
function DeskRec($j, $acct) {
  $p = $j['postTurnSummary']; $t = $j['toolSurfaceSnapshot']; $sp = $j['spawnedFrom']
  return [ordered]@{ id = (Str $j['sessionId'] 64); cli = (Str $j['cliSessionId'] 64); acct = $acct; kind = (Str $j['recordKind'] 20);
    title = (Str $j['title'] 200); model = (Str $j['model'] 60); effort = (Str $j['effort'] 20); project = (Proj $j['cwd']);
    created = (N $j['createdAt']); last = (N $j['lastActivityAt']); turns = (N $j['completedTurns']); sched = (Str $j['scheduledTaskId'] 80);
    archived = [bool]$j['isArchived']; mode = (Str $j['permissionMode'] 30); error = (Str $j['error'] 120); error_at = (N $j['errorAt']);
    crashes = (Cnt $j['queryCrashes']); status = $(if ($p) { Str $p['status_category'] 30 } else { '' }); needs = [bool]($p -and ($p['needs_action'] -is [string]) -and $p['needs_action']);
    chrome = ($null -ne $j['chromeTabGroupId']); remote = [bool]$j['steeredByRemoteClient']; spawned = [bool]$sp; side = [bool]($sp -and $sp['sideSession']);
    app = $(if ($t) { Str $t['appVersion'] 30 } else { '' }); cli_ver = $(if ($t) { Str $t['cliVersion'] 30 } else { '' });
    conn_used = (ConnUsed $j); artifacts = (Names $j['publishedArtifacts'] 'title' 100 10); cu_apps = (Names $j['cuAllowedApps'] 'displayName' 60 20) }
}
function Desktop {
  if (-not $deskRoots.Count) { return $null }
  $cachePath = "$Dir\desk-cache.json"
  $cache = $null; try { $cache = Read-Json $cachePath } catch {}
  if (-not $cache) { $cache = @{} }
  $since = (Get-Date).ToUniversalTime().AddDays(-30)
  $next = @{}; $budget = 60; $recs = New-Object Collections.ArrayList; $conn = @()
  foreach ($x in @($deskFiles | Where-Object { $_[0].LastWriteTimeUtc -gt $since } | Sort-Object { $_[0].LastWriteTimeUtc } -Descending)) {
    $fp = $x[0].FullName; $m = "$($x[0].LastWriteTimeUtc.Ticks)"; $c = $cache[$fp]
    if ($c -and "$($c['m'])" -eq $m) { $next[$fp] = $c }
    elseif ($budget -gt 0) {
      $budget--
      try { $j = Read-Json $fp; if ($j -and $j['sessionId']) { $next[$fp] = @{ m = $m; r = (DeskRec $j $x[1]); c = (Names $j['remoteMcpServersConfig'] 'name' 60 40) } } } catch {}
    }
    elseif ($c) { $next[$fp] = $c }  # o'zgargan, lekin navbati keyingi safar: eski yozuv turadi
    if ($next[$fp]) {
      $null = $recs.Add($next[$fp]['r'])
      if ($recs.Count -le 20) { foreach ($n in @($next[$fp]['c'])) { if ($n -and $conn -notcontains $n) { $conn += $n } } }
    }
  }
  try { Write-Json $cachePath $next } catch {}
  # ulangan connector'lar — oxirgi sessiyalardagi ro'yxat (har sessiyada takrorlanmaydi)
  $app = [ordered]@{ version = ''; first_launch = $null; locale = ''; prefs = [ordered]@{}; trusted_folders = 0; remote_control = 0; remote_spaces = 0; side_notes = 0;
                     scheduled = @(); artifact_apps = @(); connectors = @($conn | Sort-Object) }
  foreach ($r in $deskRoots) {
    $dc = Read-Json "$r\config.json"  # faqat versiya, til, birinchi ishga tushish (token keshi yuborilmaydi)
    if ($dc) {
      if ($dc['updaterLastSeenVersion']) { $app.version = Str $dc['updaterLastSeenVersion'] 30 }
      if ($dc['first_launch_at']) { $app.first_launch = N $dc['first_launch_at'] }
      if ($dc['locale']) { $app.locale = Str $dc['locale'] 20 }
    }
    $pc = Read-Json "$r\claude_desktop_config.json"
    if ($pc -and $pc['preferences']) {
      $pr = $pc['preferences']
      foreach ($k in @('ccRemoteControlDefaultEnabled', 'ccdScheduledTasksEnabled', 'coworkScheduledTasksEnabled', 'coworkBrowserToolsEnabled', 'coworkWebSearchEnabled', 'coworkHipaaRestricted', 'orgWorkAcrossAppsDisabled')) {
        if ($null -ne $pr[$k]) { $app.prefs[$k] = [bool]$pr[$k] }
      }
      foreach ($k in @('coworkPreferredBrowser', 'sidebarMode')) { if ($pr[$k]) { $app.prefs[$k] = Str $pr[$k] 30 } }
      $app.trusted_folders = Cnt $pr['localAgentModeTrustedFolders']
    }
    $rc = Read-Json "$r\remote-control-state.json"
    if ($rc -and $rc['identities']) { $app.remote_control = $rc['identities'].Count }
    foreach ($af in @(Get-ChildItem -LiteralPath $r -Filter 'artifact-apps-installed-*.json' -File -ErrorAction SilentlyContinue)) {
      $aa = Read-Json $af.FullName
      if ($aa -and $aa['apps']) { foreach ($x in @($aa['apps'])) { if ($x) { $nm = $(if ($x['title'] -is [string]) { $x['title'] } else { $x['name'] }); if ($nm -is [string] -and $nm) { $app.artifact_apps += (Short $nm 80) } } } }
    }
    if (Test-Path -LiteralPath "$r\side-session-notes") { $app.side_notes += @(Get-ChildItem -LiteralPath "$r\side-session-notes" -Recurse -Filter *.md -File -ErrorAction SilentlyContinue).Count }
    $lam = "$r\local-agent-mode-sessions"
    if (Test-Path -LiteralPath $lam) {
      foreach ($a in @(Get-ChildItem -LiteralPath $lam -Directory -ErrorAction SilentlyContinue)) {
        foreach ($o in @(Get-ChildItem -LiteralPath $a.FullName -Directory -ErrorAction SilentlyContinue)) {
          $sj = Read-Json "$($o.FullName)\scheduled-tasks.json"
          if ($sj -and $sj['scheduledTasks']) {
            foreach ($s in @($sj['scheduledTasks'])) {
              if (-not $s) { continue }
              $nm = $(if ($s['name'] -is [string]) { $s['name'] } elseif ($s['title'] -is [string]) { $s['title'] } else { $s['id'] })
              $app.scheduled += [ordered]@{ name = (Str $nm 80); schedule = $(if ($s['cron'] -is [string]) { Short $s['cron'] 60 } else { Str $s['schedule'] 60 });
                                            enabled = $(if ($null -ne $s['enabled']) { [bool]$s['enabled'] } else { $null }) }
            }
          }
          $rs = Read-Json "$($o.FullName)\remote-session-spaces.json"
          if ($rs) { $app.remote_spaces += Cnt $rs['entries'] }
        }
      }
    }
  }
  $sess =@($recs | Sort-Object { [long](N $_['last']) } -Descending | Select-Object -First 300)
  return @{ app = $app; sessions = $sess }
}
function Inventory {
  $inv = [ordered]@{}
  $st = Read-Json "$ClaudeDir\settings.json"
  $oa = if ($cj) { $cj['oauthAccount'] } else { $null }
  $live = @(); $ver = ''
  if (Test-Path -LiteralPath "$ClaudeDir\sessions") {
    foreach ($f in Get-ChildItem -LiteralPath "$ClaudeDir\sessions" -Filter *.json -File -ErrorAction SilentlyContinue) {
      $x = Read-Json $f.FullName
      if (-not $x -or -not $x['sessionId']) { continue }
      $alive = [bool](Get-Process -Id ([int]$x['pid']) -ErrorAction SilentlyContinue)
      if ("$($x['version'])" -gt $ver) { $ver = "$($x['version'])" }
      $live += [ordered]@{ session = "$($x['sessionId'])"; name = "$($x['name'])"; project = (Proj $x['cwd']); entrypoint = "$($x['entrypoint'])"; kind = "$($x['kind'])";
                           version = "$($x['version'])"; status = "$($x['status'])"; started_at = $x['startedAt']; updated_at = $x['updatedAt']; alive = $alive }
    }
  }
  $inv.live = @($live | Sort-Object { $_.session })
  $inv.claude = [ordered]@{ version = $ver; first_start = $(if ($cj) { "$($cj['firstStartTime'])" } else { '' });
    email = "$($oa['emailAddress'])"; organization = "$($oa['organizationName'])"; organization_type = "$($oa['organizationType'])"; role = "$($oa['organizationRole'])";
    rate_tier = "$($oa['organizationRateLimitTier'])"; user_tier = "$($oa['userRateLimitTier'])"; seat_tier = "$($oa['seatTier'])"; billing = "$($oa['billingType'])";
    extra_usage = [bool]$oa['hasExtraUsageEnabled']; accounts_seen = @($state['accts'].Keys | ForEach-Object { "$($state['accts'][$_]['email'])" } | Sort-Object) }
  $su = if ($cj -and $cj['skillUsage']) { $cj['skillUsage'] } else { @{} }
  $sk = [ordered]@{}
  if (Test-Path -LiteralPath "$ClaudeDir\skills") {
    foreach ($d in Get-ChildItem -LiteralPath "$ClaudeDir\skills" -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -notlike '.*' } | Sort-Object Name) {
      $fm = Front "$($d.FullName)\SKILL.md"; $n = if ($fm.name) { $fm.name } else { $d.Name }
      $sk[$n] = [ordered]@{ name = $n; source = 'user'; description = $fm.description; uses = 0; last_used = $null }
    }
  }
  foreach ($n in @($su.Keys | Sort-Object)) {
    if (-not $sk[$n]) { $sk[$n] = [ordered]@{ name = $n; source = $(if ($n -like '*:*') { 'plugin' } else { 'other' }); description = ''; uses = 0; last_used = $null } }
    $sk[$n].uses = N $su[$n]['usageCount']; $sk[$n].last_used = $su[$n]['lastUsedAt']
  }
  $inv.skills = @($sk.Values)
  $pl = [ordered]@{}
  $pu = if ($cj -and $cj['pluginUsage']) { $cj['pluginUsage'] } else { @{} }
  $ep = if ($st -and $st['enabledPlugins']) { $st['enabledPlugins'] } else { @{} }
  foreach ($n in @(@($ep.Keys) + @($pu.Keys) | Sort-Object -Unique)) {
    $pl[$n] = [ordered]@{ name = $n; enabled = $(if ($ep.ContainsKey($n)) { [bool]$ep[$n] } else { $null }); uses = $(if ($pu[$n]) { N $pu[$n]['usageCount'] } else { 0 }); last_used = $(if ($pu[$n]) { $pu[$n]['lastUsedAt'] } else { $null }) }
  }
  $inv.plugins = @($pl.Values)
  $mcp = [ordered]@{}
  function AddMcp($src, $scope) { if ($src) { foreach ($n in @($src.Keys | Sort-Object)) { $t = "$($src[$n]['type'])"; if (-not $t) { $t = $(if ($src[$n]['url']) { 'http' } else { 'stdio' }) }; $mcp["$scope|$n"] = [ordered]@{ name = $n; type = $t; scope = $scope } } } }
  if ($cj) { AddMcp $cj['mcpServers'] 'user'; if ($cj['projects']) { foreach ($p in @($cj['projects'].Keys | Sort-Object)) { AddMcp $cj['projects'][$p]['mcpServers'] "project:$(Proj $p)" } } }
  if ($st) { AddMcp $st['mcpServers'] 'settings' }
  if ($cj -and $cj['claudeAiMcpEverConnected']) { foreach ($n in @($cj['claudeAiMcpEverConnected'] | Sort-Object)) { $mcp["claude.ai|$n"] = [ordered]@{ name = "$n"; type = 'connector'; scope = 'claude.ai' } } }
  $inv.mcp = @($mcp.Values)
  $inv.agents = @(MdNames "$ClaudeDir\agents" | ForEach-Object { [ordered]@{ name = $_ } })
  $inv.commands = @(MdNames "$ClaudeDir\commands" | ForEach-Object { [ordered]@{ name = $_ } })
  $sch = @()
  if (Test-Path -LiteralPath "$ClaudeDir\scheduled-tasks") {
    foreach ($d in Get-ChildItem -LiteralPath "$ClaudeDir\scheduled-tasks" -Directory -ErrorAction SilentlyContinue | Sort-Object Name) { $fm = Front "$($d.FullName)\SKILL.md"; $sch += [ordered]@{ name = $(if ($fm.name) { $fm.name } else { $d.Name }); description = $fm.description } }
  }
  $inv.scheduled = $sch
  $hk = @()
  if ($st -and $st['hooks']) { foreach ($e in @($st['hooks'].Keys | Sort-Object)) { $hk += [ordered]@{ event = $e; count = @($st['hooks'][$e]).Count } } }
  $inv.hooks = $hk
  $inv.settings = [ordered]@{ model = "$($st['model'])"; output_style = "$($st['outputStyle'])"; permission_mode = "$(if ($st -and $st['permissions']) { $st['permissions']['defaultMode'] })";
    thinking = "$($st['alwaysThinkingEnabled'])"; status_line = [bool]($st -and $st['statusLine']); telemetry = [bool]($st -and $st['env'] -and $st['env']['CLAUDE_CODE_ENABLE_TELEMETRY'] -eq '1') }
  $pj = [ordered]@{}
  if ($cj -and $cj['projects']) { foreach ($p in @($cj['projects'].Keys | Sort-Object)) { $n = Proj $p; if ($n -and -not $pj[$n]) { $pj[$n] = [ordered]@{ name = $n; trusted = [bool]$cj['projects'][$p]['hasTrustDialogAccepted'] } } } }
  $inv.projects = @($pj.Values)
  $tk = [ordered]@{ lists = 0; pending = 0; in_progress = 0; completed = 0 }
  foreach ($td in @("$ClaudeDir\todos", "$ClaudeDir\tasks")) {
    if (-not (Test-Path -LiteralPath $td)) { continue }
    foreach ($f in Get-ChildItem -LiteralPath $td -Recurse -Filter *.json -File -ErrorAction SilentlyContinue) {
      $x = Read-Json $f.FullName; if (-not $x) { continue }
      $tk.lists += 1
      foreach ($i in @($(if ($x -is [Collections.IList]) { $x } else { @($x) }))) { $s2 = "$($i['status'])"; if ($tk.Contains($s2)) { $tk[$s2] += 1 } }
    }
  }
  $inv.tasks = $tk
  $dk = $null
  try { $dk = Desktop; $state['desk_error'] = '' } catch { $state['desk_error'] = (Short $_.Exception.Message 200) }  # boshqa bo'limlar baribir yuboriladi
  if ($dk) { $inv.desktop = $dk.app; $inv.desktop_sessions = $dk.sessions }
  return $inv
}
function Send-Inventory {
  $inv = Inventory
  $sha = [Security.Cryptography.SHA256]::Create()
  $hashes = [ordered]@{}; $send = [ordered]@{}
  foreach ($n in $inv.Keys) {
    $h = -join ($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json $inv[$n] -Depth 8 -Compress))) | ForEach-Object { $_.ToString('x2') })
    $h = $h.Substring(0, 32); $hashes[$n] = $h
    if ("$($state['inv'][$n])" -ne $h) { $send[$n] = $inv[$n] }
  }
  $r = Post 'inventory/' @{ sections = $send; hashes = $hashes }
  foreach ($n in $hashes.Keys) { $state['inv'][$n] = $hashes[$n] }
  if ($r -and $r.resend) { foreach ($n in @($r.resend)) { $null = $state['inv'].Remove("$n") } }
}

# ------------------------------------------------------------------ soatlik jami va yuborish
$agg = @{}; $sl = @{}
function Add-To($a, $v) { $a.input += $v[2]; $a.output += $v[3]; $a.cache_write += $v[4]; $a.cache_write_1h += $v[5]; $a.cache_read += $v[6]; $a.requests += 1 }
foreach ($v in $state['msgs'].Values) {
  if (-not $state['pending'].ContainsKey("$($v[0])")) { continue }
  $au = if ($v.Count -ge 10 -and $v[9]) { "$($v[9])" } else { $curUuid }
  $acc = if ($au -and $state['accts'][$au]) { $state['accts'][$au] } else { $account }
  $k = "$($v[0])|$($v[1])|$au"
  if (-not $agg[$k]) { $agg[$k] = @{ hour = $v[0]; model = $v[1]; account = $acc; input = 0; output = 0; cache_write = 0; cache_write_1h = 0; cache_read = 0; requests = 0 } }
  Add-To $agg[$k] $v
  if ($v.Count -ge 9) {
    foreach ($d in @(@('project', $v[7]), @('tool', $v[8]))) {
      $sk = "$($v[0])|$($d[0])|$($d[1])|$($v[1])"
      if (-not $sl[$sk]) { $sl[$sk] = @{ hour = $v[0]; dim = $d[0]; key = $d[1]; model = $v[1]; input = 0; output = 0; cache_write = 0; cache_write_1h = 0; cache_read = 0; requests = 0 } }
      Add-To $sl[$sk] $v
    }
  }
}
$rows = @($agg.Values | Sort-Object { $_.hour })
$slices = @($sl.Values | Sort-Object { $_.hour })
$week = (Get-Date).ToUniversalTime().AddDays(-7).ToString('yyyy-MM-ddTHH:00:00Z')
# sessiyalar: shu safar o'zgarganlari to'liq jami bilan
if ($Backfill) { foreach ($v in $state['msgs'].Values) { if ($v.Count -ge 11 -and $v[10]) { $chSess["$($v[10])"] = 1 } } }
$ss = @{}
if ($chSess.Count) {
  foreach ($v in $state['msgs'].Values) {
    if ($v.Count -lt 11 -or -not $chSess.ContainsKey("$($v[10])")) { continue }
    $id = "$($v[10])"
    if (-not $ss[$id]) {
      $au = "$($v[9])"
      $ss[$id] = @{ id = $id; project = $v[7]; entrypoint = $v[11]; account = $(if ($au -and $state['accts'][$au]) { $state['accts'][$au] } else { $account });
                    first = $v[0]; last = $v[0]; requests = 0; input = 0; output = 0; cache_write = 0; cache_read = 0; models = @{}; tools = @{} }
    }
    $x = $ss[$id]
    if ("$($v[0])" -lt "$($x.first)") { $x.first = $v[0] }
    if ("$($v[0])" -gt "$($x.last)") { $x.last = $v[0] }
    $x.requests += 1; $x.input += $v[2]; $x.output += $v[3]; $x.cache_write += $v[4]; $x.cache_read += $v[6]
    $nt = $v[2] + $v[3] + $v[4]
    $x.models[$v[1]] = (N $x.models[$v[1]]) + $nt
    $x.tools[$v[8]] = (N $x.tools[$v[8]]) + $nt
  }
}
$sessions = @($ss.Values)
if ($DryRun) {
  Write-Host "Yuboriladi: $($rows.Count) qator, sessiya $($sessions.Count); loglar $($diag.jsonl) (uzun yo'l $($diag.long)), desktop sessiya $($diag.desk), desktop papka $($diag.desk_roots), limit namunasi $(@(PlanSamples).Count), xato: $($diag.scan_error)"
  $rows | Select-Object -First 5 | Format-Table hour, model, output, cache_read, requests; exit 0
}
try {
  # bo'laklar soat chegarasida (soat to'liq yuboriladi — server shu soatning eskirgan akkaunt qatorlarini o'chiradi)
  $chunk = New-Object Collections.ArrayList
  for ($i = 0; $i -lt $rows.Count; $i++) {
    $null = $chunk.Add($rows[$i])
    if ($i -eq $rows.Count - 1 -or ($chunk.Count -ge 400 -and $rows[$i + 1].hour -ne $rows[$i].hour)) {
      $bf = [bool]($chunk | Where-Object { $_.hour -lt $week })
      $null = Post 'ingest/' @{ rows = @($chunk); backfill = $bf; complete = $true }
      $chunk.Clear()
    }
  }
  for ($i = 0; $i -lt $sessions.Count; $i += 500) {
    $null = Post 'ingest/' @{ sessions = @($sessions[$i..([Math]::Min($i + 499, $sessions.Count - 1))]) }
  }
  for ($i = 0; $i -lt $slices.Count; $i += 800) {
    $chunk = @($slices[$i..([Math]::Min($i + 799, $slices.Count - 1))])
    $bf = [bool]($chunk | Where-Object { $_.hour -lt $week })
    $null = Post 'ingest/' @{ slices = $chunk; backfill = $bf }
  }
  foreach ($r in $rows) { $null = $state['pending'].Remove("$($r.hour)") }
  $otel = $false
  $s = Read-Json "$ClaudeDir\settings.json"
  if ($s -and $s['env'] -and $s['env']['CLAUDE_CODE_ENABLE_TELEMETRY'] -eq '1') { $otel = $true }
  $limits = $null
  $lj = Read-Json "$Dir\limits.json"
  if ($lj -and $lj['rate_limits']) { $limits = @{ five_hour = $lj['rate_limits']['five_hour']; seven_day = $lj['rate_limits']['seven_day']; captured_at = $lj['captured_at'] } }
  $diag.stage = 'done'
  $hbBody = @{ agent_version = $Version; otel = $otel; rows = $rows.Count; account = $account; limits = $limits; diag = $diag;
               usage_cache = (UsageCache); plan_info = (PlanInfo); desktop_account = $deskAcc;
               statusline = [bool]($s -and $s['statusLine'] -and "$($s['statusLine']['command'])" -like '*StarGroup*') }
  # 1.4.0: akkaunt almashish tarixi (o'zgarganda) va desktop ilovasining haqiqiy limit foizlari
  $tlKey = "$($tl.Count)|$(if ($tl.Count) { $tl[-1][0] })|$($state['accts'].Count)"
  if ($tl.Count -and "$($state['tl_sent'])" -ne $tlKey) { $hbBody.timeline = $tl; $hbBody.accts = $state['accts'] }
  $ps = @(PlanSamples)
  if ($ps.Count) { $hbBody.plan_samples = $ps }
  $hb = Post 'heartbeat/' $hbBody
  if ($hbBody.timeline) { $state['tl_sent'] = $tlKey }
  foreach ($k in @($script:PlanMax.Keys)) { $state['plan_t'][$k] = $script:PlanMax[$k] }
  try { Send-Inventory } catch { $state['inv_error'] = "$($_.Exception.Message)" }
  Update-Self $hb  # o'zini yangilash: keyingi ishga tushishda yangisi ishlaydi
  $state['last_sent'] = (Get-Date).ToString('s'); $state['last_error'] = ''
} catch {
  $state['last_error'] = "$($_.Exception.Message)".Substring(0, [Math]::Min(200, "$($_.Exception.Message)".Length))
}
Write-Json $statePath $state
if ($state['last_error']) { Write-Host "Xato: $($state['last_error']) - keyingi safar qayta yuboriladi"; exit 2 }
Write-Host "Yuborildi: $($rows.Count) qator"
