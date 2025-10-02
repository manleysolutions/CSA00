#!/usr/bin/env python3
# util/sim_monitor.py
import os, json, time
from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple

from config import settings
from util.logger import log_event
from util.imei_from_api import read_cached_device_info
from util.alerts import notify_sim_failover, notify_sim_recovery

STATE_PATH = "/home/csa00/CSA_Central_Station_Appliance/config/sim_state.json"

def _now_utc():
    return datetime.now(timezone.utc)

def _now_iso():
    return _now_utc().isoformat()

def _load_state() -> dict:
    try:
        with open(STATE_PATH, "r") as f:
            return json.load(f)
    except Exception:
        return {}

def _save_state(s: dict):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w") as f:
        json.dump(s, f, indent=2)

def _extract_active_iccid_and_carrier(dev: dict) -> Tuple[Optional[str], Optional[str], Optional[int]]:
    """Return (active_iccid, active_carrier, active_slot)."""
    if not dev:
        return None, None, None
    slot = dev.get("active_sim_slot")
    sim1 = dev.get("sim1") or {}
    sim2 = dev.get("sim2") or {}
    if slot == 1:
        return sim1.get("iccid"), sim1.get("carrier"), 1
    if slot == 2:
        return sim2.get("iccid"), sim2.get("carrier"), 2
    # fallback: try direct fields
    return dev.get("active_iccid"), dev.get("carrier"), slot

def _carrier_norm(c: Optional[str]) -> str:
    return (c or "").strip().lower()

def _should_alert_failover(prev_iccid, prev_carrier, new_iccid, new_carrier) -> bool:
    """Only alert if ICCID changed AND carrier changed (same-carrier swap is OK)."""
    if not prev_iccid or not new_iccid:
        return False
    if prev_iccid == new_iccid:
        return False
    return _carrier_norm(prev_carrier) != _carrier_norm(new_carrier)

def start_sim_monitor_loop():
    """Main loop: 5-minute cadence, with 30-minute cooldown after an alert."""
    interval_sec = max(300, getattr(settings, "SIM_MONITOR_INTERVAL_SEC", 300))  # 5 minutes
    cooldown_sec = max(60, getattr(settings, "SIM_FAILOVER_RETRY_INTERVAL_SEC", 1800))  # default 30 min
    state = _load_state()

    while True:
        try:
            dev = read_cached_device_info() or {}
            active_iccid, active_carrier, active_slot = _extract_active_iccid_and_carrier(dev)

            # nothing to do if we don't yet have an active SIM
            if not active_iccid:
                log_event("sim_monitor", {"status": "no_active_sim"})
                time.sleep(interval_sec)
                continue

            # initialize baseline on first sight
            if not state.get("baseline_iccid"):
                state = {
                    "baseline_iccid": active_iccid,
                    "baseline_carrier": active_carrier,
                    "last_active_iccid": active_iccid,
                    "last_active_carrier": active_carrier,
                    "last_active_slot": active_slot,
                    "last_failover_utc": None,
                    "cooldown_until_utc": None,
                }
                _save_state(state)
                log_event("sim_monitor_baseline", {"iccid": active_iccid, "carrier": active_carrier, "slot": active_slot})
                time.sleep(interval_sec)
                continue

            # read current state values
            last_icc = state.get("last_active_iccid")
            last_car = state.get("last_active_carrier")
            cooldown_until = state.get("cooldown_until_utc")
            in_cooldown = False
            if cooldown_until:
                try:
                    in_cooldown = _now_utc() < datetime.fromisoformat(cooldown_until)
                except Exception:
                    in_cooldown = False

            # detect change
            changed = (last_icc != active_iccid)
            carrier_changed = _carrier_norm(last_car) != _carrier_norm(active_carrier)

            # failover condition (ICCID changed) + (carrier changed) and not in cooldown
            if changed and _should_alert_failover(last_icc, last_car, active_iccid, active_carrier):
                # alert
                notify_sim_failover(last_icc, last_car, active_iccid, active_carrier)
                # update state: last failover and cooldown
                next_cooldown = _now_utc() + timedelta(seconds=cooldown_sec)
                state["last_failover_utc"] = _now_iso()
                state["cooldown_until_utc"] = next_cooldown.isoformat()
                log_event("sim_failover", {
                    "from_iccid": last_icc, "from_carrier": last_car,
                    "to_iccid": active_iccid, "to_carrier": active_carrier,
                    "cooldown_until_utc": state["cooldown_until_utc"]
                })

            # recovery: device returns to baseline iccid (not the same as last and not in cooldown)
            baseline_icc = state.get("baseline_iccid")
            baseline_car = state.get("baseline_carrier")
            if changed and active_iccid == baseline_icc:
                # It's a recovery to baseline; always alert recovery (independent of cooldown)
                notify_sim_recovery(last_icc, last_car, active_iccid, active_carrier)
                log_event("sim_recovery", {
                    "from_iccid": last_icc, "from_carrier": last_car,
                    "to_iccid": active_iccid, "to_carrier": active_carrier
                })

            # persist current as last
            state["last_active_iccid"] = active_iccid
            state["last_active_carrier"] = active_carrier
            state["last_active_slot"] = active_slot
            _save_state(state)

            # heartbeat
            log_event("sim_monitor", {
                "active_iccid": active_iccid,
                "active_carrier": active_carrier,
                "active_slot": active_slot,
                "in_cooldown": in_cooldown
            })
        except Exception as e:
            log_event("sim_monitor_error", {"error": str(e)})

        time.sleep(interval_sec)

def read_sim_state() -> dict:
    return _load_state()

if __name__ == "__main__":
    start_sim_monitor_loop()
