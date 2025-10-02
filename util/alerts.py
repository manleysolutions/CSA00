#!/usr/bin/env python3
# util/alerts.py

import smtplib
from email.mime.text import MIMEText
from config import settings
from util.logger import log_event, log_alert_skipped

def send_email(subject: str, body: str) -> bool:
    if not settings.GMAIL_ENABLED or not settings.ALERT_EMAIL_TO:
        log_alert_skipped("missing_gmail_or_dest", medium="email")
        return False
    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = settings.ALERT_EMAIL_FROM
        msg["To"] = settings.ALERT_EMAIL_TO
        with smtplib.SMTP(settings.SMTP_SERVER, settings.SMTP_PORT) as server:
            server.starttls()
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.sendmail(settings.ALERT_EMAIL_FROM, [settings.ALERT_EMAIL_TO], msg.as_string())
        log_event("email_sent", {"to": settings.ALERT_EMAIL_TO, "subject": subject})
        return True
    except Exception as e:
        log_event("email_error", {"error": str(e)})
        return False

def send_sms(body: str) -> bool:
    if not settings.TELNYX_ENABLED or not settings.ALERT_SMS_TO:
        log_alert_skipped("missing_telnyx_or_dest", medium="sms")
        return False
    try:
        # TODO: replace with real Telnyx API call
        log_event("sms_sent", {"to": settings.ALERT_SMS_TO, "body": body})
        return True
    except Exception as e:
        log_event("sms_error", {"error": str(e)})
        return False

def notify_sim_failover(prev_iccid, prev_carrier, new_iccid, new_carrier):
    subject = "🚨 SIM Failover Detected"
    body = (
        "A SIM failover event has been detected.\n\n"
        f"Previous ICCID: {prev_iccid or 'Unknown'}\n"
        f"Previous Carrier: {prev_carrier or 'Unknown'}\n"
        f"New ICCID: {new_iccid or 'Unknown'}\n"
        f"New Carrier: {new_carrier or 'Unknown'}\n"
    )
    send_email(subject, body)
    send_sms(body)

def notify_sim_recovery(prev_iccid, prev_carrier, new_iccid, new_carrier):
    subject = "✅ SIM Recovery Detected"
    body = (
        "Device has returned to its baseline SIM.\n\n"
        f"From ICCID: {prev_iccid or 'Unknown'} (Carrier: {prev_carrier or 'Unknown'})\n"
        f"To ICCID: {new_iccid or 'Unknown'} (Carrier: {new_carrier or 'Unknown'})\n"
    )
    send_email(subject, body)
    send_sms(body)
