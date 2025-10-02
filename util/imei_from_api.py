#!/usr/bin/env python3
# util/imei_from_api.py
import os, json, time
from datetime import datetime, timezone
import requests

from config import settings
from util.logger import log_event, log_alert, log_alert_skipped

DEVICE_INFO_PATH = "/home/csa00/CSA_Central_Station_Appliance/config/device_info.json"

# Candidate headers/paths (Inseego runs behind Azure APIM — vendors vary)
_HEADER_CANDIDATES = [
    lambda: {"x-api-key": settings.INSEEGO_API_KEY, "Accept": "application/json"},
    lambda: {"X-API-KEY": settings.INSEEGO_API_KEY, "Accept": "application/json"},
    lambda: {"Ocp-Apim-Subscription-Key": settings.INSEEGO_API_KEY, "Accept": "application/json"},
]
_PATH_CANDIDATES = ["/v1/devices", "/devices", "/api/devices", "/v1/device/list"]

def _now_iso():
    return datetime.now(timezone.utc).isoformat()

def _read_cached() -> dict:
    try:
        with open(DEVICE_INFO_PATH, "r") as f:
            return json.load(f)
    except Exception:
        return {}

def _write_cached(payload: dict):
    os.makedirs(os.path.dirname(DEVICE_INFO_PATH), exist_ok=True)
    with open(DEVICE_INFO_PATH, "w") as f:
        json.dump(payload, f, indent=2)

def _fetch_devices_once() -> dict:
    base = settings.INSEEGO_BASE_URL.rstrip("/")
    last_err = "unknown_error"
    for mk in _HEADER_CANDIDATES:
        hdr = mk()
        hdr.setdefault("Accept", "application/json")
        hdr.setdefault("X-INSEEGO-TENANT", settings.INSEEGO_TENANT)
        for path in _PATH_CANDIDATES:
            url = f"{base}{path}"
            try:
                r = requests.get(url, headers=hdr, timeout=12)
                if r.status_code == 200 and r.content:
                    return r.json()
                last_err = f"{r.status_code} {r.text[:160]}"
            except Exception as e:
                last_err = str(e)
    raise RuntimeError(last_err)

def _first_device(payload: dict):
    if not payload:
        return None
    if isinstance(payload, list):
        return payload[0] if payload else None
    for k in ("devices", "data", "items", "results"):
        v = payload.get(k)
        if isinstance(v, list) and v:
            return v[0]
    if isinstance(payload, dict) and ("imei" in payload or "device" in payload):
        return payload.get("device", payload)
    return None

def _extract_sims(device: dict):
    """Return (sim1, sim2, active_iccid, active_sim_slot). Unknowns are None."""
    sim1 = {"slot": 1, "iccid": None, "carrier": None, "active": None}
    sim2 = {"slot": 2, "iccid": None, "carrier": None, "active": None}
    active_slot = None
    active_iccid = None

    sims = device.get("sims") or device.get("simCards") or device.get("sim") or []
    if isinstance(sims, dict):  # some payloads expose sim dicts
        sims = sims.get("cards") or sims.get("list") or []

    if isinstance(sims, list):
        for s in sims:
            slot = s.get("slot") or s.get("index") or s.get("simSlot")
            iccid = s.get("iccid")
            carrier = s.get("carrier") or s.get("operator")
            active = s.get("active") or s.get("isActive")
            if slot in (1, "1", "SIM1"):
                sim1.update({"iccid": iccid, "carrier": carrier, "active": bool(active) if active is not None else None})
            elif slot in (2, "2", "SIM2"):
                sim2.update({"iccid": iccid, "carrier": carrier, "active": bool(active) if active is not None else None})

    # Determine active from flags if present
    if sim1.get("active"):
        active_slot, active_iccid = 1, sim1.get("iccid")
    if sim2.get("active"):
        active_slot, active_iccid = 2, sim2.get("iccid")

    # Fallbacks: try flat fields
    if not sim1["iccid"]:
        sim1["iccid"] = (device.get("sim") or {}).get("iccid") or device.get("iccid")
    if not (sim1["carrier"] or sim2["carrier"]):
        net = device.get("network") or {}
        sim1["carrier"] = sim1["carrier"] or net.get("carrier")

    # If no active flag provided, infer from network/connection
    if active_slot is None:
        # try to infer by matching ICCID to a connection field if present
        active_slot = device.get("activeSimSlot") or device.get("activeSim") or None
        if isinstance(active_slot, str) and active_slot.isdigit():
            active_slot = int(active_slot)

    if active_iccid is None:
        active_iccid = sim1["iccid"] if active_slot == 1 else (sim2["iccid"] if active_slot == 2 else None)

    return sim1, sim2, active_iccid, active_slot

