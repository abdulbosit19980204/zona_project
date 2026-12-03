<#
  StarGroup AI sarfi agenti (Windows). Claude Code loglaridan FAQAT token sonlarini o'qiydi va soatlik jami yuboradi.
  Hech qachon o'qilmaydi va yuborilmaydi: suhbat matni, fayl mazmuni, .credentials.json, tokenlar.

  agent.ps1               - oddiy ishga tushish (Task Scheduler har 5 daqiqada)
  agent.ps1 -Backfill     - oxirgi 30 kunni qayta yuborish
  agent.ps1 -Status       - holat
  agent.ps1 -Uninstall    - vazifa, sozlama va fayllarni olib tashlash
#>
param([switch]$Backfill, [switch]$Status, [switch]$Uninstall, [switch]$DryRun,
      [string]$Dir = "$env:LOCALAPPDATA\StarGroup\aiusage", [string]$ClaudeDir = "$env:USERPROFILE\.claude")
$ErrorActionPreference = 'Stop'
$Version = '1.2.0'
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
foreach ($k in 'offsets', 'msgs', 'pending') { if (-not $state[$k]) { $state[$k] = @{} } }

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
$files = @()
if (Test-Path -LiteralPath "$ClaudeDir\projects") { $files = Get-ChildItem -LiteralPath "$ClaudeDir\projects" -Recurse -Filter *.jsonl -File -ErrorAction SilentlyContinue }
$nl = [byte]10
foreach ($f in $files) {
  $pos = [long](N $state['offsets'][$f.FullName])
  if ($Backfill -or $f.Length -lt $pos) { $pos = 0 }
  if ($f.Length -eq $pos) { continue }
  if ($f.LastWriteTimeUtc -lt $cutoff) { $state['offsets'][$f.FullName] = $f.Length; continue }
  $fs = [IO.File]::Open($f.FullName, 'Open', 'Read', 'ReadWrite')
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
        $state['msgs'][$key] = @($h, "$($m['model'])", (N $u['input_tokens']), (N $u['output_tokens']), (N $u['cache_creation_input_tokens']), $w1, (N $u['cache_read_input_tokens']), (Proj $j['cwd']), (Tool $j))
        $changed[$h] = 1
      }
    }
  } finally { $fs.Close() }
  $state['offsets'][$f.FullName] = $pos
}

# eski xabarlar xotiradan chiqariladi
$old = $cutoff.ToString('yyyy-MM-ddTHH:00:00Z')
foreach ($k in @($state['msgs'].Keys)) { if ("$($state['msgs'][$k][0])" -lt $old) { $null = $state['msgs'].Remove($k) } }
foreach ($h in $changed.Keys) { $state['pending'][$h] = 1 }
if ($Backfill) { foreach ($k in $state['msgs'].Keys) { $state['pending']["$($state['msgs'][$k][0])"] = 1 } }

# ------------------------------------------------------------------ soatlik jami va yuborish
$agg = @{}; $sl = @{}
function Add-To($a, $v) { $a.input += $v[2]; $a.output += $v[3]; $a.cache_write += $v[4]; $a.cache_write_1h += $v[5]; $a.cache_read += $v[6]; $a.requests += 1 }
foreach ($v in $state['msgs'].Values) {
  if (-not $state['pending'].ContainsKey("$($v[0])")) { continue }
  $k = "$($v[0])|$($v[1])"
  if (-not $agg[$k]) { $agg[$k] = @{ hour = $v[0]; model = $v[1]; account = $account; input = 0; output = 0; cache_write = 0; cache_write_1h = 0; cache_read = 0; requests = 0 } }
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
if ($DryRun) { Write-Host "Yuboriladi: $($rows.Count) qator"; $rows | Select-Object -First 5 | Format-Table hour, model, output, cache_read, requests; exit 0 }
try {
  for ($i = 0; $i -lt $rows.Count; $i += 400) {
    $chunk = @($rows[$i..([Math]::Min($i + 399, $rows.Count - 1))])
    $bf = [bool]($chunk | Where-Object { $_.hour -lt $week })
    $null = Post 'ingest/' @{ rows = $chunk; backfill = $bf }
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
  $hb = Post 'heartbeat/' @{ agent_version = $Version; otel = $otel; rows = $rows.Count; account = $account; limits = $limits;
                            statusline = [bool]($s -and $s['statusLine'] -and "$($s['statusLine']['command'])" -like '*StarGroup*') }
  # o'zini yangilash: serverda yangi versiya bo'lsa, keyingi ishga tushishda yangisi ishlaydi
  if ($hb -and $hb.agent -and [version]$hb.agent -gt [version]$Version) {
    try {
      $tmp = "$Dir\agent.new.ps1"
      Invoke-WebRequest -Uri "$Base/api/aiusage/agent.ps1" -OutFile $tmp -UseBasicParsing -TimeoutSec 60
      if ((Get-Content -LiteralPath $tmp -Raw) -match "Version = '$([regex]::Escape($hb.agent))'") { Move-Item -LiteralPath $tmp -Destination "$Dir\agent.ps1" -Force }
      else { Remove-Item -LiteralPath $tmp -Force }
    } catch {}
  }
  $state['last_sent'] = (Get-Date).ToString('s'); $state['last_error'] = ''
} catch {
  $state['last_error'] = "$($_.Exception.Message)".Substring(0, [Math]::Min(200, "$($_.Exception.Message)".Length))
}
Write-Json $statePath $state
if ($state['last_error']) { Write-Host "Xato: $($state['last_error']) - keyingi safar qayta yuboriladi"; exit 2 }
Write-Host "Yuborildi: $($rows.Count) qator"
