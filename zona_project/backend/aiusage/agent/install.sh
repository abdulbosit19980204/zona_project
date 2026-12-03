#!/bin/bash
# StarGroup AI sarfi — Mac'ga o'rnatish (administrator paroli shart emas, shu foydalanuvchi uchun).
# Saytdagi «Qurilmani ulash» oynasi beradigan buyruq:
#   curl -fsSL __BASE__/api/aiusage/install.sh | bash -s -- XXXX-XXXX
set -euo pipefail
BASE='__BASE__'
CODE="${1:-}"
DIR="$HOME/Library/Application Support/StarGroup/aiusage"
SERVICE="uz.stargroup.aiusage"
LABEL="uz.stargroup.aiusage"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [[ "${CODE}" == "uninstall" ]]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  [[ -f "$DIR/agent.js" ]] && /usr/bin/osascript -l JavaScript "$DIR/agent.js" uninstall || true
  security delete-generic-password -s "$SERVICE" >/dev/null 2>&1 || true
  rm -rf "$DIR" "$PLIST"
  echo "AI sarfi agenti olib tashlandi. Serverdagi qurilmani administrator bekor qiladi."
  exit 0
fi
[[ -n "$CODE" ]] || { echo "Kod kerak: ... | bash -s -- XXXX-XXXX"; exit 1; }
echo "StarGroup AI sarfi: o'rnatilmoqda..."

# 1. Qurilma ma'lumoti
SERIAL=$(ioreg -rd1 -c IOPlatformExpertDevice | awk -F'"' '/IOPlatformSerialNumber/{print $4}')
GUID=$(ioreg -rd1 -c IOPlatformExpertDevice | awk -F'"' '/IOPlatformUUID/{print $4}')
HOST=$(scutil --get ComputerName 2>/dev/null || hostname)
OSV="macOS $(sw_vers -productVersion)"
MODEL=$(sysctl -n hw.model 2>/dev/null || echo Mac)
json() { /usr/bin/osascript -l JavaScript -e 'function run(a){return JSON.stringify({code:a[0],hostname:a[1],os_user:a[2],os:a[3],platform:"mac",machine_guid:a[4],serial:a[5],model:a[6],agent_version:"1.3.0"})}' "$@"; }
BODY=$(json "$CODE" "$HOST" "$(id -un)" "$OSV" "$GUID" "$SERIAL" "$MODEL")
RESP=$(curl -sS -m 60 -X POST -H 'Content-Type: application/json' --data-binary "$BODY" "$BASE/api/aiusage/enroll/") || { echo "Server bilan aloqa yo'q"; exit 1; }
field() { /usr/bin/osascript -l JavaScript -e 'function run(a){var j=JSON.parse(a[0]);return j[a[1]]||""}' "$RESP" "$1"; }
TOKEN=$(field token)
if [[ -z "$TOKEN" ]]; then echo "Ro'yxatdan o'tmadi: $(field detail). Saytdan yangi kod oling."; exit 1; fi
DEVICE=$(field device)
MSG=$(field message); [[ -n "$MSG" ]] && echo "$MSG"

# 2. Token — Keychain'da; fayllar
mkdir -p "$DIR"
security add-generic-password -U -s "$SERVICE" -a "$(id -un)" -w "$TOKEN" >/dev/null
unset TOKEN RESP
curl -fsSL -o "$DIR/agent.js" "$BASE/api/aiusage/agent.js"
/usr/bin/osascript -l JavaScript -e 'function run(a){return JSON.stringify({base:a[0],device:a[1]})}' "$BASE" "$DEVICE" > "$DIR/config.json"
cat > "$DIR/headers.sh" <<EOF
#!/bin/bash
printf '{"Authorization":"Bearer %s"}' "\$(security find-generic-password -s $SERVICE -w)"
EOF
chmod 700 "$DIR/headers.sh"

# 3. Claude Code telemetriyasi (faqat metrikalar; prompt va loglar yuborilmaydi)
/usr/bin/osascript -l JavaScript "$DIR/agent.js" setup

# 4. Har 5 daqiqada (launchd, shu foydalanuvchi)
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/usr/bin/osascript</string><string>-l</string><string>JavaScript</string><string>$DIR/agent.js</string></array>
  <key>StartInterval</key><integer>300</integer>
  <key>RunAtLoad</key><false/>
  <key>StandardOutPath</key><string>$DIR/agent.log</string>
  <key>StandardErrorPath</key><string>$DIR/agent.log</string>
</dict></plist>
EOF
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"

# 5. Darhol: oxirgi 30 kunlik sarf
echo "Oxirgi 30 kunlik sarf yuborilmoqda (birinchi marta bir necha daqiqa olishi mumkin)..."
/usr/bin/osascript -l JavaScript "$DIR/agent.js" backfill
echo "Tayyor. Qurilma: $HOST / $(id -un). Claude Code'ni qayta oching."
