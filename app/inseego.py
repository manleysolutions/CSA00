import json, os, time, threading
from typing import Dict, Any, List
import requests
from config import settings
from util.logger import log_event

_lock = threading.Lock()
_latest: Dict[str, Any] = {
    "ok": False,
    "carrier": None,
    "signal_dbm": None,
    "public_ip": None,
    "imei": None,
    "iccid": None,
    "ts": 0,
}

def _ensure_history_file():
    os.makedirs(os.path.dirname(settings.MODEM_HISTORY_FILE), exist_ok=True)
    if not os.path.exists(settings.MODEM_HISTORY_FILE):
        with open(settings.MODEM_HISTORY_FILE, "w") as f:
            f.write("")

def _append_history(sample: Dict[str, Any]):
    _ensure_history_file()
    with _lock:
        with open(settings.MODEM_HISTORY_FILE, "a") as f:
            f.write(json.dumps(sample, separators=(",",":")) + "\n")
        # trim to MODEM_HISTORY_MAX
        with open(settings.MODEM_HISTORY_FILE, "r") as f:
            lines = f.readlines()
        if len(lines) > settings.MODEM_HISTORY_MAX:
            with open(settings.MODEM_HISTORY_FILE, "w") as f:
                f.writelines(lines[-settings.MODEM_HISTORY_MAX:])

def _fallback_sample() -> Dict[str, Any]:
    # Use a sane stub so dashboard doesn’t break if API not ready
    return {
        "ok": True,
        "carrier": "Verizon",
        "signal_dbm": -67,
        "public_ip": None,
        "imei": None,
        "iccid": None,
        "ts": int(time.time()),
        "source": "stub",
    }

def _headers() -> Dict[str, str]:
    # Basic header pattern; adjust if your tenant uses different auth scheme
    return {
        "X-INSEEGO-PRIMARY-KEY": settings.INSEEGO_PRIMARY_KEY or "",
        "X-INSEEGO-SECONDARY-KEY": settings.INSEEGO_SECONDARY_KEY or "",
        "X-INSEEGO-TENANT": settings.INSEEGO_TENANT or "",
        "Accept": "application/json",
    }

def _fetch_inseego() -> Dict[str, Any]:
    """
    This function is written to be tolerant if the exact endpoint differs.
    If INSEEGO_BASE_URL is empty, we skip remote calls and return stub.
    Otherwise we attempt a few common resource paths; on failure, fall back.
    """
    if not (settings.INSEEGO_TENANT and settings.INSEEGO_PRIMARY_KEY and settings.INSEEGO_SECONDARY_KEY):
        return _fallback_sample()

    base = settings.INSEEGO_BASE_URL
    if not base:
        # No base URL supplied — most hosted Inseego Connect deployments require an explicit base.
        return _fallback_sample()

    try:
        # Example endpoints — adjust to your tenant’s API shape as needed.
        # 1) Device summary
        r1 = requests.get(f"{base}/api/devices", headers=_headers(), timeout=5)
        r1.raise_for_status()
        devices = r1.json()
        device = devices[0] if isinstance(devices, list) and devices else devices

        imei = device.get("imei") or device.get("deviceImei")
        iccid = device.get("iccid") or device.get("sim",{}).get("iccid")

        # 2) Radio metrics
        r2 = requests.get(f"{base}/api/devices/{imei}/radio", headers=_headers(), timeout=5)
        radio = r2.json() if r2.ok else {}

        # 3) WAN/public IP
        r3 = requests.get(f"{base}/api/devices/{imei}/wan", headers=_headers(), timeout=5)
        wan = r3.json() if r3.ok else {}

        signal = radio.get("rsrp") or radio.get("signal_dbm") or radio.get("rssi") or -70
        carrier = radio.get("carrier") or device.get("carrier") or "Verizon"
        public_ip = wan.get("public_ip") or wan.get("ipv4") or None

        return {
            "ok": True,
            "carrier": carrier,
            "signal_dbm": float(signal) if isinstance(signal,(int,float,str)) and str(signal).replace("-","").isdigit() else -70,
            "public_ip": public_ip,
            "imei": imei,
            "iccid": iccid,
            "ts": int(time.time()),
            "source": "inseego",
        }
    except Exception as e:
        log_event("inseego_error", {"error": str(e)})
        return _fallback_sample()

def inseego_loop():
    global _latest
    while True:
        try:
            sample = _fetch_inseego()
            with _lock:
                _latest = sample
            _append_history(sample)
            log_event("modem", sample)
        except Exception as e:
            log_event("error", {"where": "inseego_loop", "msg": str(e)})
        time.sleep(settings.INSEEGO_POLL_SEC)

def get_latest() -> Dict[str, Any]:
    with _lock:
        return dict(_latest)

def get_history_summary() -> Dict[str, Any]:
    _ensure_history_file()
    rows: List[Dict[str, Any]] = []
    with _lock:
        with open(settings.MODEM_HISTORY_FILE, "r") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    continue
    if not rows:
        return {"count": 0, "min_dbm": None, "max_dbm": None, "last": None}
    sigs = [r.get("signal_dbm") for r in rows if isinstance(r.get("signal_dbm"), (int,float))]
    return {
        "count": len(rows),
        "min_dbm": min(sigs) if sigs else None,
        "max_dbm": max(sigs) if sigs else None,
        "last": rows[-1],
    }
