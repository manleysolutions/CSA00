import time, psutil, requests
from typing import Dict, List
from config import settings
from util.logger import log_event

_last_status: Dict = {
    "active_path": None,
    "reachable": False,
    "targets": {},
    "if_addrs": {},
}

def _iface_addrs() -> Dict[str, List[str]]:
    addrs = {}
    for name, infos in psutil.net_if_addrs().items():
        ips = []
        for a in infos:
            fam = getattr(a.family, "name", str(a.family))
            if "AF_INET" in fam:
                ips.append(a.address)
        if ips:
            addrs[name] = ips
    return addrs

def _check_targets(timeout=2.5) -> Dict[str, bool]:
    result = {}
    for url in settings.CHECK_TARGETS:
        ok = False
        try:
            r = requests.head(url, timeout=timeout, allow_redirects=True)
            ok = (200 <= r.status_code < 400)
        except Exception:
            ok = False
        result[url] = ok
    return result

def poll_connectivity() -> Dict:
    global _last_status
    if_addrs = _iface_addrs()
    targets = _check_targets()
    reachable = any(targets.values())

    # Choose preferred active path based on NET_PRIORITY and presence in if_addrs
    active = None
    for name in settings.NET_PRIORITY:
        if name in if_addrs:
            active = name
            break

    status = {
        "active_path": active,
        "reachable": reachable,
        "targets": targets,
        "if_addrs": if_addrs,
        "priority": settings.NET_PRIORITY,
        "ts": int(time.time())
    }
    # Emit event only when something changes materially
    if status["active_path"] != _last_status.get("active_path") or status["reachable"] != _last_status.get("reachable"):
        log_event("connectivity", {"active": active, "reachable": reachable, "targets": targets})
    _last_status = status
    return status

def get_last_status() -> Dict:
    return _last_status
