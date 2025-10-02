import time, requests
from typing import Dict
from config import settings
from util.logger import log_event

_last: Dict = {"carrier": None, "signal_dbm": None, "public_ip": None, "msisdn": None, "ok": False, "ts": 0}

def poll_modem() -> Dict:
    global _last
    # Placeholder: If settings.MODEM_API_BASE is empty, return stub values
    if not settings.MODEM_API_BASE:
        # Simulated values
        _last = {"carrier":"T-Mobile","signal_dbm":-65,"public_ip":None,"msisdn":None,"ok":True,"ts":int(time.time())}
        return _last

    ok = False
    carrier = None
    signal = None
    pub_ip = None

    try:
        headers = {"Authorization": f"Bearer {settings.MODEM_API_TOKEN}"} if settings.MODEM_API_TOKEN else {}
        r = requests.get(f"{settings.MODEM_API_BASE}/status", headers=headers, timeout=2.5)
        if r.ok:
            data = r.json()
            carrier = data.get("carrier")
            signal = data.get("signal_dbm")
            pub_ip = data.get("public_ip")
            ok = True
    except Exception:
        ok = False

    cur = {"carrier": carrier, "signal_dbm": signal, "public_ip": pub_ip, "msisdn": None, "ok": ok, "ts": int(time.time())}
    if cur != _last:
        log_event("modem", cur)
    _last = cur
    return _last

def get_last() -> Dict:
    return _last
