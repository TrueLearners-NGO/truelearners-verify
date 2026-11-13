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
<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TrueLearners Verify</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f6fa;color:#202433;font:16px Arial,sans-serif;display:grid;min-height:100vh;place-items:center;padding:24px}
main{background:white;width:min(100%,470px);padding:34px;border-radius:18px;box-shadow:0 12px 40px #17203312;text-align:center}
h1{margin:0 0 10px;font-size:27px}p{line-height:1.55;color:#5d6473}.sub{font-size:13px;color:#737b89;margin-top:24px}
a.btn{display:block;text-decoration:none;padding:14px 18px;border-radius:10px;margin:12px 0;font-weight:700}
.primary{background:#5865f2;color:white}.secondary{border:1px solid #d8dce5;color:#303746}.mark{font-size:38px;margin-bottom:12px}.error{background:#fff0f0;color:#a52b2b;padding:12px;border-radius:9px}
</style></head><body><main><div class="mark">📚</div><h1>TrueLearners</h1><p>{{ message }}</p>
{% if show_buttons %}<a class="btn primary" href="{{ url_for('start_verification') }}">Verify with Microsoft</a><a class="btn secondary" href="{{ url_for('start_interest') }}">I'm Interested</a>{% endif %}
{% if error %}<div class="error">{{ error }}</div>{% endif %}<div class="sub">Official TrueLearners community verification</div></main></body></html>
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
