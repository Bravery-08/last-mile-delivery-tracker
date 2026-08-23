"""Phase 7: pluggable email/SMS senders.

Selected via EMAIL_PROVIDER / SMS_PROVIDER env vars (default brevo /
fast2sms) so swapping providers never touches app/notifications/tasks.py.
Imports are done lazily inside the getters, not at module level, so an
adapter module you're not using is never even imported -- e.g. you don't
need `requests` importable to use the stdlib-only SMTP adapter, and you
don't need MSG91 credentials in your environment just because
sms_msg91.py exists on disk.
"""
import os


class NotificationSendError(Exception):
    """Raised by an adapter for an *expected* failure (a non-2xx API
    response, for example) so the caller gets a clean message. Not the
    only exception a send can raise -- see app/notifications/tasks.py's
    _send_channel(), which catches broadly on purpose rather than relying
    on every adapter to anticipate every possible failure mode.
    """


def get_email_provider():
    from app.notifications.providers.email_brevo import send_email as brevo_send
    from app.notifications.providers.email_smtp import send_email as smtp_send
    return brevo_send if os.environ.get("EMAIL_PROVIDER", "brevo") == "brevo" else smtp_send


def get_sms_provider():
    from app.notifications.providers.sms_fast2sms import send_sms as fast2sms_send
    from app.notifications.providers.sms_msg91 import send_sms as msg91_send
    return msg91_send if os.environ.get("SMS_PROVIDER", "fast2sms") == "msg91" else fast2sms_send
