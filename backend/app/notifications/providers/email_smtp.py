"""EMAIL_PROVIDER=smtp -- plain SMTP via stdlib smtplib, no third-party
package required. Defaults to Gmail's SMTP host, which needs 2-Step
Verification turned on and a 16-character app password generated at
myaccount.google.com/apppasswords -- the regular account password no
longer authenticates over SMTP.
"""
import os
import smtplib
from email.mime.text import MIMEText

from app.notifications.providers import NotificationSendError


def send_email(to, subject, body):
    try:
        from_addr = os.environ["EMAIL_FROM"]
        host = os.environ.get("EMAIL_SMTP_HOST", "smtp.gmail.com")
        port = int(os.environ.get("EMAIL_SMTP_PORT", "465"))
        user = os.environ["EMAIL_SMTP_USER"]
        password = os.environ["EMAIL_SMTP_PASSWORD"]

        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = from_addr
        msg["To"] = to

        with smtplib.SMTP_SSL(host, port) as server:
            server.login(user, password)
            server.sendmail(from_addr, [to], msg.as_string())
    except Exception as e:
        raise NotificationSendError(str(e)) from e
