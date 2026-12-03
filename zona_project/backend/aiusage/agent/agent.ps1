<#
  StarGroup AI sarfi agenti (Windows). Claude Code loglaridan FAQAT token sonlarini o'qiydi va soatlik jami yuboradi.
  Hech qachon o'qilmaydi va yuborilmaydi: suhbat matni, fayl mazmuni, .credentials.json, tokenlar.

  agent.ps1               - oddiy ishga tushish (Task Scheduler har 15 daqiqada)
  agent.ps1 -Backfill     - oxirgi 30 kunni qayta yuborish
  agent.ps1 -Status       - holat
  agent.ps1 -Uninstall    - vazifa, sozlama va fayllarni olib tashlash
#>
param([switch]$Backfill, [switch]$Status, [switch]$Uninstall, [switch]$DryRun,
      [string]$Dir = "$env:LOCALAPPDATA\StarGroup\aiusage", [string]$ClaudeDir = "$env:USERPROFILE\.claude")
$ErrorActionPreference = 'Stop'
$Version = '1.1.0'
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

# ------------------------------------------------------------------ akkaunt (faqat identifikatorlar)
$account = @{}
$cj = Read-Json "$env:USERPROFILE\.claude.json"
if ($cj -and $cj['oauthAccount']) {
  $oa = $cj['oauthAccount']
  $account = @{ email = "$($oa['emailAddress'])"; account_uuid = "$($oa['accountUuid'])"; organization_uuid = "$($oa['organizationUuid'])"; organization_name = "$($oa['organizationName'])" }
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
        $state['msgs'][$key] = @($h, "$($m['model'])", (N $u['input_tokens']), (N $u['output_tokens']), (N $u['cache_creation_input_tokens']), $w1, (N $u['cache_read_input_tokens']))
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
$agg = @{}
foreach ($v in $state['msgs'].Values) {
  if (-not $state['pending'].ContainsKey("$($v[0])")) { continue }
  $k = "$($v[0])|$($v[1])"
  if (-not $agg[$k]) { $agg[$k] = @{ hour = $v[0]; model = $v[1]; account = $account; input = 0; output = 0; cache_write = 0; cache_write_1h = 0; cache_read = 0; requests = 0 } }
  $a = $agg[$k]
  $a.input += $v[2]; $a.output += $v[3]; $a.cache_write += $v[4]; $a.cache_write_1h += $v[5]; $a.cache_read += $v[6]; $a.requests += 1
}
$rows = @($agg.Values | Sort-Object { $_.hour })
$week = (Get-Date).ToUniversalTime().AddDays(-7).ToString('yyyy-MM-ddTHH:00:00Z')
if ($DryRun) { Write-Host "Yuboriladi: $($rows.Count) qator"; $rows | Select-Object -First 5 | Format-Table hour, model, output, cache_read, requests; exit 0 }
try {
  for ($i = 0; $i -lt $rows.Count; $i += 400) {
    $chunk = @($rows[$i..([Math]::Min($i + 399, $rows.Count - 1))])
    $bf = [bool]($chunk | Where-Object { $_.hour -lt $week })
    $null = Post 'ingest/' @{ rows = $chunk; backfill = $bf }
    foreach ($r in $chunk) { $null = $state['pending'].Remove("$($r.hour)") }
  }
  $otel = $false
  $s = Read-Json "$ClaudeDir\settings.json"
  if ($s -and $s['env'] -and $s['env']['CLAUDE_CODE_ENABLE_TELEMETRY'] -eq '1') { $otel = $true }
  $null = Post 'heartbeat/' @{ agent_version = $Version; otel = $otel; rows = $rows.Count; account = $account }
  $state['last_sent'] = (Get-Date).ToString('s'); $state['last_error'] = ''
} catch {
  $state['last_error'] = "$($_.Exception.Message)".Substring(0, [Math]::Min(200, "$($_.Exception.Message)".Length))
}
Write-Json $statePath $state
if ($state['last_error']) { Write-Host "Xato: $($state['last_error']) - keyingi safar qayta yuboriladi"; exit 2 }
Write-Host "Yuborildi: $($rows.Count) qator"
