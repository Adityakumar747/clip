"""Run the approved publishing queue without starting the editor or any HTTP listener."""
import argparse
import logging
from pathlib import Path
import signal
import threading

from app.config import settings
from app.db import DB_PATH
from app.pipeline.publisher import scheduler


def run(stop, *, once=False):
    if settings.DISABLE_PUBLISHING:
        logging.error("Publishing is disabled for this workspace.")
        return 2
    if not Path(DB_PATH).is_file():
        logging.error("Open Publisher and configure this workspace first. Check STORAGE_DIR.")
        return 2
    while not stop.is_set():
        try:
            results = scheduler.run_due_scheduled_uploads(standalone=True)
            if results:
                logging.info("Processed %d scheduled items.", len(results))
        except Exception as exc:
            logging.warning("Publisher check failed (%s).", type(exc).__name__)
            if once:
                return 1
        if once or stop.wait(15):
            break
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="store_true", help="Check approved posts every 15 seconds.")
    mode.add_argument("--once", action="store_true", help="Run one real queue check and stop.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    return run(stop, once=args.once)


if __name__ == "__main__":
    raise SystemExit(main())
