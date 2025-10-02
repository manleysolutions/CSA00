#!/usr/bin/env python3
# app/inseego_api.py

import json
import os
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from config import settings
from util.logger import log_event
from util.alerts import send_email, send_sms

# -----------------------------
# Config
# -----------------------------
API_URL = "https://device.pegasus.inseego.com/inseego-connect-api/v1/devicelist?pageNo=1&pageSize=10&isRegistered=1"
TENANT = settings.INSEEGO_TENANT
APP_NAME = "CSA_Central_Station_Appliance"
API_KEY = settings.INSEEGO_API_KEY

HEADERS = {
    "x-tenant-name": TENANT,
    "x-application-name": APP_NAME,
    "Ocp-Apim-Subscription-Key": API_KEY,
    "Content-Type": "application/json",
}

POLL_INTERVAL = getattr(settings, "INSEEGO_API_POLL_INTERVAL", 60)
RETRY_ATTEMPTS = getattr(settings, "RETRY_ATTEMPTS", 5)
RETRY_BACKOFF_MINUTES = getattr(settings, "RETRY_BACKOFF_MINUTES", 30)

STATE_FILE = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "logs", "inseego_state.json"
)
PINNED_IMEI = getattr(settings, "DEVICE_IMEI", None)

_last_status: Dict[str, Any] = {"ok": False, "reason": "init", "ts": int(time.time())}


# -----------------------------
# State helpers
# -----------------------------
def _ensure_state_dir():
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)


def _load_state() -> Dict[str, Any]:
    try:
        if os.path.exists(STATE_FILE):
            with open(STATE_FILE, "r") as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def _save_state(state: Dict[str, Any]) -> None:
    try:
        _ensure_state_dir()
        with open(STATE_FILE, "w") as f:
            json.dump(state, f)
    except Exception as e:
        log_event("inseego_state_write_error", {"error": str(e)})


# -----------------------------
# Parse Device Info
# -----------------------------
def _pick_device(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    devices = payload.get("devices") or payload.get("data") or payload.get("items") or []
    if isinstance(devices, dict):
        devices = [devices]
    if not devices:
        return None
    if PINNED_IMEI:
        for d in devices:
            imei = d.get("imei") or d.get("IMEI") or d.get("deviceImei")
            if imei == PINNED_IMEI:
                return d
    return devices[0]


def _extract_sims(device: Dict[str, Any]) -> Tuple[Optional[int], List[Dict[str, Any]]]:
    sims = device.get("simSlots") or device.get("sims") or []
    active_sim = None
    parsed_sims = []

    if isinstance(sims, list):
        for idx, s in enumerate(sims, start=1):
            slot = s.get("slot") or idx
            iccid = s.get("iccid")
            carrier = s.get("carrier")
            signal = s.get("signalDbm")
            active = s.get("active") or False
            if active:
                active_sim = slot
            parsed_sims.append(
                {"slot": slot, "iccid": iccid, "carrier": carrier, "signal_dbm": signal, "active": active}
            )

    return active_sim, parsed_sims


def _extract_public_ip(device: Dict[str, Any]) -> Optional[str]:
    for key in ["publicIp", "wanIp", "ipAddress", "ip"]:
        if key in device:
            return device[key]
    return None


# -----------------------------
# Core API Fetch
# -----------------------------
def fetch_modem_status() -> Dict[str, Any]:
    try:
        resp = requests.get(API_URL, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        payload = resp.json()
        device = _pick_device(payload)
        if not device:
            return {"ok": False, "reason": "no_devices", "raw": payload}

        imei = device.get("imei") or device.get("IMEI")
        active_sim, sims = _extract_sims(device)
        public_ip = _extract_public_ip(device)

        carrier = None
        signal_dbm = None
        if sims:
            for s in sims:
                if s.get("active"):
                    carrier = s.get("carrier")
                    signal_dbm = s.get("signal_dbm")

        status = {
            "ok": True,
            "imei": imei,
            "carrier": carrier,
            "signal_dbm": signal_dbm,
            "public_ip": public_ip,
            "active_sim": active_sim,
            "sims": sims,
            "ts": int(time.time()),
        }
        return status

    except requests.HTTPError as e:
        return {"ok": False, "reason": f"http_{e.response.status_code}", "error": str(e)}
    except Exception as e:
        return {"ok": False, "reason": "exception", "error": str(e)}


# -----------------------------
# Polling and Alerts
# -----------------------------
def _maybe_alert_on_sim_change(prev_sim: Optional[int], new_sim: Optional[int], status: Dict[str, Any]) -> None:
    if prev_sim == new_sim or new_sim is None:
        return

    imei = status.get("imei")
    sims = status.get("sims") or []
    new_sim_info = next((s for s in sims if s.get("slot") == new_sim), {})
    carrier = new_sim_info.get("carrier")
    signal = new_sim_info.get("signal_dbm")

    subject = f"[CSA] SIM failover detected: SIM{prev_sim} -> SIM{new_sim}"
    body = (
        f"Device IMEI: {imei}\n"
        f"Carrier: {carrier}\n"
        f"Signal: {signal}\n"
        f"Time: {time.ctime()}\n"
    )
    send_email(subject, body)
    send_sms(subject)

    log_event("sim_failover", {"prev_sim": prev_sim, "new_sim": new_sim, "carrier": carrier})


def modem_poll_loop(app) -> None:
    global _last_status
    _ensure_state_dir()
    state = _load_state()
    prev_sim = state.get("active_sim")

    while True:
        try:
            status = fetch_modem_status()
            _last_status = status
            if status.get("ok"):
                log_event("modem", status)
                new_sim = status.get("active_sim")
                _maybe_alert_on_sim_change(prev_sim, new_sim, status)
                state["active_sim"] = new_sim
                _save_state(state)
                prev_sim = new_sim
                time.sleep(POLL_INTERVAL)
            else:
                log_event("inseego_api_error", status)
                time.sleep(RETRY_BACKOFF_MINUTES * 60)
        except Exception as e:
            log_event("inseego_poll_exception", {"error": str(e)})
            time.sleep(RETRY_BACKOFF_MINUTES * 60)


def get_last_modem_status() -> Dict[str, Any]:
    return _last_status.copy()
