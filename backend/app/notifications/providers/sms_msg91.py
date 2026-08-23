"""SMS_PROVIDER=msg91 -- MSG91's Flow API. The DLT-compliant alternative
to Fast2SMS's quick route: needs a template ("flow") created in your
MSG91 dashboard first, more upfront setup, but no reliance on Fast2SMS's
manual review step.

VAR1 below assumes a flow template defined with a single placeholder --
confirm the actual variable name(s) against your own flow definition in
the MSG91 dashboard, since that's set per-template, not by this code.
"""
import os

import requests

from app.notifications.providers import NotificationSendError

MSG91_URL = "https://control.msg91.com/api/v5/flow/"


def send_sms(to, message):
    try:
        payload = {
            "flow_id": os.environ["MSG91_FLOW_ID"],
            "sender": os.environ["MSG91_SENDER_ID"],
            "mobiles": f"91{to}",
            "VAR1": message,
        }
        headers = {
            "authkey": os.environ["MSG91_AUTH_KEY"],
            "content-type": "application/json",
        }
        resp = requests.post(MSG91_URL, json=payload, headers=headers, timeout=10)
        data = resp.json()
    except Exception as e:
        raise NotificationSendError(str(e)) from e

    if data.get("type") != "success":
        raise NotificationSendError(str(data))
