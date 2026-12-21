import logging
import re
from contextlib import contextmanager
from threading import Lock
from time import monotonic

import requests

logger = logging.getLogger(__name__)
lock = Lock()
retry_at = {}


class ModelCoolingDown(RuntimeError):
    pass


@contextmanager
def model_attempt(name: str):
    with lock:
        if retry_at.get(name, 0) > monotonic():
            raise ModelCoolingDown(name)

    try:
        yield
    except Exception as error:
        response = getattr(error, "response", None)
        status = getattr(response, "status_code", None)
        if status is None:
            match = re.match(r"\[(\d{3})\]", str(error))
            status = int(match[1]) if match else None
        delay = 0
        if status in {401, 403, 429}:
            delay = 60
        elif status in {500, 502, 503, 504} or isinstance(
            error, (TimeoutError, requests.Timeout, requests.ConnectionError)
        ):
            delay = 20
        if delay:
            with lock:
                retry_at[name] = max(retry_at.get(name, 0), monotonic() + delay)
        logger.warning("Coach model %s failed: %s", name, status or type(error).__name__)
        raise
