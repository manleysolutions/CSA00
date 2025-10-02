import time
import requests
from util.logger import log_event
from config import settings

_last_status = {
    "active": "unknown",
    "reachable": False,
    "targets": {},
    "ts": int(time.time())
}

def _check_target(url: str) -> bool:
    try:
        r = requests.get(url, timeout=5)
        return 200 <= r.status_code < 400
    except Exception:
        return False

def connectivity_loop():
    global _last_status
    while True:
        try:
            targets = {
                "https://api.telnyx.com/health": _check_target("https://api.telnyx.com/health"),
                "https://example.com/": _check_target("https://example.com/"),
            }

            _last_status = {
                "active": "wlan0",  # TODO: make dynamic in Phase 3
                "reachable": any(targets.values()),
                "targets": targets,
                "ts": int(time.time())
            }

            log_event("connectivity", _last_status)

        except Exception as e:
            log_event("error", {"where": "connectivity_loop", "msg": str(e)})

        time.sleep(60)  # check interval (can make configurable later)


def get_last_status():
    return _last_status
