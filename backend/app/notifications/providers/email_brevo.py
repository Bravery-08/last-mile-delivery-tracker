"""EMAIL_PROVIDER=brevo (default) -- Brevo's transactional email API.
No domain verification needed to start sending, and their free plan has
long included a generous daily allowance -- check their current pricing
page before you rely on it for anything beyond this project.

The sender email (EMAIL_FROM) needs to be added and verified as a sender
in your Brevo dashboard first, or the API rejects the request.
"""
import os

import requests

from app.notifications.providers import NotificationSendError

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def send_email(to, subject, body):
    try:
        payload = {
            "sender": {
                "email": os.environ["EMAIL_FROM"],
                "name": os.environ.get("EMAIL_FROM_NAME", "Delivery Co"),
            },
            "to": [{"email": to}],
            "subject": subject,
            "htmlContent": f"<p>{body}</p>",
        }
        headers = {
            "api-key": os.environ["BREVO_API_KEY"],
            "content-type": "application/json",
        }
        resp = requests.post(BREVO_URL, json=payload, headers=headers, timeout=10)
    except Exception as e:
        raise NotificationSendError(str(e)) from e

    if resp.status_code >= 300:
        raise NotificationSendError(f"Brevo {resp.status_code}: {resp.text}")
