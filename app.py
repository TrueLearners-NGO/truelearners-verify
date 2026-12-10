import os
import re
import secrets
import base64
import threading
from html import unescape
import asyncio
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from discord.ext import tasks

import discord
from discord import app_commands
import msal
import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import load_dotenv
from flask import Flask, redirect, render_template_string, request, session

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ["FLASK_SECRET_KEY"]
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "true").lower() == "true",
    SESSION_COOKIE_SAMESITE="Lax",
)

DISCORD_CLIENT_ID = os.environ["DISCORD_CLIENT_ID"]
DISCORD_CLIENT_SECRET = os.environ["DISCORD_CLIENT_SECRET"]
DISCORD_BOT_TOKEN = os.environ["DISCORD_BOT_TOKEN"]
DISCORD_GUILD_ID = os.environ["DISCORD_GUILD_ID"]
DISCORD_REDIRECT_URI = os.environ["DISCORD_REDIRECT_URI"]
MICROSOFT_CLIENT_ID = os.environ["MICROSOFT_CLIENT_ID"]
MICROSOFT_CLIENT_SECRET = os.environ["MICROSOFT_CLIENT_SECRET"]
MICROSOFT_TENANT_ID = os.environ["MICROSOFT_TENANT_ID"]
MICROSOFT_REDIRECT_URI = os.environ["MICROSOFT_REDIRECT_URI"]
MEMBER_ROLE_ID = os.environ["MEMBER_ROLE_ID"]
INTERESTED_ROLE_ID = os.environ["INTERESTED_ROLE_ID"]
UNVERIFIED_ROLE_ID = os.environ["UNVERIFIED_ROLE_ID"]
PUBLIC_BASE_URL = os.environ["PUBLIC_BASE_URL"].rstrip("/")
OKTA_ORG_URL = os.getenv("OKTA_ORG_URL", "https://truelearners.okta.com").strip().rstrip("/")
GENERAL_CHANNEL_ID = os.getenv("GENERAL_CHANNEL_ID", "").strip()
VERIFY_CHANNEL_ID = os.getenv("VERIFY_CHANNEL_ID", "").strip()
ZOOM_ACCOUNT_ID = os.getenv("ZOOM_ACCOUNT_ID", "").strip()
ZOOM_CLIENT_ID = os.getenv("ZOOM_CLIENT_ID", "").strip()
ZOOM_CLIENT_SECRET = os.getenv("ZOOM_CLIENT_SECRET", "").strip()
ZOOM_USER_ID = os.getenv("ZOOM_USER_ID", "me").strip()
ZOOM_REMINDER_MINUTES = int(os.getenv("ZOOM_REMINDER_MINUTES", "15"))
ZOOM_ENABLED = all((ZOOM_ACCOUNT_ID, ZOOM_CLIENT_ID, ZOOM_CLIENT_SECRET))
MOODLE_URL = os.getenv("MOODLE_URL", "").strip().rstrip("/")
MOODLE_TOKEN = os.getenv("MOODLE_TOKEN", "").strip()
MOODLE_ENABLED = bool(MOODLE_URL and MOODLE_TOKEN)
HCB_ORGANIZATION_ID = os.getenv("HCB_ORGANIZATION_ID", "").strip()
HCB_FINANCE_CHANNEL_ID = os.getenv("HCB_FINANCE_CHANNEL_ID", "").strip()
ANNOUNCEMENTS_CHANNEL_ID = os.getenv("ANNOUNCEMENTS_CHANNEL_ID", "").strip()
HCB_POLL_SECONDS = max(60, int(os.getenv("HCB_POLL_SECONDS", "180")))
HCB_FEED_URL = "https://hcb.hackclub.com/truelearners/feed.atom"

DISCORD_API = "https://discord.com/api/v10"
MICROSOFT_AUTHORITY = f"https://login.microsoftonline.com/{MICROSOFT_TENANT_ID}"
OUTLOOK_REDIRECT_URI = os.getenv("OUTLOOK_REDIRECT_URI", PUBLIC_BASE_URL + "/outlook/callback").strip()
STORAGE_API_URL = os.getenv("STORAGE_API_URL", "").strip().rstrip("/")
STORAGE_API_KEY = os.getenv("STORAGE_API_KEY", "").strip()
TOKEN_ENCRYPTION_KEY = os.getenv("TOKEN_ENCRYPTION_KEY", "").strip()
OUTLOOK_SCOPES = ["User.Read", "Calendars.ReadWrite"]
OUTLOOK_ENABLED = bool(STORAGE_API_URL and STORAGE_API_KEY and TOKEN_ENCRYPTION_KEY)


def storage_request(action, discord_user_id, **payload):
    if not OUTLOOK_ENABLED:
        raise RuntimeError("Outlook storage is not configured.")
    response = requests.post(
        STORAGE_API_URL + "/v1/storage",
        headers={"Authorization": "Bearer " + STORAGE_API_KEY, "Content-Type": "application/json"},
        json={"action": action, "discord_user_id": str(discord_user_id), **payload},
        timeout=15,
    )
    response.raise_for_status()
    data = response.json()
    if data.get("error"):
        raise RuntimeError(data["error"])
    return data


def encrypt_token_cache(serialized_cache):
    key = base64.b64decode(TOKEN_ENCRYPTION_KEY, validate=True)
    if len(key) != 32:
        raise RuntimeError("TOKEN_ENCRYPTION_KEY must decode to 32 bytes.")
    nonce = secrets.token_bytes(12)
    encrypted = AESGCM(key).encrypt(nonce, serialized_cache.encode("utf-8"), None)
    return base64.b64encode(nonce + encrypted).decode("ascii")


def decrypt_token_cache(encrypted_cache):
    key = base64.b64decode(TOKEN_ENCRYPTION_KEY, validate=True)
    raw = base64.b64decode(encrypted_cache, validate=True)
    if len(key) != 32 or len(raw) < 29:
        raise RuntimeError("Stored Outlook token data is invalid.")
    return AESGCM(key).decrypt(raw[:12], raw[12:], None).decode("utf-8")


def outlook_client(cache=None):
    return msal.ConfidentialClientApplication(
        MICROSOFT_CLIENT_ID,
        authority=MICROSOFT_AUTHORITY,
        client_credential=MICROSOFT_CLIENT_SECRET,
        token_cache=cache,
    )