def _build_info(d: dict) -> dict:
    ident = d.get("identity") or {}
    sys = d.get("system") or {}
    net = d.get("network") or {}
    conn = d.get("connection") or d.get("wan") or {}

    imei = d.get("imei") or ident.get("imei")
    fw = sys.get("firmware") or d.get("firmware") or d.get("fwVersion")
    uptime = sys.get("uptime") or d.get("uptime")
    carrier = net.get("carrier") or d.get("carrier")
    signal = (
        (net.get("signal") or {}).get("rsrp")
        or (net.get("signalStrength") or {}).get("rsrp")
        or net.get("rssi") or net.get("rsrp")
    )
    public_ip = conn.get("public_ip") or conn.get("ip") or conn.get("ipv4")
    status = net.get("status") or conn.get("status") or "unknown"
    rat = net.get("rat") or net.get("type") or conn.get("type")  # LTE/5G, etc.

    sim1, sim2, active_iccid, active_slot = _extract_sims(d)

    return {
        "imei": imei,
        "carrier": carrier,
        "signal_dbm": signal,
        "public_ip": public_ip,
        "connection_status": status,
        "rat": rat,
        "firmware_version": fw,
        "uptime": uptime,
        "sim1": sim1,
        "sim2": sim2,
        "active_sim_slot": active_slot,
        "active_iccid": active_iccid,
        "last_seen_utc": _now_iso(),
        "source": "inseego_connect_api",
    }

def _send_sim_failover_alert(prev_iccid, prev_carrier, new_iccid, new_carrier):
    # Only alert if CARRIER changes as requested (same-carrier swap is OK)
    if (prev_carrier or "").strip().lower() == (new_carrier or "").strip().lower():
        return
    title = "SIM Failover Detected"
    extra = {"from_iccid": prev_iccid, "from_carrier": prev_carrier,
             "to_iccid": new_iccid, "to_carrier": new_carrier}
    log_alert("sim_failover", title, severity="warning", extra=extra)
    if not settings.GMAIL_ENABLED:
        log_alert_skipped("missing_gmail_or_dest", medium="email")
    if not settings.TELNYX_ENABLED:
        log_alert_skipped("missing_telnyx_or_dest", medium="sms")

def _poll_once_and_cache():
    try:
        j = _fetch_devices_once()
        dev = _first_device(j)
        if not dev:
            log_event("inseego_api_no_device", {"detail": "no device objects found"})
            return
        info = _build_info(dev)

        # Detect failover comparing LAST ACTIVE ICCID & carrier in cache
        prev = _read_cached()
        prev_icc = prev.get("active_iccid")
        prev_car = None
        if prev.get("active_sim_slot") == 1:
            prev_car = ((prev.get("sim1") or {}).get("carrier"))
        elif prev.get("active_sim_slot") == 2:
            prev_car = ((prev.get("sim2") or {}).get("carrier"))

        new_icc = info.get("active_iccid")
        new_car = None
        if info.get("active_sim_slot") == 1:
            new_car = ((info.get("sim1") or {}).get("carrier"))
        elif info.get("active_sim_slot") == 2:
            new_car = ((info.get("sim2") or {}).get("carrier"))

        if prev_icc and new_icc and prev_icc != new_icc:
            _send_sim_failover_alert(prev_icc, prev_car, new_icc, new_car)

        _write_cached(info)
        log_event("device_info_update", {"imei": info.get("imei"),
                                         "active_sim_slot": info.get("active_sim_slot"),
                                         "carrier": info.get("carrier"),
                                         "rat": info.get("rat")})
    except Exception as e:
        log_event("inseego_api_error", {"error": str(e)})

def imei_api_loop():
    # 1 min for testing; adjust via settings.INSEEGO_POLL_INTERVAL_SEC later
    poll_sec = max(60, settings.INSEEGO_POLL_INTERVAL_SEC)
    backoff_min = max(30, settings.RETRY_BACKOFF_MINUTES)
    attempts = max(1, settings.RETRY_ATTEMPTS)

    while True:
        ok = False
        for i in range(attempts):
            try:
                _poll_once_and_cache()
                ok = True
                break
            except Exception as e:
                log_event("inseego_api_retry", {"attempt": i + 1, "error": str(e)})
                time.sleep(5)
        if not ok:
            log_event("inseego_api_backoff", {"minutes": backoff_min})
            time.sleep(backoff_min * 60)
        else:
            time.sleep(poll_sec)

def read_cached_device_info():
    return _read_cached()

if __name__ == "__main__":
    _poll_once_and_cache()
    print(json.dumps(_read_cached(), indent=2))
