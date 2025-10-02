import time
import threading
from util.logger import log_event

# In production, this will manage message queues for telemetry uploads, SMS sends, etc.
# For now, we implement a safe in-memory placeholder.

# Thread-safe message queue simulation
_queue = []
_queue_lock = threading.Lock()

def enqueue(event: dict):
    """Add an event to the queue (used by other modules if needed)."""
    with _queue_lock:
        _queue.append(event)
    log_event("queue_enqueue", {"size": len(_queue)})

def dequeue():
    """Pop an event from the queue if present."""
    with _queue_lock:
        if _queue:
            return _queue.pop(0)
        return None

def queue_length() -> int:
    """Return current number of pending events."""
    with _queue_lock:
        return len(_queue)

def queue_loop():
    """Background queue processor stub."""
    while True:
        try:
            item = dequeue()
            if item:
                # Here we would deliver telemetry or upload to the cloud.
                log_event("queue_delivered", {"event": item})
            else:
                # nothing pending
                pass
        except Exception as e:
            log_event("error", {"where": "queue_loop", "msg": str(e)})

        # sleep a short time to avoid busy loop
        time.sleep(5)
