import time
from util.logger import log_event

# In a future phase this will pull data from the Inseego API.
# For now we simulate modem telemetry so the dashboard and diagnostics work.

_modem_status = {
    "ok": True,
    "carrier": "T-Mobile",
    "signal_dbm": -65,
    "public_ip": None,
    "ts": int(time.time())
}

def modem_loop():
    """Runs periodically to update modem status."""
    global _modem_status
    while True:
        try:
            # Simulate reading signal and carrier data
            _modem_status["ts"] = int(time.time())
            _modem_status["ok"] = True
            _modem_status["carrier"] = "T-Mobile"
            _modem_status["signal_dbm"] = -65
            _modem_status["public_ip"] = None  # placeholder until API integration

            log_event("modem", _modem_status)
        except Exception as e:
            log_event("error", {"where": "modem_loop", "msg": str(e)})

        time.sleep(60)  # update every minute


def get_modem_status():
    """Return the last known modem telemetry snapshot."""
    return _modem_status
