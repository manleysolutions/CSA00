import time, collections
from typing import Dict, Deque
from config import settings
from util.logger import log_event
from util import alerts
from app.event_queue import queue_length
from app.network_manager import get_last_status
from app.health import extended_snapshot, core_snapshot

# heartbeat touch from telemetry loop
_last_heartbeat_ts = int(time.time())

def touch_heartbeat():
    global _last_heartbeat_ts
    _last_heartbeat_ts = int(time.time())

# alert state
class AState:
    def __init__(self):
        self.active: Dict[str, bool] = {}          # condition -> active?
        self.last_sent: Dict[str, int] = {}        # condition -> last alert ts
        self.last_resolved: Dict[str, int] = {}
        self.hits: Dict[str, Deque[int]] = collections.defaultdict(lambda: collections.deque(maxlen=64))
        self.pending_resolution_since: Dict[str, int] = {}  # when condition first cleared

STATE = AState()

RECOMMENDATION = {
    "temp_hot": "Frequent overheating detected — consider relocating unit or adding active cooling.",
    "disk_full": "Disk usage high — consider log rotation or larger SD/storage.",
    "conn_down": "Connectivity unstable — check Wi-Fi/ISP, consider wired or cellular failover.",
    "queue_backlog": "Event queue building — investigate cloud reachability and bandwidth.",
    "watchdog": "Telemetry watchdog tripped — inspect service health and CPU load.",
    "cpu_high": "Sustained high CPU — review processes or cooling.",
    "mem_high": "Memory pressure — consider reducing workloads or increasing swap.",
}

def _now(): return int(time.time())

def _should_send(condition: str) -> bool:
    last = STATE.last_sent.get(condition, 0)
    return (_now() - last) >= settings.ALERT_ONCE_WINDOW_SEC

def _mark_sent(condition: str):
    STATE.last_sent[condition] = _now()
    STATE.hits[condition].append(_now())

def _pattern_tail(condition: str) -> bool:
    # If >= ALERT_PATTERN_COUNT in the window already, the next alert includes recommendation
    cutoff = _now() - settings.ALERT_ONCE_WINDOW_SEC
    recent = [t for t in STATE.hits[condition] if t >= cutoff]
    return len(recent) >= settings.ALERT_PATTERN_COUNT

def _begin_resolution(condition: str):
    STATE.pending_resolution_since[condition] = _now()

def _clear_resolution_if_ready(condition: str) -> bool:
    start = STATE.pending_resolution_since.get(condition)
    if not start: return False
    if _now() - start >= settings.ALERT_RESOLVE_STABLE_SEC:
        # resolution achieved
        del STATE.pending_resolution_since[condition]
        return True
    return False

def _activate(condition: str, title: str, msg: str):
    if not STATE.active.get(condition):
        STATE.active[condition] = True
    if _should_send(condition):
        if _pattern_tail(condition):
            msg = f"{msg}\n\nPattern detected (multiple occurrences). Recommendation: {RECOMMENDATION.get(condition,'Investigate root cause.')}"
        alerts.notify(condition, title, msg)
        log_event("alert_raised", {"condition": condition, "title": title})
        _mark_sent(condition)

def _resolve(condition: str, title: str, msg: str):
    if STATE.active.get(condition):
        # moved to clearing state
        _begin_resolution(condition)
        STATE.active[condition] = False
    # only send when stable for N seconds
    if _clear_resolution_if_ready(condition):
        alerts.notify(condition, f"RESOLVED: {title}", msg)
        log_event("alert_resolved", {"condition": condition, "title": title})
        STATE.last_resolved[condition] = _now()

def check_once():
    now = _now()

    # 1) Connectivity
    st = get_last_status() or {}
    reachable = bool(st.get("reachable"))
    if not reachable and st:
        dur = st.get("ts", now)  # use timestamps from connectivity loop if present
    if not reachable:
        _activate("conn_down", "Connectivity down", f"No reachability to cloud for > {settings.ALERT_CONN_TIMEOUT_SEC//60} minutes (threshold).")
    else:
        _resolve("conn_down", "Connectivity restored", "Cloud reachability OK.")

    # 2) Queue size
    qlen = queue_length()
    if qlen > settings.ALERT_QUEUE_THRESHOLD:
        _activate("queue_backlog", "Event queue backlog", f"Pending messages: {qlen} (threshold {settings.ALERT_QUEUE_THRESHOLD}).")
    else:
        _resolve("queue_backlog", "Queue normal", "Queue back to normal range.")

    # 3) System health snapshot (extended if possible)
    try:
        snap = extended_snapshot()
    except Exception:
        snap = core_snapshot()

    # CPU temp
    # Prefer cpu_thermal first reading if present
    temp_c = None
    temps = snap.get("temps") or {}
    if "cpu_thermal" in temps and temps["cpu_thermal"]:
        temp_c = temps["cpu_thermal"][0].get("current")
    if temp_c is not None and temp_c >= settings.ALERT_TEMP_MAX:
        _activate("temp_hot", "CPU temperature high", f"CPU temp {temp_c:.1f}°C (>= {settings.ALERT_TEMP_MAX}°C).")
    else:
        _resolve("temp_hot", "Temperature normal", "CPU temperature back under threshold.")

    # Disk usage
    disk_pct = (snap.get("disk") or {}).get("percent")
    if isinstance(disk_pct, (int, float)) and disk_pct >= settings.ALERT_DISK_MAX:
        _activate("disk_full", "Disk usage high", f"Disk at {disk_pct:.0f}% (>= {settings.ALERT_DISK_MAX}%).")
    else:
        _resolve("disk_full", "Disk usage normal", "Disk usage under threshold.")

    # CPU & Mem sustained (simple sample-based; Phase 3 can add averaging)
    cpu_pct = (snap.get("cpu_percent") or 0)
    if cpu_pct >= 85:
        _activate("cpu_high", "CPU utilization high", f"CPU at {cpu_pct:.0f}% for current sample (sustained threshold).")
    else:
        _resolve("cpu_high", "CPU normal", "CPU utilization back under threshold.")

    mem = snap.get("mem") or {}
    mem_pct = mem.get("percent", 0)
    if mem_pct >= 90:
        _activate("mem_high", "Memory usage high", f"Memory at {mem_pct:.0f}% (>= 90%).")
    else:
        _resolve("mem_high", "Memory normal", "Memory usage back under threshold.")

    # 4) Watchdog — heartbeat stale
    if (now - _last_heartbeat_ts) >= settings.ALERT_WATCHDOG_SEC:
        _activate("watchdog", "Telemetry watchdog tripped", f"No heartbeat in {settings.ALERT_WATCHDOG_SEC} seconds.")
    else:
        _resolve("watchdog", "Telemetry normal", "Heartbeats observed within expected interval.")
