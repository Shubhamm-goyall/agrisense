#!/usr/bin/env bash
# Start AgriSense: trains the model on first run, then serves API (:5055) and web UI (:5173).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || PY=python3
cd "$ROOT"
if [ ! -f agrisense/ml/artifacts/district_model.joblib ]; then
  "$PY" agrisense/ml/fetch_data.py all      # public data, cached (first run ~15 min)
  "$PY" agrisense/ml/train_district.py
fi
# SoilGrids clipped to Punjab (3.7 MB): a field's soil is then read from disk, not from 24 remote files
[ -f agrisense/data/features/soilgrids_punjab_1km.npz ] || "$PY" agrisense/ml/fetch_data.py soil_punjab || true
[ -d agrisense/frontend/node_modules ] || npm --prefix agrisense/frontend install
"$PY" agrisense/backend/app.py &
API=$!
trap 'kill $API 2>/dev/null' EXIT
echo "AgriSense → http://localhost:5173"
npm --prefix agrisense/frontend run dev
