import os
import json
import time
from datetime import datetime
from config import settings

LOG_FILE = settings.EVENT_LOG_FILE
MAX_EVENTS = settings.MAX_EVENT_LOG_SIZE


def _load_events():
    """Load existing event log into memory."""
    if not os.path.exists(LOG_FILE):
        return []
    try:
        with open(LOG_FILE, "r") as f:
            return json.load(f)
    except json.JSONDecodeError:
        return []


def _save_events(events):
    """Save events back to the log file."""
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, "w") as f:
        json.dump(events[-MAX_EVENTS:], f, indent=2)


def init_logs():
    """Initialize the logging system."""
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    if not os.path.exists(LOG_FILE):
        with open(LOG_FILE, "w") as f:
            json.dump([], f)
    log_event("startup", {"detail": settings.LOG_DETAIL, "port": settings.HTTP_PORT})


def log_event(event_type, data=None):
    """Append a new event to the log."""
    if data is None:
        data = {}
    events = _load_events()
    event = {
        "ts": datetime.utcnow().isoformat() + "Z",
        "type": event_type,
        "data": data,
    }
    events.append(event)
    _save_events(events)


def log_shutdown(signal=15):
    """Record a shutdown event."""
    log_event("shutdown", {"signal": signal})


def log_heartbeat():
    """Record a heartbeat event."""
    log_event("heartbeat", {"detail": settings.LOG_DETAIL, "interval_s": settings.HEARTBEAT_INTERVAL_SEC})


def log_connectivity(active, reachable, targets):
    """Log connectivity status check."""
    log_event("connectivity", {"active": active, "reachable": reachable, "targets": targets, "ts": int(time.time())})


def log_modem_status(status):
    """Log modem telemetry."""
    log_event("modem", status)


def log_alert(condition, title, severity="warning", extra=None):
    """Log when an alert is triggered."""
    payload = {
        "condition": condition,
        "title": title,
        "severity": severity,
    }
    if extra:
        payload.update(extra)
    log_event("alert_raised", payload)


def log_alert_skipped(reason, medium="email"):
    """Log when an alert could not be sent."""
    log_event(f"alert_{medium}_skipped", {"reason": reason})
