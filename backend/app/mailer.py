"""Email alerts for watch claim changes — code-ready, OFF until configured.

Zero-cost providers (pick one, set env on Render):
  Resend (free tier):  RESEND_API_KEY=re_...  ALERT_EMAIL_TO=you@example.com
                       ALERT_EMAIL_FROM=QuadAgent <onboarding@resend.dev>
  SMTP (e.g. Brevo):   SMTP_HOST, SMTP_PORT=587, SMTP_USER, SMTP_PASS,
                       ALERT_EMAIL_TO, ALERT_EMAIL_FROM
Without config, send_alert() is a graceful no-op returning False.
See docs/EMAIL_ALERTS.md for Maalik's exact setup steps.
"""
import os


def configured() -> bool:
    if not os.getenv("ALERT_EMAIL_TO"):
        return False
    return bool(os.getenv("RESEND_API_KEY") or os.getenv("SMTP_HOST"))


def build_alert(question: str, added: list[str], removed: list[str]) -> tuple[str, str]:
    subject = f"QuadAgent alert: claims changed — {question[:70]}"
    lines = [f'Watched question: "{question}"', "",
             "Verified claims changed since the last check:", ""]
    lines += [f"+ NEW: {c}" for c in added]
    lines += [f"- GONE: {c}" for c in removed]
    lines += ["", "Open the Watch panel (bell) to view the full verified answer:",
              "https://quadagent.vercel.app"]
    return subject, "\n".join(lines)


def send_alert(question: str, added: list[str], removed: list[str],
               _transport=None) -> bool:
    """Send one alert email. _transport(subject, body) injectable for tests."""
    if _transport is None and not configured():
        return False
    subject, body = build_alert(question, added, removed)
    try:
        if _transport is not None:
            _transport(subject, body)
        elif os.getenv("RESEND_API_KEY"):
            import httpx
            resp = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {os.environ['RESEND_API_KEY']}"},
                json={"from": os.getenv("ALERT_EMAIL_FROM",
                                         "QuadAgent <onboarding@resend.dev>"),
                      "to": [os.environ["ALERT_EMAIL_TO"]],
                      "subject": subject, "text": body},
                timeout=15)
            resp.raise_for_status()
        else:
            import smtplib
            from email.message import EmailMessage
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = os.getenv("ALERT_EMAIL_FROM", os.getenv("SMTP_USER", ""))
            msg["To"] = os.environ["ALERT_EMAIL_TO"]
            msg.set_content(body)
            with smtplib.SMTP(os.environ["SMTP_HOST"],
                              int(os.getenv("SMTP_PORT", "587")), timeout=15) as s:
                s.starttls()
                if os.getenv("SMTP_USER"):
                    s.login(os.environ["SMTP_USER"], os.getenv("SMTP_PASS", ""))
                s.send_message(msg)
        return True
    except Exception:
        return False  # alerts must never break a watch check
