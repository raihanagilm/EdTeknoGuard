#!/usr/bin/env bash
# scripts/vps-deploy.sh — Skrip auto-deploy idempoten yang dipanggil oleh GitHub Actions CD
set -euo pipefail

APP_DIR="/home/tekno/edteknoguard"
TARGET_BRANCH="${1:-main}"

cd "$APP_DIR"
echo "[1/5] Menarik kode terbaru dari origin/${TARGET_BRANCH}..."
BEFORE_SHA="$(git rev-parse HEAD)"

# Bersihkan perubahan lokal pada file build/skrip VPS agar pull fast-forward tidak bentrok
git checkout -- frontend/dist scripts/setup-vps-workers.sh 2>/dev/null || true
git fetch origin "$TARGET_BRANCH"
git checkout "$TARGET_BRANCH"
git pull --ff-only origin "$TARGET_BRANCH"

AFTER_SHA="$(git rev-parse HEAD)"
echo "Commit aktif: $(git log -n 1 --oneline)"

echo "[2/5] Memeriksa pembaruan dependensi Python..."
if git diff --name-only "$BEFORE_SHA" "$AFTER_SHA" | grep -q '^requirements\.txt$'; then
  .venv/bin/pip install -r requirements.txt -q
else
  echo "requirements.txt tidak berubah, lewati pip install."
fi

echo "[3/5] Memastikan kolom database tenant mutakhir..."
.venv/bin/python - <<'PY'
from app.core.database import SessionLocal
from app.core.tenant_database import TenantDatabaseManager, sanitize_db_name
from app.db.models import Kantor

mdb = SessionLocal()
try:
    kantors = mdb.query(Kantor).filter(Kantor.is_active == True).all()
    for k in kantors:
        db_name = sanitize_db_name(k.kode)
        eng = TenantDatabaseManager.get_engine_for_kantor(k.kode)
        TenantDatabaseManager._ensure_pelanggan_columns(eng, db_name)
    print(f"Auto-alter {len(kantors)} kantor OK")
finally:
    mdb.close()
PY

echo "[3b/5] Memastikan akun demo Play Store / QA (08111111001-003) tersedia..."
.venv/bin/python scripts/seed_coba_dummy.py

echo "[4/5] Me-restart service web & scheduler..."
sudo systemctl restart edteknoguard edteknoguard-scheduler

echo "[5/5] Verifikasi kesehatan layanan..."
sleep 3
systemctl is-active edteknoguard
systemctl is-active edteknoguard-scheduler

HTTP_CODE="$(curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:7890/login)"
echo "Local HTTP /login: $HTTP_CODE"
if [ "$HTTP_CODE" != "200" ]; then
  echo "ERROR: Aplikasi tidak mengembalikan HTTP 200 setelah restart!"
  exit 1
fi

echo "Deploy VPS selesai dengan sukses."
