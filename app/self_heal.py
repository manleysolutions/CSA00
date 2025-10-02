import time, collections, subprocess
from typing import Deque
from config import settings
from util.logger import log_event

_failure_ts: Deque[int] = collections.deque(maxlen=64)

def track_connectivity(reachable: bool):
    now = int(time.time())
    if reachable:
        _failure_ts.clear()
        return
    _failure_ts.append(now)

def should_heal(now: int) -> bool:
    # Count failures within FAIL_WINDOW_SEC
    cutoff = now - settings.FAIL_WINDOW_SEC
    recent = [t for t in _failure_ts if t >= cutoff]
    return len(recent) >= settings.FAIL_COUNT_FOR_HEAL

def attempt_heal(active_iface: str|None):
    # Safe placeholder actions only (no reboots yet)
    action = None
    try:
        if active_iface == "wlan0":
            # restart wlan supplicant (placeholder)
            subprocess.run(["/usr/bin/sudo","systemctl","restart","wpa_supplicant"], timeout=5)
            action = "restart_wpa_supplicant"
        elif active_iface == "eth0":
            # bounce dhcpcd (placeholder)
            subprocess.run(["/usr/bin/sudo","systemctl","restart","dhcpcd"], timeout=5)
            action = "restart_dhcpcd"
        else:
            # generic network restart
            subprocess.run(["/usr/bin/sudo","systemctl","restart","networking"], timeout=5)
            action = "restart_networking"
        log_event("self_heal", {"action": action, "iface": active_iface})
        _failure_ts.clear()
    except Exception as e:
        log_event("self_heal_error", {"iface": active_iface, "error": str(e)})
