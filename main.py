import os, threading, signal, time, psutil, platform, socket
from flask import Flask, jsonify, render_template

from config import settings
from util.logger import init_logs, log_event, log_shutdown, log_heartbeat, log_connectivity
from util.imei_from_api import imei_api_loop, read_cached_device_info
from util.sim_monitor import start_sim_monitor_loop, read_sim_state
from app.inseego_api import modem_poll_loop, fetch_modem_status  # legacy endpoint (ok if stub)

app = Flask(__name__)
init_logs()
log_event("startup", {"detail": settings.LOG_DETAIL, "port": settings.HTTP_PORT})

def handle_shutdown(signum, frame):
    log_shutdown(signum); os._exit(0)
signal.signal(signal.SIGTERM, handle_shutdown)
signal.signal(signal.SIGINT, handle_shutdown)

def get_system_health():
    return {
        "hostname": platform.node(),
        "os": platform.platform(),
        "uptime_s": int(time.time() - psutil.boot_time()),
        "cpu_percent": psutil.cpu_percent(interval=1),
        "mem": dict(psutil.virtual_memory()._asdict()),
        "disk": dict(psutil.disk_usage("/")._asdict()),
        "net": {iface: [a.address for a in addrs if a.family == socket.AF_INET] for iface, addrs in psutil.net_if_addrs().items()},
        "temps": psutil.sensors_temperatures(),
    }

def check_connectivity():
    import requests
    targets = {"https://api.telnyx.com/health": False, "https://example.com/": False}
    reachable = False
    for url in list(targets.keys()):
        try:
            r = requests.get(url, timeout=3)
            targets[url] = (r.status_code == 200)
            reachable = reachable or targets[url]
        except Exception:
            targets[url] = False
    active_iface = None
    for iface, addr_list in psutil.net_if_addrs().items():
        if any(a.family == socket.AF_INET and not a.address.startswith("127.") for a in addr_list):
            active_iface = iface; break
    log_connectivity(active_iface, reachable, targets)
    return {"active": active_iface, "reachable": reachable, "targets": targets}

def heartbeat_loop():
    while True:
        log_heartbeat()
        time.sleep(settings.HEARTBEAT_INTERVAL_SEC)

def connectivity_loop():
    while True:
        check_connectivity()
        time.sleep(60)

# workers
threading.Thread(target=heartbeat_loop, daemon=True).start()
threading.Thread(target=connectivity_loop, daemon=True).start()
threading.Thread(target=modem_poll_loop, daemon=True).start()
threading.Thread(target=imei_api_loop, daemon=True).start()
threading.Thread(target=start_sim_monitor_loop, daemon=True).start()

# routes
@app.route("/")
def dashboard():
    return render_template("dashboard.html")

@app.route("/api/status")
def api_status():
    return jsonify(get_system_health())

@app.route("/api/connectivity")
def api_connectivity():
    return jsonify(check_connectivity())

@app.route("/api/modem")
def api_modem():
    modem = fetch_modem_status()
    return jsonify(modem if modem else {"error": "No modem data"})

@app.route("/api/device_info")
def api_device_info():
    return jsonify(read_cached_device_info() or {})

@app.route("/api/sim_status")
def api_sim_status():
    return jsonify(read_sim_state() or {})

@app.route("/api/events")
def api_events():
    try:
        with open(settings.EVENT_LOG_FILE, "r") as f:
            return app.response_class(f.read(), mimetype="application/json")
    except FileNotFoundError:
        return jsonify([])

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=settings.HTTP_PORT)
