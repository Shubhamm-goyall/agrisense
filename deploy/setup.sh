#!/usr/bin/env bash
# One-time server setup for AgriSense on Ubuntu 24.04 (run with sudo).
set -euo pipefail
HOST="$1"
# 2 GB swap so the 1 GB server survives pip installs and model loading
if [ ! -f /swapfile ]; then fallocate -l 2G /swapfile; chmod 600 /swapfile; mkswap /swapfile; swapon /swapfile; echo '/swapfile none swap sw 0 0' >> /etc/fstab; fi
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-venv python3-pip caddy sqlite3 unattended-upgrades
id agrisense >/dev/null 2>&1 || useradd --system --home /opt/agrisense --shell /usr/sbin/nologin agrisense
mkdir -p /var/lib/agrisense/cache /var/lib/agrisense/backups
python3 -m venv /opt/agrisense/venv
/opt/agrisense/venv/bin/pip install -q --upgrade pip
/opt/agrisense/venv/bin/pip install -q -r /opt/agrisense/requirements-server.txt
chown -R agrisense:agrisense /opt/agrisense /var/lib/agrisense
chmod 600 /etc/agrisense.env; chown root:root /etc/agrisense.env
cat > /etc/systemd/system/agrisense.service <<UNIT
[Unit]
Description=AgriSense web app
After=network-online.target
[Service]
User=agrisense
WorkingDirectory=/opt/agrisense/backend
EnvironmentFile=/etc/agrisense.env
Environment=AGRISENSE_DB=/var/lib/agrisense/agrisense.db AGRISENSE_CACHE=/var/lib/agrisense/cache
# dates (sowing windows, days left, season) follow India time, not the server's UTC clock
Environment=TZ=Asia/Kolkata
ExecStart=/opt/agrisense/venv/bin/gunicorn --worker-class gthread --threads 8 -w 1 -b 127.0.0.1:5055 --timeout 120 --keep-alive 75 --max-requests 2000 --max-requests-jitter 200 app:app
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/caddy/Caddyfile <<CADDY
$HOST {
    encode gzip
    header {
        Strict-Transport-Security "max-age=31536000"
        X-Content-Type-Options nosniff
        Referrer-Policy strict-origin-when-cross-origin
        X-Frame-Options SAMEORIGIN
        -Server
    }
    reverse_proxy 127.0.0.1:5055 {
        flush_interval -1
        transport http {
            keepalive 30s
        }
    }
}
CADDY
# nightly database backup, keep 14 days
cat > /etc/cron.daily/agrisense-backup <<'CRON'
#!/bin/sh
[ -f /var/lib/agrisense/agrisense.db ] || exit 0
sqlite3 /var/lib/agrisense/agrisense.db ".backup /var/lib/agrisense/backups/agrisense-$(date +%F).db"
find /var/lib/agrisense/backups -name 'agrisense-*.db' -mtime +14 -delete
CRON
chmod +x /etc/cron.daily/agrisense-backup
systemctl daemon-reload
systemctl enable --now agrisense
systemctl restart caddy
echo SETUP_DONE
