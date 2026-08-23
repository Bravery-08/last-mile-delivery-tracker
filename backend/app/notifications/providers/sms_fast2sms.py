"""SMS_PROVIDER=fast2sms (default) -- Fast2SMS's "Quick" route (route=q).

Sends without your own DLT (India's mandatory SMS sender/template
registration with TRAI) since it routes through an international carrier
-- no signup wait, but it costs a flat per-SMS rate well above a
DLT-registered route, and messages can go through a manual review step
that only runs during Fast2SMS's own working hours. That review step is
exactly the kind of thing that can quietly stall a live demo -- test this
well before you actually need it, and use NOTIFY_DRY_RUN (see
app/notifications/tasks.py) as a fallback if it doesn't clear in time.

The DLT-registered route (route=dlt) needs a pre-approved template and
is cheaper per message, but the approval cycle takes days.
"""
import os

import requests

from app.notifications.providers import NotificationSendError

FAST2SMS_URL = "https://www.fast2sms.com/dev/bulkV2"


def send_sms(to, message):
    try:
        payload = {
            "route": "q",
            "message": message,
            "language": "english",
            "flash": 0,
            "numbers": to,
        }
        headers = {"authorization": os.environ["FAST2SMS_API_KEY"]}
        resp = requests.post(FAST2SMS_URL, json=payload, headers=headers, timeout=10)
        data = resp.json()
    except Exception as e:
        raise NotificationSendError(str(e)) from e

    if not data.get("return"):
        raise NotificationSendError(str(data))
