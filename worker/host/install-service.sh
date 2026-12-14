#!/usr/bin/env bash
set -euo pipefail

SOURCE_ROOT="${1:-}"
if [[ -z "$SOURCE_ROOT" || ! -f "$SOURCE_ROOT/worker/unity_worker.py" || ! -d "$SOURCE_ROOT/unity/JASSIMUnityEngine" ]]; then
  echo "Usage: sudo bash worker/host/install-service.sh /absolute/path/to/repository" >&2
  exit 2
fi
SOURCE_ROOT="$(cd "$SOURCE_ROOT" && pwd)"
if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run this installer with sudo." >&2
  exit 2
fi
if [[ ! -f /etc/os-release ]] || ! grep -Eq '^(ID=ubuntu|ID=debian|ID_LIKE=.*debian)' /etc/os-release; then
  echo "This installer supports Ubuntu/Debian Linux hosts only." >&2
  exit 2
fi

id jassim-worker >/dev/null 2>&1 || useradd --system --home-dir /var/lib/jassim-unity-worker --create-home --shell /usr/sbin/nologin jassim-worker
install -d -o root -g root -m 0755 /opt/jassim-worker
install -d -o jassim-worker -g jassim-worker -m 0750 /var/lib/jassim-unity-worker/artifacts
install -d -o root -g jassim-worker -m 0750 /etc/jassim-unity-worker

rm -rf /opt/jassim-worker/worker /opt/jassim-worker/unity
cp -a "$SOURCE_ROOT/worker" /opt/jassim-worker/worker
cp -a "$SOURCE_ROOT/unity" /opt/jassim-worker/unity
chown -R root:root /opt/jassim-worker/worker
chown -R jassim-worker:jassim-worker /opt/jassim-worker/unity
chmod 0750 /opt/jassim-worker/worker
chmod 0750 /opt/jassim-worker/unity

if [[ ! -f /etc/jassim-unity-worker/worker.env ]]; then
  cat >&2 <<'NOTICE'
Worker code installed, but no secret configuration was created.
Create /etc/jassim-unity-worker/worker.env manually as described in worker/host/README.md.
The worker service has not been enabled or started.
NOTICE
fi

install -o root -g root -m 0644 "$SOURCE_ROOT/worker/host/jassim-unity-worker.service" /etc/systemd/system/jassim-unity-worker.service
systemctl daemon-reload
echo "Installed JASSIM Unity worker files and systemd unit."
echo "Next: configure /etc/jassim-unity-worker/worker.env, then enable the service."
