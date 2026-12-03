<#
  StarGroup AI sarfi - Windows'ga o'rnatish (administrator huquqi shart emas, shu foydalanuvchi uchun).
  Saytdagi "Qurilmani ulash" oynasi beradigan buyruq:
    & ([scriptblock]::Create((irm __BASE__/api/aiusage/install.ps1))) -Code XXXX-XXXX
#>
param([Parameter(Mandatory = $true)][string]$Code, [switch]$NoOtel, [switch]$NoTask,
      [string]$Dir = "$env:LOCALAPPDATA\StarGroup\aiusage", [string]$ClaudeDir = "$env:USERPROFILE\.claude")
$ErrorActionPreference = 'Stop'
$Base = '__BASE__'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
Write-Host "StarGroup AI sarfi: o'rnatilmoqda..." -ForegroundColor Cyan

# 1. Qurilma ma'lumoti (seriya - inventardagi kompyuterga bog'lash uchun)
$serial = ''; $model = ''; $os = ''
try { $serial = (Get-CimInstance Win32_BIOS).SerialNumber } catch {}
try { $cs = Get-CimInstance Win32_ComputerSystem; $model = "$($cs.Manufacturer) $($cs.Model)".Trim() } catch {}
try { $o = Get-CimInstance Win32_OperatingSystem; $os = "$($o.Caption) $($o.Version)" } catch { $os = 'Windows' }
$guid = ''
try { $guid = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Cryptography' -Name MachineGuid).MachineGuid } catch {}
$body = @{ code = $Code; hostname = $env:COMPUTERNAME; os_user = $env:USERNAME; os = $os; platform = 'windows'; machine_guid = $guid;
           serial = $serial; model = $model; agent_version = '1.0.0' } | ConvertTo-Json -Compress
try {
  $r = Invoke-RestMethod -Uri "$Base/api/aiusage/enroll/" -Method Post -Body ([Text.Encoding]::UTF8.GetBytes($body)) -ContentType 'application/json; charset=utf-8' -UseBasicParsing
} catch {
  Write-Host "Ro'yxatdan o'tmadi: $($_.ErrorDetails.Message)$($_.Exception.Message)" -ForegroundColor Red
  Write-Host "Saytdan yangi kod oling (kod 24 soat amal qiladi va bir marta ishlaydi)."
  exit 1
}

# 2. Fayllar: token DPAPI bilan shifrlangan (faqat shu Windows foydalanuvchisi ochadi)
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$sec = ConvertTo-SecureString $r.token -AsPlainText -Force
[IO.File]::WriteAllText("$Dir\token.dat", (ConvertFrom-SecureString $sec))
$r.token = $null
Invoke-WebRequest -Uri "$Base/api/aiusage/agent.ps1" -OutFile "$Dir\agent.ps1" -UseBasicParsing
$keys = @('CLAUDE_CODE_ENABLE_TELEMETRY', 'OTEL_METRICS_EXPORTER', 'OTEL_LOGS_EXPORTER', 'OTEL_EXPORTER_OTLP_PROTOCOL', 'OTEL_EXPORTER_OTLP_METRICS_ENDPOINT',
          'OTEL_RESOURCE_ATTRIBUTES', 'OTEL_METRIC_EXPORT_INTERVAL')
@{ base = $Base; device = $r.device; otel_keys = $keys } | ConvertTo-Json | Set-Content -LiteralPath "$Dir\config.json" -Encoding UTF8
# Claude Code sarlavhani shu skriptdan oladi - token sozlama faylida ochiq turmaydi
@'
$e = [IO.File]::ReadAllText("$env:LOCALAPPDATA\StarGroup\aiusage\token.dat").Trim()
$b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR((ConvertTo-SecureString $e))
try { $t = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
Write-Output ('{"Authorization":"Bearer ' + $t + '"}')
'@ | Set-Content -LiteralPath "$Dir\headers.ps1" -Encoding UTF8
'CreateObject("Wscript.Shell").Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & CreateObject("Wscript.Shell").ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\StarGroup\aiusage\agent.ps1""", 0, False' |
  Set-Content -LiteralPath "$Dir\run.vbs" -Encoding ASCII

# 3. Claude Code telemetriyasi (faqat metrikalar; prompt va loglar yuborilmaydi)
if (-not $NoOtel) {
  New-Item -ItemType Directory -Force -Path $ClaudeDir | Out-Null
  $sp = "$ClaudeDir\settings.json"
  $s = [ordered]@{}
  if (Test-Path -LiteralPath $sp) {
    Copy-Item -LiteralPath $sp -Destination "$sp.bak-aiusage" -Force
    $raw = Get-Content -LiteralPath $sp -Raw
    if ($raw.Trim()) { $obj = $raw | ConvertFrom-Json; foreach ($p in $obj.PSObject.Properties) { $s[$p.Name] = $p.Value } }
  }
  $env_ = [ordered]@{}
  if ($s['env']) { foreach ($p in $s['env'].PSObject.Properties) { $env_[$p.Name] = $p.Value } }
  $env_['CLAUDE_CODE_ENABLE_TELEMETRY'] = '1'
  $env_['OTEL_METRICS_EXPORTER'] = 'otlp'
  $env_['OTEL_LOGS_EXPORTER'] = 'none'
  $env_['OTEL_EXPORTER_OTLP_PROTOCOL'] = 'http/json'
  $env_['OTEL_EXPORTER_OTLP_METRICS_ENDPOINT'] = "$Base/api/aiusage/otlp/v1/metrics"
  $env_['OTEL_RESOURCE_ATTRIBUTES'] = "device.id=$($r.device)"
  $env_['OTEL_METRIC_EXPORT_INTERVAL'] = '60000'
  $s['env'] = $env_
  $s['otelHeadersHelper'] = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Dir\headers.ps1`""
  [IO.File]::WriteAllText($sp, ($s | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
  Write-Host "Claude Code telemetriyasi yoqildi (Claude Code'ni qayta oching)." -ForegroundColor Green
}

# 4. Har 15 daqiqada ishga tushadigan vazifa (shu foydalanuvchi, oyna ochilmaydi)
if (-not $NoTask) {
  $action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "`"$Dir\run.vbs`""
  $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)
  $set = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew
  Register-ScheduledTask -TaskName 'StarGroup AI sarfi' -Action $action -Trigger $trigger -Settings $set -Force | Out-Null
}

# 5. Darhol: oxirgi 30 kunlik sarf
Write-Host "Oxirgi 30 kunlik sarf yuborilmoqda (birinchi marta bir necha daqiqa olishi mumkin)..."
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$Dir\agent.ps1" -Backfill -Dir $Dir -ClaudeDir $ClaudeDir
Write-Host "Tayyor. Qurilma: $env:COMPUTERNAME / $env:USERNAME$(if ($r.inv_item) { " · inventar $($r.inv_item)" })" -ForegroundColor Green
