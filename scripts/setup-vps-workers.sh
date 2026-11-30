#!/usr/bin/env bash
# scripts/setup-vps-workers.sh — Pisahkan scheduler ONT ke service tersendiri dan jalankan web Uvicorn 4 workers
set -euo pipefail

APP_DIR="/home/tekno/edteknoguard"
APP_USER="tekno"

echo "[1/4] Menulis unit systemd edteknoguard.service (--workers 4, RUN_EMBEDDED_SCHEDULER=false)..."
sudo tee /etc/systemd/system/edteknoguard.service > /dev/null <<EOF
[Unit]
Description=EdTeknoGuard FastAPI Web Workers
After=network.target mysql.service

[Service]
Type=simple
User=${APP_USER}
WorkingDirectory=${APP_DIR}
Environment="RUN_EMBEDDED_SCHEDULER=false"
ExecStart=${APP_DIR}/.venv/bin/python3 -m uvicorn app.main:app --host 127.0.0.1 --port 7890 --workers 4 --proxy-headers --forwarded-allow-ips=127.0.0.1
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

echo "[2/4] Menulis unit systemd edteknoguard-scheduler.service (dedicated background scraper)..."
sudo tee /etc/systemd/system/edteknoguard-scheduler.service > /dev/null <<EOF
[Unit]
Description=EdTeknoGuard Background ONT & Billing Scheduler Worker
After=network.target mysql.service

[Service]
Type=simple
User=${APP_USER}
WorkingDirectory=${APP_DIR}
ExecStart=${APP_DIR}/.venv/bin/python3 -m app.scheduler_worker
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

echo "[3/4] Memuat ulang systemd dan mengaktifkan kedua service..."
sudo systemctl daemon-reload
sudo systemctl enable edteknoguard edteknoguard-scheduler
sudo systemctl restart edteknoguard edteknoguard-scheduler

echo "[4/4] Status service:"
sudo systemctl status edteknoguard --no-pager -n 5
sudo systemctl status edteknoguard-scheduler --no-pager -n 5
