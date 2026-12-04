#!/usr/bin/env bash
# Push the current code to the AgriSense server and restart it. Usage: redeploy.sh user@host
set -euo pipefail
H="${1:-azureuser@agrisense-punjab.malaysiawest.cloudapp.azure.com}"; cd "$(dirname "$0")/.."
COPYFILE_DISABLE=1 tar czf /tmp/agrisense-app.tgz --no-xattrs --exclude='__pycache__' --exclude='*.pyc' backend ml/*.py ml/artifacts knowledge data/features frontend/dist
scp -q /tmp/agrisense-app.tgz "$H":/tmp/app.tgz && rm -f /tmp/agrisense-app.tgz
ssh "$H" 'set -e; sudo rm -rf /opt/agrisense/backend /opt/agrisense/frontend/dist; sudo tar xzf /tmp/app.tgz -C /opt/agrisense 2>/dev/null; rm -f /tmp/app.tgz; sudo chown -R agrisense:agrisense /opt/agrisense; sudo systemctl restart agrisense; sleep 4; systemctl is-active agrisense; curl -s -o /dev/null -w "health %{http_code}\n" http://127.0.0.1:5055/api/health'
