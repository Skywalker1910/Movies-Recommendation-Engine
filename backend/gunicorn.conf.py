"""Gunicorn reads this file from the working directory on start."""
import threading


def post_worker_init(worker):
    """Load the catalog and models in the background, so no visitor pays for it.

    Without this the first request after a restart waited long enough to time
    out. /health and other requests are still answered while it loads.
    """
    from app.ml_service import warm_up

    threading.Thread(target=warm_up, name="warm-up", daemon=True).start()
