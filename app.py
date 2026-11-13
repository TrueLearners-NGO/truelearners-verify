import os
import secrets
import threading
from urllib.parse import urlencode

import discord
import msal
import requests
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

DISCORD_API = "https://discord.com/api/v10"
MICROSOFT_AUTHORITY = f"https://login.microsoftonline.com/{MICROSOFT_TENANT_ID}"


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
<meta name="description" content="Official TrueLearners community verification portal.">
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
.brand { display: inline-flex; align-items: center; gap: 10px; text-decoration: none; color: var(--ink); }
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
  .brand-name { font-size: 19px; }
}
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { transition: none !important; } }
</style>
</head>
<body>
<div class="shell">
  <header class="topbar">
    <a class="brand" href="https://truelearners.org" aria-label="TrueLearners home">
      <span class="brand-mark" aria-hidden="true">
        <svg width="25" height="25" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
          <path d="M3.5 5.5C6.7 4.4 9.5 5 12 7v13c-2.5-2-5.3-2.6-8.5-1.5v-13Z" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>
          <path d="M20.5 5.5C17.3 4.4 14.5 5 12 7v13c2.5-2 5.3-2.6 8.5-1.5v-13Z" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>
          <path d="M7 9.5c1.2-.1 2.2.2 3.1.8M7 13c1.2-.1 2.2.2 3.1.8m6.9-4.3c-1.2-.1-2.2.2-3.1.8m3.1 2.7c-1.2-.1-2.2.2-3.1.8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>
        </svg>
      </span>
      <span class="brand-name">true<span>learners</span></span>
    </a>
  </header>
  <main class="card">
    <div class="eyebrow"><span aria-hidden="true">✦</span> TrueLearners Community</div>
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
    <span aria-hidden="true"> · </span> Official verification portal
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
        scopes=["openid", "profile", "email"],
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
        scopes=["openid", "profile", "email"],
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


@app.get("/health")
def health():
    return {"status": "ok", "service": "TrueLearners Verify"}


class VerifyBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        super().__init__(intents=intents)

    async def on_ready(self):
        print(f"Discord bot logged in as {self.user}")

    async def on_member_join(self, member: discord.Member):
        if str(member.guild.id) != str(DISCORD_GUILD_ID):
            return
        role = member.guild.get_role(int(UNVERIFIED_ROLE_ID))
        if role:
            try:
                await member.add_roles(
                    role, reason="New member awaiting TrueLearners verification"
                )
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


# The bot runs in the same Render web process in this starter.
# Keep one web instance and one Gunicorn worker to avoid duplicate bot connections.
if os.getenv("DISABLE_DISCORD_BOT", "false").lower() != "true":
    threading.Thread(target=run_bot, daemon=True, name="discord-bot").start()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