def get_outlook_access_token(discord_user_id):
    connection = storage_request("connection_get", discord_user_id).get("connection")
    if not connection:
        return None, None
    cache = msal.SerializableTokenCache()
    cache.deserialize(decrypt_token_cache(connection["encrypted_cache"]))
    client = outlook_client(cache)
    accounts = client.get_accounts()
    if not accounts:
        return None, connection
    token = client.acquire_token_silent(OUTLOOK_SCOPES, account=accounts[0])
    if not token or "access_token" not in token:
        return None, connection
    if cache.has_state_changed:
        storage_request(
            "connection_put", discord_user_id,
            encrypted_cache=encrypt_token_cache(cache.serialize()),
            account_email=connection["account_email"],
        )
    return token["access_token"], connection


def create_outlook_calendar_event(discord_user_id, meeting, topic, duration):
    access_token, connection = get_outlook_access_token(discord_user_id)
    if not access_token:
        raise RuntimeError("Your Outlook connection needs to be set up again. Use /connectcalendar.")
    start = datetime.now(timezone.utc)
    raw_start = meeting.get("start_time")
    if raw_start:
        try:
            start = datetime.fromisoformat(raw_start.replace("Z", "+00:00"))
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    end = start + timedelta(minutes=duration)
    meeting_id = str(meeting.get("id") or "")
    payload = {
        "subject": topic,
        "body": {"contentType": "HTML", "content": '<p>TrueLearners Zoom meeting</p><p><a href="' + meeting["join_url"] + '">Join Zoom meeting</a></p>'},
        "start": {"dateTime": start.astimezone(timezone.utc).isoformat(), "timeZone": "UTC"},
        "end": {"dateTime": end.astimezone(timezone.utc).isoformat(), "timeZone": "UTC"},
        "location": {"displayName": "Zoom"},
        "transactionId": "truelearners-zoom-" + meeting_id + "-" + discord_user_id,
    }
    response = requests.post(
        "https://graph.microsoft.com/v1.0/me/events",
        headers={"Authorization": "Bearer " + access_token, "Content-Type": "application/json"},
        json=payload, timeout=20,
    )
    response.raise_for_status()
    event = response.json()
    if meeting_id and event.get("id"):
        storage_request("event_put", discord_user_id, zoom_meeting_id=meeting_id, outlook_event_id=event["id"])
    return event, connection.get("account_email", "your Outlook account")


def discord_headers():
    return {"Authorization": f"Bot {DISCORD_BOT_TOKEN}"}


def set_member_role(discord_user_id: str, role_id: str, remove_role_id: str | None = None):
    """Assign a role to an existing guild member using the Discord bot."""
    member_url = f"{DISCORD_API}/guilds/{DISCORD_GUILD_ID}/members/{discord_user_id}"
    check = requests.get(member_url, headers=discord_headers(), timeout=15)
    if check.status_code == 404:
        raise ValueError("That Discord account is not currently a member of the TrueLearners server.")
    check.raise_for_status()

    add = requests.put(
        f"{member_url}/roles/{role_id}", headers=discord_headers(), timeout=15
    )
    add.raise_for_status()

    if remove_role_id and str(remove_role_id) != str(role_id):
        remove = requests.delete(
            f"{member_url}/roles/{remove_role_id}",
            headers=discord_headers(),
            timeout=15,
        )
        if remove.status_code not in (204, 404):
            remove.raise_for_status()


def discord_oauth_url(state: str):
    params = {
        "client_id": DISCORD_CLIENT_ID,
        "redirect_uri": DISCORD_REDIRECT_URI,
        "response_type": "code",
        "scope": "identify",
        "state": state,
    }
    return f"https://discord.com/oauth2/authorize?{urlencode(params)}"


def microsoft_client():
    return msal.ConfidentialClientApplication(
        MICROSOFT_CLIENT_ID,
        authority=MICROSOFT_AUTHORITY,
        client_credential=MICROSOFT_CLIENT_SECRET,
    )


