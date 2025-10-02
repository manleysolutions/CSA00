import platform, socket, time, psutil
from typing import Dict
from config import settings

def _net_status() -> Dict:
    gw = psutil.net_if_addrs()
    return {k: [a.address for a in v if a.family.name in ("AF_INET","AddressFamily.AF_INET")] for k,v in gw.items()}

def core_snapshot() -> Dict:
    return {
        "hostname": socket.gethostname(),
        "os": platform.platform(),
        "uptime_s": int(time.time() - psutil.boot_time()),
    }

def extended_snapshot() -> Dict:
    vm = psutil.virtual_memory()
    du = psutil.disk_usage("/")
    temps = {}
    if hasattr(psutil, "sensors_temperatures"):
        try:
            for k, v in psutil.sensors_temperatures().items():
                if v:
                    temps[k] = [{"label": t.label, "current": t.current} for t in v]
        except Exception:
            temps = {}
    snap = core_snapshot()
    snap.update({
        "cpu_percent": psutil.cpu_percent(interval=0.1),
        "mem": {"total": vm.total, "used": vm.used, "percent": vm.percent},
        "disk": {"total": du.total, "used": du.used, "percent": du.percent},
        "net": _net_status(),
        "temps": temps
    })
    return snap

def get_health() -> Dict:
    if settings.LOG_DETAIL == "core":
        return core_snapshot()
    return extended_snapshot()
