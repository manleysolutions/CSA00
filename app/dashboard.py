from flask import Blueprint, render_template
from app.health import get_health
from app.connectivity import get_last_status
from app.modem import get_modem_status
from app.event_queue import queue_length

bp = Blueprint("dashboard", __name__)

@bp.route("/")
def dashboard():
    system_status = get_health()
    connectivity = get_last_status()
    modem = get_modem_status()
    events = []
    try:
        with open("/home/csa00/CSA_Central_Station_Appliance/logs/events.json", "r") as f:
            events = f.readlines()[-200:]
    except FileNotFoundError:
        events = ["No events logged yet."]

    return render_template(
        "dashboard.html",
        system_status=system_status,
        connectivity=connectivity,
        modem=modem,
        queue_length=queue_length(),
        events=[e.strip() for e in events]
    )
