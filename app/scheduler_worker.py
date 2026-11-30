"""
Entrypoint khusus untuk menjalankan background scheduler (ONTSchedulerService & BillingSyncWorker)
secara terpisah dari proses web Uvicorn (mode multi-worker).

Jalankan dengan:
    python -m app.scheduler_worker
"""
import logging
import signal
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.config import settings
from app.services.scheduler_service import scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("scheduler_worker")


def main() -> None:
    running = True

    def _handle_signal(signum, _frame):
        nonlocal running
        logger.info(f"Menerima sinyal {signum}, menghentikan scheduler worker secara elegan...")
        running = False

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    logger.info(f"Memulai {settings.APP_NAME} Dedicated Scheduler Worker...")
    scheduler.start()

    try:
        while running:
            time.sleep(1.0)
    finally:
        try:
            scheduler.shutdown(wait=False)
        except Exception as exc:
            logger.warning(f"Error saat menghentikan scheduler: {exc}")
        logger.info("Scheduler worker berhenti.")


if __name__ == "__main__":
    main()
