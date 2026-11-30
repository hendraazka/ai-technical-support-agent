
#!/usr/bin/env bash

set -euo pipefail

PROJECT_DIR="$HOME/ai-technical-support-agent"

cd "$PROJECT_DIR"

if [ ! -f ".venv/bin/activate" ]; then
    echo "[ERROR] Virtual environment tidak ditemukan."
    exit 1
fi

source .venv/bin/activate
echo "[OK] Python virtual environment aktif."


# Coba jalankan Docker Desktop di Windows
if command -v docker >/dev/null 2>&1; then

    echo "[INFO] Memeriksa Docker Desktop..."

    if ! docker info >/dev/null 2>&1; then
        echo "[INFO] Mencoba menjalankan Docker Desktop..."

        if command -v powershell.exe >/dev/null 2>&1; then
            powershell.exe -NoProfile -Command \
              'if (-not (Get-Process "Docker Desktop" -ErrorAction SilentlyContinue)) { Start-Process "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe" }' \
              >/dev/null 2>&1 || true
        fi

        echo "[INFO] Menunggu Docker daemon..."

        for i in $(seq 1 60); do
            if docker info >/dev/null 2>&1; then
                echo "[OK] Docker Desktop siap."
                break
            fi
            sleep 2
        done
    else
        echo "[OK] Docker sudah berjalan."
    fi

    if ! docker info >/dev/null 2>&1; then
        echo "[WARNING] Docker belum siap."
        echo "[WARNING] Fitur Docker monitoring mungkin tidak tersedia."
    fi
else
    echo "[WARNING] Docker CLI tidak ditemukan."
fi

# Jalankan Telegram Agent
echo ""
echo "[INFO] Menjalankan Telegram AI Agent..."
echo "Tekan CTRL+C untuk menghentikan agent."
echo "======================================"

exec python -m app.bot