PAGE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#fff8e9">
<meta name="description" content="Official TrueLearners Discord Server verification portal.">
<title>Community Verification | TrueLearners</title>
<style>
:root {
  color-scheme: light;
  --ink: #252b3a;
  --muted: #687080;
  --orange: #f39a32;
  --orange-dark: #dc791d;
  --yellow: #ffd76a;
  --cream: #fff9ed;
  --line: #f0e7d7;
  --white: #ffffff;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  min-height: 100vh;
  padding: 28px 18px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: var(--ink);
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  background:
    radial-gradient(ellipse at 12% 12%, rgba(255,215,106,.32), transparent 32%),
    radial-gradient(ellipse at 88% 86%, rgba(243,154,50,.17), transparent 34%),
    var(--cream);
}
.shell { width: min(100%, 510px); }
.topbar {
  display: flex; align-items: center; justify-content: center;
  margin: 0 0 22px;
}
.brand { display: inline-flex; align-items: center; justify-content: center; text-decoration: none; }\n.brand-logo { display: block; width: min(100%, 340px); height: auto; }
.brand-mark {
  width: 42px; height: 42px; display: grid; place-items: center;
  border-radius: 14px; color: #55330e;
  background: linear-gradient(145deg, #ffe58d, #ffbd57);
  box-shadow: 0 5px 14px rgba(202,128,34,.16);
}
.brand-name { font-size: 21px; font-weight: 850; letter-spacing: -1px; }
.brand-name span { color: var(--orange-dark); }
.card {
  position: relative; overflow: hidden;
  padding: clamp(27px, 6vw, 42px);
  border: 1px solid rgba(232,216,190,.85);
  border-radius: 25px;
  background: rgba(255,255,255,.94);
  box-shadow: 0 22px 65px rgba(69,52,25,.09), 0 3px 10px rgba(69,52,25,.04);
  text-align: center;
}
.card::before {
  content: ""; position: absolute; inset: 0 0 auto; height: 6px;
  background: linear-gradient(90deg, #ffd76a, #f39a32, #ffcf65);
}
.eyebrow {
  display: inline-flex; align-items: center; gap: 7px;
  padding: 7px 11px; margin: 3px 0 18px;
  border-radius: 999px; background: #fff5df; color: #96601e;
  font-size: 11px; font-weight: 800; letter-spacing: .09em; text-transform: uppercase;
}
h1 { margin: 0; font-size: clamp(27px, 6vw, 34px); line-height: 1.12; letter-spacing: -1.2px; }
.message { max-width: 390px; margin: 14px auto 24px; color: var(--muted); font-size: 15px; line-height: 1.7; }
.actions { display: grid; gap: 11px; margin-top: 25px; }
.btn {
  min-height: 53px; display: flex; align-items: center; justify-content: center; gap: 10px;
  padding: 14px 18px; border: 1px solid transparent; border-radius: 14px;
  font: inherit; font-size: 14px; font-weight: 800; text-decoration: none;
  transition: transform .18s ease, box-shadow .18s ease, background .18s ease;
}
.btn:hover { transform: translateY(-2px); }
.btn:focus-visible, .brand:focus-visible, .footer a:focus-visible { outline: 3px solid #e7a13c; outline-offset: 3px; }
.primary {
  color: #38240d; background: linear-gradient(135deg, #ffdf7c, #ffbd58);
  box-shadow: 0 7px 17px rgba(224,151,49,.22);
}
.primary:hover { box-shadow: 0 10px 22px rgba(224,151,49,.3); }
.secondary { color: #41495a; background: #fff; border-color: #e8e3d9; }
.secondary:hover { background: #fffaf0; border-color: #e8c98d; }
.note {
  display: flex; align-items: flex-start; gap: 10px; text-align: left;
  margin-top: 22px; padding: 13px 14px; border-radius: 13px;
  background: #fffaf0; color: #777064; font-size: 12px; line-height: 1.55;
}
.note strong { color: #55452d; }
.error {
  margin-top: 17px; padding: 13px 15px; border: 1px solid #f4cccc;
  border-radius: 12px; background: #fff4f2; color: #9b3430;
  font-size: 13px; line-height: 1.55; overflow-wrap: anywhere;
}
.footer { margin: 20px 0 0; text-align: center; color: #8a867d; font-size: 12px; line-height: 1.8; }
.footer a { color: #9a641f; font-weight: 700; text-decoration: none; }
.footer a:hover { text-decoration: underline; }
@media (max-width: 420px) {
  body { padding: 20px 13px; }
  .card { border-radius: 20px; }
  .brand-logo { width: min(100%, 300px); }
}
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { transition: none !important; } }
</style>
</head>
<body>
<div class="shell">
  <header class="topbar">
    <a class="brand" href="https://truelearners.org" aria-label="TrueLearners home"><img class="brand-logo" src="data:image/webp;base64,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" alt="TrueLearners logo"></a>
  </header>
  <main class="card">
    <div class="eyebrow"><span aria-hidden="true">✦</span> TrueLearners Discord Server</div>
    <h1>Let's get you connected.</h1>
    <p class="message">{{ message }}</p>
    {% if show_buttons %}
    <div class="actions">
      <a class="btn primary" href="{{ url_for('start_verification') }}">
        <span aria-hidden="true">✓</span> Verify with Microsoft
      </a>
      <a class="btn secondary" href="{{ url_for('start_interest') }}">
        <span aria-hidden="true">＋</span> I'm Interested
      </a>
    </div>
    <div class="note">
      <span aria-hidden="true">🔒</span>
      <span><strong>Your account, your access.</strong><br>Choose Microsoft verification if you have a @truelearners.org account, or register your interest to access the community's introductory channels.</span>
    </div>
    {% endif %}
    {% if error %}<div class="error" role="alert">{{ error }}</div>{% endif %}
  </main>
  <footer class="footer">
    A community built around learning and growing together.<br>
    <a href="https://truelearners.org">Visit truelearners.org</a>
    <span aria-hidden="true"> · </span> TrueLearners Discord Server
  </footer>
</div>
</body>
</html>
"""


def page(message, show_buttons=False, error=None, status=200):
    return (
        render_template_string(
            PAGE, message=message, show_buttons=show_buttons, error=error
        ),
        status,
    )


@app.get("/")
def home():
    return page(
        "Welcome! Verify your TrueLearners account to access member channels, or register your interest in joining.",
        True,
    )


@app.get("/start")
def start_verification():
    session.clear()
    session["purpose"] = "verify"
    session["discord_state"] = secrets.token_urlsafe(32)
    return redirect(discord_oauth_url(session["discord_state"]))


@app.get("/interest")
def start_interest():
    session.clear()
    session["purpose"] = "interest"
    session["discord_state"] = secrets.token_urlsafe(32)
    return redirect(discord_oauth_url(session["discord_state"]))


@app.get("/discord/callback")
def discord_callback():
    if request.args.get("error"):
        return page(
            "Discord sign-in was cancelled. You can try again.",
            True,
            request.args.get("error"),
            400,
        )
    if not secrets.compare_digest(
        request.args.get("state", ""), session.get("discord_state", "")
    ):
        return page("The sign-in session expired. Please start again.", True, "Security check failed.", 400)

    token_response = requests.post(
        f"{DISCORD_API}/oauth2/token",
        data={
            "client_id": DISCORD_CLIENT_ID,
            "client_secret": DISCORD_CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": request.args.get("code", ""),
            "redirect_uri": DISCORD_REDIRECT_URI,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=15,
    )
    token_response.raise_for_status()
    access_token = token_response.json()["access_token"]
    identity = requests.get(
        f"{DISCORD_API}/users/@me",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=15,
    )
    identity.raise_for_status()
    discord_user = identity.json()
    session["discord_user_id"] = discord_user["id"]
    session.pop("discord_state", None)

    if session.get("purpose") == "interest":
        try:
            set_member_role(
                discord_user["id"], INTERESTED_ROLE_ID, UNVERIFIED_ROLE_ID
            )
        except ValueError as exc:
            return page(
                "Join the TrueLearners Discord server first, then try again.",
                True,
                str(exc),
                403,
            )
        session.clear()
        return page(
            "You're registered as interested! You now have access to the limited community channels."
        )

    session["microsoft_state"] = secrets.token_urlsafe(32)
    auth_url = microsoft_client().get_authorization_request_url(
        scopes=["email"],
        state=session["microsoft_state"],
        redirect_uri=MICROSOFT_REDIRECT_URI,
        prompt="select_account",
    )
    return redirect(auth_url)


@app.get("/microsoft/callback")
def microsoft_callback():
    if request.args.get("error"):
        return page(
            "Microsoft sign-in was cancelled or could not be completed.",
            True,
            request.args.get("error_description", request.args.get("error")),
            400,
        )
    if not secrets.compare_digest(
        request.args.get("state", ""), session.get("microsoft_state", "")
    ):
        return page("The sign-in session expired. Please start again.", True, "Security check failed.", 400)
    if not session.get("discord_user_id"):
        return page(
            "Your Discord session is missing. Please start again.",
            True,
            "Discord identity was not found.",
            400,
        )

    result = microsoft_client().acquire_token_by_authorization_code(
        request.args.get("code", ""),
        scopes=["email"],
        redirect_uri=MICROSOFT_REDIRECT_URI,
    )
    if "id_token_claims" not in result:
        return page(
            "Microsoft could not verify this account. Please try again.",
            True,
            result.get("error_description", "Sign-in failed."),
            401,
        )

    claims = result["id_token_claims"]
    tenant = str(claims.get("tid", "")).lower()
    email = (
        claims.get("preferred_username") or claims.get("email") or ""
    ).strip().lower()
    if tenant != MICROSOFT_TENANT_ID.lower():
        return page(
            "This Microsoft account is not part of the TrueLearners organization.",
            True,
            "Organization check failed.",
            403,
        )
    if not email.endswith("@truelearners.org"):
        return page(
            "Please sign in with your @truelearners.org account.",
            True,
            "Email domain check failed.",
            403,
        )

    try:
        set_member_role(
            session["discord_user_id"], MEMBER_ROLE_ID, UNVERIFIED_ROLE_ID
        )
        remove_interested = requests.delete(
            f"{DISCORD_API}/guilds/{DISCORD_GUILD_ID}/members/{session['discord_user_id']}/roles/{INTERESTED_ROLE_ID}",
            headers=discord_headers(),
            timeout=15,
        )
        if remove_interested.status_code not in (204, 404):
            remove_interested.raise_for_status()
    except ValueError as exc:
        return page(
            "We couldn't find your Discord membership. Join the server and try again.",
            True,
            str(exc),
            403,
        )

    session.clear()
    return page(
        "Verification successful! Your Verified Member role has been assigned. Welcome to TrueLearners!"
    )



@app.get("/outlook/callback")
def outlook_callback():
    if not OUTLOOK_ENABLED:
        return page("Outlook calendar connections are not configured yet.", error="Please contact a TrueLearners administrator.", status=503)
    if request.args.get("error"):
        return page("Outlook connection was cancelled or could not be completed.", error=request.args.get("error_description", request.args.get("error")), status=400)
    try:
        state_result = storage_request("state_take", "0", state=request.args.get("state", ""))
    except Exception as exc:
        print("Outlook OAuth state lookup failed: " + type(exc).__name__)
        return page("We couldn't verify this Outlook connection. Please start again with /connectcalendar.", error="Security check failed.", status=503)
    if not state_result.get("found"):
        return page("This Outlook connection link expired or was already used. Please start again with /connectcalendar.", error="Security check failed.", status=400)
    discord_user_id = state_result["discord_user_id"]
    cache = msal.SerializableTokenCache()
    result = outlook_client(cache).acquire_token_by_authorization_code(
        request.args.get("code", ""),
        scopes=OUTLOOK_SCOPES,
        redirect_uri=OUTLOOK_REDIRECT_URI,
    )
    if "access_token" not in result:
        print("Outlook authorization failed: " + str(result.get("error")) + " " + str(result.get("error_description", ""))[:500])
        return page("Microsoft couldn't connect your Outlook calendar. Please try /connectcalendar again.", error="Microsoft sign-in or permission was not completed.", status=401)
    claims = result.get("id_token_claims", {})
    account_email = (claims.get("preferred_username") or claims.get("email") or "").strip().lower() or "Microsoft account"
    try:
        storage_request(
            "connection_put", discord_user_id,
            encrypted_cache=encrypt_token_cache(cache.serialize()),
            account_email=account_email,
        )
    except Exception as exc:
        print("Outlook token storage failed: " + type(exc).__name__)
        return page("We couldn't safely save your Outlook connection. Please try again later.", error="Secure storage is unavailable.", status=503)
    return page("Your Outlook calendar is now connected to your Discord account. You can close this page and return to Discord.")


@app.get("/health")
def health():
    return {"status": "ok", "service": "TrueLearners Verify"}


def zoom_access_token():
    response = requests.post(
        "https://zoom.us/oauth/token",
        params={"grant_type": "account_credentials", "account_id": ZOOM_ACCOUNT_ID},
        auth=(ZOOM_CLIENT_ID, ZOOM_CLIENT_SECRET),
        timeout=20,
    )
    response.raise_for_status()
    token_data = response.json()
    print(f"Zoom token granted scopes: {token_data.get('scope', '(not returned)')}")
    return token_data["access_token"]


def get_zoom_meetings():
    token = zoom_access_token()
    response = requests.get(
        f"https://api.zoom.us/v2/users/{ZOOM_USER_ID}/meetings",
        headers={"Authorization": f"Bearer {token}"},
        params={"type": "scheduled", "page_size": 100},
        timeout=20,
    )
    response.raise_for_status()
    return response.json().get("meetings", [])


def get_hcb_transactions():
    url = "https://hcb.hackclub.com/api/v3/organizations/" + HCB_ORGANIZATION_ID + "/transactions.json"
    response = requests.get(url, headers={"Accept": "application/json"}, timeout=20)
    response.raise_for_status()
    payload = response.json()
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("transactions", "results", "data"):
            if isinstance(payload.get(key), list):
                return payload[key]
    raise RuntimeError("Unexpected HCB transactions response.")


def get_hcb_feed_entries():
    import xml.etree.ElementTree as ET
    response = requests.get(HCB_FEED_URL, timeout=20)
    response.raise_for_status()
    root = ET.fromstring(response.content)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    entries = []
    for entry in root.findall("a:entry", ns):
        link = entry.find("a:link", ns)
        summary = entry.find("a:summary", ns)
        content = entry.find("a:content", ns)
        entries.append({
            "id": (entry.findtext("a:id", default="", namespaces=ns)).strip(),
            "title": (entry.findtext("a:title", default="New announcement", namespaces=ns)).strip(),
            "url": link.get("href", "") if link is not None else "",
            "summary": (summary.text if summary is not None else content.text if content is not None else "") or "",
        })
    return entries


def format_hcb_transaction(item):
    kind = str(item.get("type") or "transaction").replace("_", " ").title()
    cents = item.get("amount_cents")
    amount = (chr(36) + format(int(cents) / 100, ",.2f")) if cents is not None else "Not provided"
    memo = discord.utils.escape_markdown(str(item.get("memo") or kind))[:300]
    date = str(item.get("date") or item.get("created_at") or "Not provided")
    status = "Pending" if item.get("pending") else "Posted"
    return "@everyone\n**New TrueLearners HCB " + kind + "**\n**Amount:** " + amount + "\n**Details:** " + memo + "\n**Date:** " + date + "\n**Status:** " + status


def get_moodle_courses():
    """Fetch courses visible to the configured Moodle web-service account."""
    response = requests.get(
        f"{MOODLE_URL}/webservice/rest/server.php",
        params={
            "wstoken": MOODLE_TOKEN,
            "wsfunction": "core_course_get_courses",
            "moodlewsrestformat": "json",
        },
        timeout=25,
    )
    response.raise_for_status()
    data = response.json()
    if isinstance(data, dict) and data.get("exception"):
        raise RuntimeError(data.get("message", "Moodle returned an API error."))
    if not isinstance(data, list):
        raise RuntimeError("Moodle returned an unexpected course list.")
    return [
        course for course in data
        if int(course.get("id", 0) or 0) > 1 and course.get("visible", 1)
    ]


def clean_course_description(value: str, limit: int = 900):
    """Convert Moodle's HTML course summary into short plain text."""
    plain = unescape(re.sub(r"<[^>]*>", " ", value or ""))
    plain = re.sub(r"\s+", " ", plain).strip()
    return plain[:limit] + ("…" if len(plain) > limit else "")


def create_zoom_meeting(topic: str, duration: int):
    """Create an instant Zoom meeting and return its attendee and host links."""
    token = zoom_access_token()
    response = requests.post(
        f"https://api.zoom.us/v2/users/{ZOOM_USER_ID}/meetings",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json={
            "topic": topic,
            "type": 1,
            "duration": duration,
            "settings": {
                "join_before_host": False,
                "waiting_room": True,
                "host_video": False,
                "participant_video": False,
                "mute_upon_entry": True,
            },
        },
        timeout=25,
    )
    response.raise_for_status()
    meeting = response.json()
    if not meeting.get("join_url") or not meeting.get("start_url"):
        raise RuntimeError("Zoom did not return both attendee and host links.")
    return meeting


class VerifyBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.tree.add_command(app_commands.Command(
            name="z",
            description="Start an instant TrueLearners Zoom meeting",
            callback=self.start_zoom_meeting,
        ))
        self.tree.add_command(app_commands.Command(
            name="schedule",
            description="Show upcoming scheduled TrueLearners Zoom meetings",
            callback=self.show_schedule,
        ))
        self.tree.add_command(app_commands.Command(
            name="ping",
            description="Check whether the TrueLearners bot is responding",
            callback=self.ping,
        ))
        self.tree.add_command(app_commands.Command(
            name="courses",
            description="Browse courses offered by TrueLearners",
            callback=self.show_courses,
        ))
        self.tree.add_command(app_commands.Command(
            name="verify",
            description="Open the TrueLearners Discord verification page",
            callback=self.show_verify,
        ))
        self.tree.add_command(app_commands.Command(
            name="help",
            description="Show TrueLearners bot commands and access information",
            callback=self.show_help,
        ))
        self.tree.add_command(app_commands.Command(
            name="resources",
            description="Open TrueLearners learning resources",
            callback=self.show_resources,
        ))
        self.tree.add_command(app_commands.Command(
            name="okta",
            description="Open the TrueLearners Okta sign-in and app dashboard",
            callback=self.show_okta,
        ))
        self.tree.add_command(app_commands.Command(
            name="connectcalendar",
            description="Connect your own Outlook calendar",
            callback=self.connect_calendar,
        ))
        self.tree.add_command(app_commands.Command(
            name="disconnectcalendar",
            description="Disconnect your Outlook calendar",
            callback=self.disconnect_calendar,
        ))
        self.tree.add_command(app_commands.Command(
            name="connections",
            description="Check your personal account connections",
            callback=self.show_connections,
        ))
        self.zoom_reminder_task = None
        self.hcb_activity_task = None
        self.announcement_feed_task = None
        self.seen_hcb_transaction_ids = set()
        self.seen_announcement_ids = set()
        self.hcb_initialized = False
        self.feed_initialized = False
        self.commands_synced = False

    async def on_ready(self):
        print(f"Discord bot logged in as {self.user}")
        if not self.commands_synced:
            try:
                guild_object = discord.Object(id=int(DISCORD_GUILD_ID))
                self.tree.copy_global_to(guild=guild_object)
                await self.tree.sync(guild=guild_object)
                self.commands_synced = True
                print("Synced TrueLearners commands: /z, /schedule, /courses, /verify, /help, /resources, /okta, /connectcalendar, /disconnectcalendar, and /connections.")
            except Exception as exc:
                print(f"Could not sync /z command: {type(exc).__name__}: {exc}")
        await self.ensure_verify_channel()
        if HCB_ORGANIZATION_ID and HCB_FINANCE_CHANNEL_ID and self.hcb_activity_task is None:
            self.hcb_activity_task = asyncio.create_task(self.hcb_activity_loop())
        elif not (HCB_ORGANIZATION_ID and HCB_FINANCE_CHANNEL_ID):
            print("HCB transaction alerts disabled: configure HCB_ORGANIZATION_ID and HCB_FINANCE_CHANNEL_ID.")
        if ANNOUNCEMENTS_CHANNEL_ID and self.announcement_feed_task is None:
            self.announcement_feed_task = asyncio.create_task(self.announcement_feed_loop())
        elif not ANNOUNCEMENTS_CHANNEL_ID:
            print("HCB announcement alerts disabled: configure ANNOUNCEMENTS_CHANNEL_ID.")
        if ZOOM_ENABLED and self.zoom_reminder_task is None:
            self.zoom_reminder_task = asyncio.create_task(self.zoom_reminder_loop())
        elif not ZOOM_ENABLED:
            print("Zoom reminders disabled: configure ZOOM_ACCOUNT_ID, ZOOM_CLIENT_ID, and ZOOM_CLIENT_SECRET.")

    def is_verified(self, interaction: discord.Interaction) -> bool:
        """Check the live Discord role on every protected command invocation."""
        if interaction.guild_id != int(DISCORD_GUILD_ID):
            return False
        roles = getattr(interaction.user, "roles", ())
        return any(getattr(role, "id", None) == int(MEMBER_ROLE_ID) for role in roles)

    async def require_verified(self, interaction: discord.Interaction) -> bool:
        if self.is_verified(interaction):
            return True
        message = (
            "This command is for Verified Members. Use /verify to complete "
            "TrueLearners verification first. Interested and Unverified members "
            "can use /verify, /help, and /resources."
        )
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
        return False

    async def show_verify(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            f"Start or finish TrueLearners Discord verification here: {PUBLIC_BASE_URL}",
            ephemeral=True,
        )

    async def show_help(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            "**TrueLearners bot commands**\n"
            "**Everyone:** /verify, /help, /resources\n"
            "**Verified Members:** /z, /schedule, /courses, /okta, /ping, /connectcalendar, /disconnectcalendar, /connections\n"
            "Use /verify if you still need access. Okta sign-in and MFA are handled by Okta.",
            ephemeral=True,
        )

    async def show_resources(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            "**TrueLearners resources**\n"
            "Website and learning platform: https://truelearners.org\n"
            "Use /courses to browse the current Moodle course catalog (Verified Members).",
            ephemeral=True,
        )

    async def show_okta(self, interaction: discord.Interaction):
        if not await self.require_verified(interaction):
            return
        dashboard_url = f"{OKTA_ORG_URL}/app/UserHome"
        await interaction.response.send_message(
            "**TrueLearners Okta**\n"
            f"[Open your Okta app dashboard]({dashboard_url})\n"
            "If you already have an active Okta session, Okta may sign you in automatically. "
            "Otherwise, sign in through Okta and complete any required MFA.",
            ephemeral=True,
        )


    async def connect_calendar(self, interaction: discord.Interaction):
        if not await self.require_verified(interaction):
            return
        if not OUTLOOK_ENABLED:
            await interaction.response.send_message("Personal Outlook calendar connections aren't configured yet. Please ask a TrueLearners administrator to finish setup.", ephemeral=True)
            return
        try:
            state = secrets.token_urlsafe(32)
            storage_request("state_put", str(interaction.user.id), state=state, expires_at=int(datetime.now(timezone.utc).timestamp()) + 600)
            auth_url = outlook_client().get_authorization_request_url(
                scopes=OUTLOOK_SCOPES, state=state, redirect_uri=OUTLOOK_REDIRECT_URI, prompt="select_account"
            )
        except Exception as exc:
            print("Outlook connect link failed: " + type(exc).__name__)
            await interaction.response.send_message("I couldn't create your Outlook connection link right now. Please try again later.", ephemeral=True)
            return
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Connect my Outlook calendar", style=discord.ButtonStyle.link, url=auth_url))
        await interaction.response.send_message(
            "Connect the Microsoft account whose **own calendar** should receive events. "
            "TrueLearners requests permission to create calendar events, not read your email. "
            "You can disconnect it any time with /disconnectcalendar.",
            view=view, ephemeral=True,
        )

    async def disconnect_calendar(self, interaction: discord.Interaction):
        if not await self.require_verified(interaction):
            return
        if not OUTLOOK_ENABLED:
            await interaction.response.send_message("Outlook connections aren't configured.", ephemeral=True)
            return
        try:
            storage_request("connection_delete", str(interaction.user.id))
        except Exception as exc:
            print("Outlook disconnect failed: " + type(exc).__name__)
            await interaction.response.send_message("I couldn't disconnect your calendar right now. Please try again later.", ephemeral=True)
            return
        await interaction.response.send_message("Your Outlook connection and saved meeting links have been removed from TrueLearners storage.", ephemeral=True)

    async def show_connections(self, interaction: discord.Interaction):
        if not await self.require_verified(interaction):
            return
        if not OUTLOOK_ENABLED:
            await interaction.response.send_message("Outlook connections aren't configured yet.", ephemeral=True)
            return
        try:
            connection = storage_request("connection_get", str(interaction.user.id)).get("connection")
        except Exception as exc:
            print("Outlook connection status failed: " + type(exc).__name__)
            await interaction.response.send_message("I couldn't check your connections right now.", ephemeral=True)
            return
        if connection:
            await interaction.response.send_message(
                "**Outlook calendar:** Connected (" + connection.get("account_email", "Microsoft account") + ")\\n"
                "Use /disconnectcalendar to remove the connection.", ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                "**Outlook calendar:** Not connected\\nUse /connectcalendar when you want /z to add meetings to your calendar.", ephemeral=True,
            )

    async def ping(self, interaction: discord.Interaction):
        """Quick interaction health check; does not call Zoom or Moodle."""
        if not await self.require_verified(interaction):
            return
        await interaction.response.send_message(
            "Pong! TrueLearners bot is responding.",
            ephemeral=True,
        )

    async def show_schedule(self, interaction: discord.Interaction):
        if not await self.require_verified(interaction):
            return
        if interaction.guild_id != int(DISCORD_GUILD_ID):
            await interaction.response.send_message(
                "This command is only available in the TrueLearners server.",
                ephemeral=True,
            )
            return
        if not ZOOM_ENABLED:
            await interaction.response.send_message(
                "Zoom isn't connected yet. Please ask an admin to configure the Zoom credentials in Render.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(thinking=True)
        try:
            meetings = await asyncio.to_thread(get_zoom_meetings)
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            body = exc.response.text[:1500] if exc.response is not None else str(exc)
            print(f"Zoom schedule lookup failed with HTTP {status}; response: {body}")
            await interaction.followup.send(
                "I couldn't retrieve the Zoom schedule. Please check the Zoom meeting-read permission.",
                ephemeral=True,
            )
            return
        except Exception as exc:
            print(f"Zoom schedule lookup failed: {type(exc).__name__}: {exc}")
            await interaction.followup.send(
                "I couldn't retrieve the schedule right now. Please try again later.",
                ephemeral=True,
            )
            return

        now = datetime.now(timezone.utc)
        upcoming = []
        for meeting in meetings:
            raw_start = meeting.get("start_time")
            if not raw_start:
                continue
            try:
                start = datetime.fromisoformat(raw_start.replace("Z", "+00:00"))
                if start.tzinfo is None:
                    start = start.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if start >= now:
                upcoming.append((start, meeting))
        upcoming.sort(key=lambda item: item[0])

        if not upcoming:
            await interaction.followup.send("There are no upcoming scheduled Zoom meetings.")
            return

        embed = discord.Embed(
            title="Upcoming TrueLearners Meetings",
            description="Scheduled Zoom meetings, sorted by start time.",
            color=discord.Color.orange(),
        )
        for start, meeting in upcoming[:10]:
            topic = discord.utils.escape_markdown(
                meeting.get("topic") or "TrueLearners Zoom Meeting"
            )
            unix_time = int(start.timestamp())
            duration = meeting.get("duration", "N/A")
            join_url = meeting.get("join_url")
            value = (
                f"When: <t:{unix_time}:F> (<t:{unix_time}:R>)\n"
                f"Duration: {duration} minutes"
            )
            if join_url:
                value += f"\n[Join meeting]({join_url})"
            embed.add_field(name=topic[:256], value=value[:1024], inline=False)
        if len(upcoming) > 10:
            embed.set_footer(text=f"Showing the next 10 of {len(upcoming)} upcoming meetings.")
        await interaction.followup.send(embed=embed)

    async def show_courses(self, interaction: discord.Interaction):
        if not await self.require_verified(interaction):
            return
        if interaction.guild_id != int(DISCORD_GUILD_ID):
            await interaction.response.send_message(
                "This command is only available in the TrueLearners server.",
                ephemeral=True,
            )
            return
        if not MOODLE_ENABLED:
            await interaction.response.send_message(
                "Moodle isn't connected yet. An admin needs to set MOODLE_URL and MOODLE_TOKEN in Render.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(thinking=True)
        try:
            courses = await asyncio.to_thread(get_moodle_courses)
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            print(f"Moodle course lookup failed with HTTP {status}: {exc}")
            await interaction.followup.send(
                "I couldn't retrieve the Moodle courses. Please check the web-service token and course permissions.",
                ephemeral=True,
            )
            return
        except Exception as exc:
            print(f"Moodle course lookup failed: {type(exc).__name__}: {exc}")
            await interaction.followup.send(
                "I couldn't retrieve the courses right now. Please try again later.",
                ephemeral=True,
            )
            return

        if not courses:
            await interaction.followup.send("There are no visible courses available in Moodle right now.")
            return

        embed = discord.Embed(
            title="TrueLearners Courses",
            description="Courses currently visible in the TrueLearners Moodle catalog.",
            color=discord.Color.orange(),
        )
        for course in courses[:10]:
            name = discord.utils.escape_markdown(
                course.get("fullname") or course.get("shortname") or "Untitled course"
            )
            description = clean_course_description(course.get("summary", ""))
            value = description or "Open the course page to see its details."
            value += f"\n[Open course]({MOODLE_URL}/course/view.php?id={int(course['id'])})"
            embed.add_field(name=name[:256], value=value[:1024], inline=False)
        if len(courses) > 10:
            embed.set_footer(text=f"Showing 10 of {len(courses)} visible courses.")
        await interaction.followup.send(embed=embed)

    async def start_zoom_meeting(
        self,
        interaction: discord.Interaction,
        topic: app_commands.Range[str, 1, 100] = "TrueLearners Meeting",
        duration: app_commands.Range[int, 15, 240] = 60,
    ):
        if not await self.require_verified(interaction):
            return
        if interaction.guild_id != int(DISCORD_GUILD_ID):
            await interaction.response.send_message(
                "This command is only available in the TrueLearners server.",
                ephemeral=True,
            )
            return
        if not ZOOM_ENABLED:
            await interaction.response.send_message(
                "Zoom is not connected yet. The admins need to add the Zoom credentials in Render.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(thinking=True)
        try:
            meeting = await asyncio.to_thread(create_zoom_meeting, topic, duration)
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            print(f"Zoom meeting creation failed with HTTP {status}: {exc}")
            await interaction.followup.send(
                "I couldn't create the Zoom meeting. Please check the Zoom app's meeting-write permission and account setup.",
                ephemeral=True,
            )
            return
        except Exception as exc:
            print(f"Zoom meeting creation failed: {type(exc).__name__}: {exc}")
            await interaction.followup.send(
                "I couldn't create the Zoom meeting right now. Please try again in a moment.",
                ephemeral=True,
            )
            return

        join_url = meeting["join_url"]
        host_url = meeting["start_url"]
        meeting_id = meeting.get("id", "N/A")
        calendar_status = ""
        if OUTLOOK_ENABLED:
            try:
                calendar_result = await asyncio.to_thread(
                    create_outlook_calendar_event, str(interaction.user.id), meeting, topic, duration
                )
                calendar_status = "\n**Outlook calendar:** Added to " + calendar_result[1] + "."
            except RuntimeError as exc:
                calendar_status = "\n**Outlook calendar:** " + str(exc)
            except requests.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else "unknown"
                print("Outlook event creation failed with HTTP " + str(status))
                calendar_status = "\n**Outlook calendar:** Zoom worked, but the calendar event could not be added. Reconnect with /connectcalendar."
            except Exception as exc:
                print("Outlook event creation failed: " + type(exc).__name__)
                calendar_status = "\n**Outlook calendar:** Zoom worked, but the calendar event could not be added. Try /connections."
        else:
            calendar_status = "\n**Outlook calendar:** Not configured yet."

        public_message = (
            f"**Zoom meeting created: {discord.utils.escape_markdown(topic)}**\n"
            f"Meeting ID: {meeting_id}\n"
            f"Duration: {duration} minutes\n"
            f"**Join here:** {join_url}\n"
            f"The host link has been sent privately to {interaction.user.mention}."
            + calendar_status
        )
        await interaction.followup.send(public_message)
        try:
            await interaction.user.send(
                f"Your TrueLearners Zoom meeting is ready: **{topic}**\n\n"
                f"**Host/start link (private):** {host_url}\n\n"
                "Keep this link private. Anyone with it may be able to start the meeting as host. "
                "Share the regular attendee link in the server instead."
            )
        except discord.Forbidden:
            await interaction.followup.send(
                f"I couldn't DM you because your server DMs are closed. Here is your private host link instead (only visible to you):\n{host_url}",
                ephemeral=True,
            )

    async def ensure_verify_channel(self):
        guild = self.get_guild(int(DISCORD_GUILD_ID))
        if guild is None:
            print("Configured Discord server not found; check DISCORD_GUILD_ID and bot membership.")
            return
        channel = guild.get_channel(int(VERIFY_CHANNEL_ID)) if VERIFY_CHANNEL_ID else discord.utils.get(guild.text_channels, name="verify")
        if channel is None:
            try:
                channel = await guild.create_text_channel("verify", reason="TrueLearners verification channel setup")
                print("Created #verify channel.")
            except discord.Forbidden:
                print("Cannot create #verify. Grant Manage Channels or create it manually.")
                return
        if not isinstance(channel, discord.TextChannel):
            print("VERIFY_CHANNEL_ID does not point to a text channel.")
            return
        try:
            async for message in channel.history(limit=30):
                if message.author == self.user and "TrueLearners verification portal" in message.content:
                    return
            view = discord.ui.View(timeout=None)
            view.add_item(discord.ui.Button(
                label="Open verification portal",
                style=discord.ButtonStyle.link,
                url=PUBLIC_BASE_URL,
            ))
            await channel.send(
                "**Welcome to the TrueLearners Discord Server!**\n"
                "To access the community, verify with your @truelearners.org account "
                "or register your interest using the portal below.\n\n"
                "TrueLearners verification portal",
                view=view,
            )
        except discord.Forbidden:
            print("Cannot post in #verify. Grant View Channel, Send Messages, and Read Message History.")

    async def hcb_activity_loop(self):
        await self.wait_until_ready()
        while not self.is_closed():
            try:
                items = await asyncio.to_thread(get_hcb_transactions)
                ids = {str(x.get("id")) for x in items if x.get("id")}
                if not self.hcb_initialized:
                    self.seen_hcb_transaction_ids.update(ids)
                    self.hcb_initialized = True
                    print("HCB transaction monitor initialized.")
                else:
                    fresh = [x for x in items if x.get("id") and str(x["id"]) not in self.seen_hcb_transaction_ids]
                    channel = self.get_channel(int(HCB_FINANCE_CHANNEL_ID)) or await self.fetch_channel(int(HCB_FINANCE_CHANNEL_ID))
                    for item in reversed(fresh):
                        await channel.send(format_hcb_transaction(item), allowed_mentions=discord.AllowedMentions(everyone=True))
                    self.seen_hcb_transaction_ids.update(ids)
            except Exception as exc:
                print("HCB transaction monitor error: " + type(exc).__name__ + ": " + str(exc))
            await asyncio.sleep(HCB_POLL_SECONDS)

    async def announcement_feed_loop(self):
        await self.wait_until_ready()
        while not self.is_closed():
            try:
                entries = await asyncio.to_thread(get_hcb_feed_entries)
                ids = {e["id"] or e["url"] or e["title"] for e in entries}
                if not self.feed_initialized:
                    self.seen_announcement_ids.update(ids)
                    self.feed_initialized = True
                    print("HCB announcement feed monitor initialized.")
                else:
                    fresh = [e for e in entries if (e["id"] or e["url"] or e["title"]) not in self.seen_announcement_ids]
                    channel = self.get_channel(int(ANNOUNCEMENTS_CHANNEL_ID)) or await self.fetch_channel(int(ANNOUNCEMENTS_CHANNEL_ID))
                    for entry in reversed(fresh):
                        title = discord.utils.escape_markdown(entry["title"])[:250]
                        message = "**📣 NEW ANNOUNCEMENT: " + title + "**"
                        summary = re.sub(r"<[^>]+>", " ", unescape(entry["summary"]))
                        summary = re.sub(r"\s+", " ", summary).strip()
                        if summary:
                            message += "\n" + summary[:700]
                        if entry["url"]:
                            message += "\n[Read announcement](" + entry["url"] + ")"
                        await channel.send(message)
                    self.seen_announcement_ids.update(ids)
            except Exception as exc:
                print("HCB announcement feed error: " + type(exc).__name__ + ": " + str(exc))
            await asyncio.sleep(HCB_POLL_SECONDS)

    async def zoom_reminder_loop(self):
        await self.wait_until_ready()
        while not self.is_closed():
            try:
                await self.send_zoom_reminders()
            except Exception as exc:
                print(f"Zoom reminder check failed: {type(exc).__name__}: {exc}")
            await asyncio.sleep(60)

    async def send_zoom_reminders(self):
        guild = self.get_guild(int(DISCORD_GUILD_ID))
        if guild is None:
            return
        channel = guild.get_channel(int(GENERAL_CHANNEL_ID)) if GENERAL_CHANNEL_ID else discord.utils.get(guild.text_channels, name="general")
        if channel is None:
            print("Zoom reminders: #general not found; set GENERAL_CHANNEL_ID or create #general.")
            return
        meetings = await asyncio.to_thread(get_zoom_meetings)
        now = datetime.now(timezone.utc)
        window_start = now + timedelta(minutes=ZOOM_REMINDER_MINUTES)
        window_end = window_start + timedelta(minutes=1, seconds=10)
        for meeting in meetings:
            raw_start = meeting.get("start_time")
            if not raw_start:
                continue
            try:
                start = datetime.fromisoformat(raw_start.replace("Z", "+00:00"))
                if start.tzinfo is None:
                    start = start.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if not (window_start <= start <= window_end):
                continue
            meeting_id = str(meeting.get("id", ""))
            marker = f"TL-ZOOM-MEETING:{meeting_id}:{raw_start}"
            already_sent = False
            async for msg in channel.history(limit=100):
                if msg.author == self.user and marker in msg.content:
                    already_sent = True
                    break
            if already_sent:
                continue
            unix_time = int(start.timestamp())
            topic = discord.utils.escape_markdown(meeting.get("topic") or "TrueLearners Zoom Meeting")
            join_url = meeting.get("join_url")
            text = (
                f"**\U0001f4c5 TrueLearners meeting starts in {ZOOM_REMINDER_MINUTES} minutes!**\n"
                f"**{topic}**\n"
                f"When: <t:{unix_time}:F> (<t:{unix_time}:R>)\n"
                + (f"Join Zoom: {join_url}\n" if join_url else "")
                + f"\n||{marker}||"
            )
            await channel.send(text)

    async def on_member_join(self, member: discord.Member):
        if str(member.guild.id) != str(DISCORD_GUILD_ID):
            return
        role = member.guild.get_role(int(UNVERIFIED_ROLE_ID))
        if role:
            try:
                await member.add_roles(role, reason="New member awaiting TrueLearners verification")
            except discord.Forbidden:
                print("Missing permission to assign Unverified role; check role hierarchy.")
        try:
            await member.send(
                "Welcome to TrueLearners! Please verify your organization account or register your interest here: "
                + PUBLIC_BASE_URL
            )
        except discord.Forbidden:
            print(f"Could not DM new member {member.id}; they may have DMs disabled.")


bot = VerifyBot()


def run_bot():
    bot.run(DISCORD_BOT_TOKEN)


# Gunicorn starts the Discord bot from its post_worker_init hook, after
# the Flask worker has finished loading. This keeps non-web startup work
# out of the web worker's import/startup path.
_bot_thread = None
_bot_thread_lock = threading.Lock()


def start_discord_bot():
    global _bot_thread
    if os.getenv("DISABLE_DISCORD_BOT", "false").lower() == "true":
        print("Discord bot disabled by DISABLE_DISCORD_BOT.")
        return
    with _bot_thread_lock:
        if _bot_thread is not None and _bot_thread.is_alive():
            return
        _bot_thread = threading.Thread(
            target=run_bot, daemon=True, name="discord-bot"
        )
        _bot_thread.start()
        print("Discord bot background thread started.")


@app.before_request
def start_discord_bot_after_http_request_arrives():
    # Gunicorn has already bound the web port before it can dispatch a request.
    # Start the Discord client lazily here so bot startup cannot delay port detection.
    start_discord_bot()


if __name__ == "__main__":
    start_discord_bot()
    port = int(os.getenv("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
