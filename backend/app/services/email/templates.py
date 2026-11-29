"""Invite email content."""
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

_LAGOS = ZoneInfo("Africa/Lagos")
_ROLE_LABEL = {"admin": "an Admin", "logger": "a Logger", "viewer": "a Viewer"}


def render_invite(*, facility_name: str, inviter_name: str, role: str, link: str,
                  expires_at: datetime) -> tuple[str, str, str]:
    """Returns (subject, html, text)."""
    expires = expires_at.astimezone(_LAGOS).strftime("%d %b %Y, %H:%M")
    role_label = _ROLE_LABEL.get(role, role)
    subject = f"You're invited to {facility_name} on Vastum"
    text = (
        f"{inviter_name} invited you to join {facility_name} on Vastum as {role_label}.\n\n"
        f"Accept the invite and set your password:\n{link}\n\n"
        f"This link works once and expires on {expires} (Lagos time).\n"
        "If you weren't expecting this, you can ignore this email.\n"
    )
    html = f"""<!doctype html>
<html><body style="font-family:Arial,Helvetica,sans-serif;color:#1f2933;line-height:1.5">
  <h2 style="margin:0 0 12px">Join {escape(facility_name)} on Vastum</h2>
  <p>{escape(inviter_name)} invited you to join <strong>{escape(facility_name)}</strong>
     as {escape(role_label)}.</p>
  <p><a href="{escape(link, quote=True)}"
        style="display:inline-block;padding:10px 18px;background:#0f766e;color:#fff;
               text-decoration:none;border-radius:6px">Accept invite</a></p>
  <p style="font-size:13px;color:#52606d">Or open this link: {escape(link)}<br>
     It works once and expires on {escape(expires)} (Lagos time).</p>
  <p style="font-size:13px;color:#52606d">If you weren't expecting this, ignore this email.</p>
</body></html>"""
    return subject, html, text
