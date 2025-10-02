#!/usr/bin/env python3
# config/settings.py

# =========================
# 📡 Flask + Core Settings
# =========================
DEBUG = True
HOST = "0.0.0.0"
PORT = 8080
HTTP_PORT = 8080  # ✅ Added for logger compatibility

# =========================
# 📓 Logging
# =========================
EVENT_LOG_FILE = "/home/csa00/CSA_Central_Station_Appliance/logs/event_log.json"
MAX_EVENT_LOG_SIZE = 5000
LOG_DETAIL = "CSA Central Station Appliance startup"  # ✅ Added for logger compatibility

# =========================
# 📡 Telnyx / SIP / Alerts
# =========================
TELNYX_ENABLED = True
TELNYX_API_KEY = "YOUR_TELNYX_API_KEY"
ALERT_SMS_TO = "+19043009992"
ALERT_EMAIL_TO = "alerts@manleysolutions.com"
GMAIL_ENABLED = True

# =========================
# 🛰️ Inseego API Settings
# =========================
INSEEGO_BASE_URL = "https://connect-api.inseego.com"
INSEEGO_LOCAL_URL = "http://192.168.1.1"

# ✅ Tenant and Keys
INSEEGO_TENANT = "smanley@manleysolutions.com"
INSEEGO_API_KEY = "9dadd8f504e9402d80027623e9c81139"   # ✅ Corrected key
INSEEGO_SECONDARY_KEY = "774844eb5ca546eb91f199eac7ea792"

# ✅ Local Web UI credentials (for fallback scraping / IMEI discovery)
INSEEGO_USERNAME = "admin"
INSEEGO_PASSWORD = "admin"

# ✅ Polling & Retry Strategy
INSEEGO_POLL_INTERVAL_SEC = 300       # Every 5 minutes
INSEEGO_RETRY_INTERVAL = 1800         # Retry every 30 minutes if API fails
RETRY_ATTEMPTS = 5                    # Max retry attempts before giving up
RETRY_BACKOFF_MINUTES = 15            # Backoff time between retries

# =========================
# 📶 Connectivity / Telemetry
# =========================
PING_TARGETS = [
    "https://api.telnyx.com/health",
    "https://example.com/"
]

# =========================
# 📬 Heartbeat
# =========================
HEARTBEAT_INTERVAL = 60
HEARTBEAT_LOG = True

# =========================
# 📶 Device & Dashboard Info
# =========================
DEVICE_NAME = "CSA00"
MADE_IN_USA = True
VERSION = "1.0.0"

# =========================
# 📤 Portal / Cloud Sync
# =========================
ENABLE_PORTAL_SYNC = True
PORTAL_ENDPOINT = "https://true911.manleysolutions.net/api/sync"

# =========================
# 🧪 Development Flags
# =========================
ENABLE_FAKE_MODEM_DATA = False
ENABLE_FAKE_IMSI = False

# =========================
# 📶 Dual SIM Monitoring
# =========================
SIM_FAILOVER_ALERT_ENABLED = True
SIM_CHANGE_LOGGING = True
