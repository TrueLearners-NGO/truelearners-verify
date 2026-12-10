# TrueLearners Verify

A small Flask + discord.py service that links a Discord user to a single-tenant Microsoft Entra sign-in, then assigns Discord roles.

## Important behavior

- New server members receive `Unverified` and a DM with the portal URL.
- **Verify with Microsoft** first identifies the Discord user, then signs in through the configured Microsoft tenant. The ID token is validated by MSAL; the `tid` claim must match `MICROSOFT_TENANT_ID`, and the sign-in username must end in `@truelearners.org`.
- Successful verification adds `Verified Member`, removes `Unverified`, and removes `Interested` if present.
- **I'm Interested** identifies the Discord user and adds `Interested`, removing `Unverified`.
- The OAuth flow does not ask for Microsoft mailbox access. It requests only OpenID Connect identity scopes.

## Before deployment

1. Create a Discord application and bot in the Discord Developer Portal.
2. Enable the **Server Members Intent** for the bot.
3. Invite it to the TL server with `Manage Roles`, `View Channels`, `Send Messages`, `Read Message History`, and (if you want automatic #verify creation) `Manage Channels`. Put the bot's highest role above `Unverified`, `Interested`, and `Verified Member`.
4. Create these roles and copy their IDs: `Unverified`, `Interested`, `Verified Member`.
5. Create a Microsoft Entra app registration. Select **Accounts in this organizational directory only** (single tenant). Add a Web redirect URI matching `MICROSOFT_REDIRECT_URI`. Create a client secret and record the tenant ID, client ID, and secret value.
6. In the Discord application's OAuth2 settings, add the exact `DISCORD_REDIRECT_URI`.
7. Deploy this folder to Render as a Web Service. Set every variable in `.env.example` in Render's environment settings. Use the same exact Render hostname in `PUBLIC_BASE_URL`, `DISCORD_REDIRECT_URI`, and `MICROSOFT_REDIRECT_URI`.
8. In Discord, set the server's default permissions so `@everyone` and `Unverified` can only see the verification/welcome channel. Give `Interested` access only to the limited community channels. Give `Verified Member` the normal member permissions. Keep staff/board channels restricted to their separate roles.

## Discord channel setup

- The bot looks for a text channel named `#verify`; if it cannot find one, it attempts to create it. It posts one portal message and checks recent history before posting again.
- The bot looks for `#general` for Zoom reminders. You can set `GENERAL_CHANNEL_ID` and `VERIFY_CHANNEL_ID` in Render to target exact channels.
- The bot needs `Manage Channels` only if you want it to create `#verify`. It also needs `View Channel`, `Send Messages`, and `Read Message History` in both channels.


## Discord bot commands and access

The bot syncs these commands to the TrueLearners server:

- `/verify`, `/help`, and `/resources` are available to everyone, including Interested and Unverified members.
- `/z`, `/schedule`, `/courses`, `/okta`, `/ping`, `/connectcalendar`, `/disconnectcalendar`, and `/connections` require the live `Verified Member` role. The bot checks this role when each command is run.

`/okta` opens the TrueLearners Okta end-user app dashboard. Okta may reuse an existing sign-in session; otherwise, the member signs in through Okta and completes any required MFA. The bot never handles Okta passwords or MFA codes. The destination defaults to `https://truelearners.okta.com`; optionally set `OKTA_ORG_URL` if the organization URL changes.

## Zoom meeting reminders

Set up a Zoom **Server-to-Server OAuth** app for the shared TrueLearners Zoom account. Grant both `meeting:read:meeting:admin` (to list scheduled meetings) and `meeting:write:meeting:admin` (to create meetings), activate the app, then add its Account ID, Client ID, and Client Secret to Render as `ZOOM_ACCOUNT_ID`, `ZOOM_CLIENT_ID`, and `ZOOM_CLIENT_SECRET`. Set `ZOOM_USER_ID=me` if the shared Zoom account itself owns the meetings, or set it to the account's Zoom user ID. The bot checks scheduled meetings every minute and posts in `#general` 15 minutes before start. Change `ZOOM_REMINDER_MINUTES` to adjust the lead time. Members can also use `/z` in the TrueLearners server to create an instant Zoom meeting. The attendee link appears in the channel, while the host/start link is sent by DM to the person who ran the command. `/z` accepts an optional topic and duration (15–240 minutes; default 60). Keep the host link private. Reminders are deduplicated by checking recent bot messages in the channel. If the Zoom credentials are blank, Zoom features remain disabled and the Discord bot still runs.

## HCB transaction and announcement notifications

Set these Render environment variables:

- `HCB_ORGANIZATION_ID`: the TrueLearners HCB organization ID (the `org_...` value).
- `HCB_FINANCE_CHANNEL_ID`: Discord channel ID for `#finance-hcb`.
- `ANNOUNCEMENTS_CHANNEL_ID`: Discord channel ID for `#announcements`.
- `HCB_POLL_SECONDS` (optional): polling interval in seconds; defaults to 180 (minimum 60).

The HCB v3 transparency API is public and read-only, so the organization must have Transparency Mode enabled. No HCB API key is needed. The bot checks for new transactions and posts a summary in `#finance-hcb` with an `@everyone` mention. It intentionally does not include donor names or email addresses. The HCB Atom feed is checked separately; new entries are posted to `#announcements` with their title, summary, and link.

On the first successful check after a deployment/restart, the bot records existing transactions and feed entries as the baseline instead of reposting old activity. New entries are announced on later checks. The bot needs View Channel, Send Messages, and Read Message History is not required for these feed posts; Discord's mention permissions must also allow the bot to mention `@everyone` in `#finance-hcb`.


## Personal Outlook calendar integration

The bot can add a Zoom meeting created with `/z` to the **calendar of the member who ran the command**. Each member connects their own Microsoft account with `/connectcalendar`; `/connections` checks the link and `/disconnectcalendar` removes it. Calendar access is optional. If no calendar is connected, Zoom still creates the meeting and the bot reports that no calendar event was added.

The service uses Microsoft Graph delegated `User.Read` and `Calendars.ReadWrite` permissions. It does not use application-wide calendar access or read mailbox messages. OAuth state and encrypted MSAL token caches are stored in a private Cloudflare D1 database behind an authenticated Worker API. Token caches are encrypted with AES-GCM before they are stored in D1. The bot's host/start link remains private; the calendar event contains the attendee join link.

### Setup

1. In the existing Microsoft Entra app registration, add the **delegated** Microsoft Graph permissions `User.Read` and `Calendars.ReadWrite`. Grant admin consent if your tenant requires it.
2. Add the exact redirect URI `https://truelearners-verify.onrender.com/outlook/callback` as a **Web** redirect URI.
3. In Render, add `STORAGE_API_URL`, `STORAGE_API_KEY`, `TOKEN_ENCRYPTION_KEY`, and `OUTLOOK_REDIRECT_URI`. Use the private values provided by the administrator setup; never commit them to Git.
4. The Worker URL is `https://truelearners-discord-storage.polished-bar-73c4.workers.dev`. The D1 database is named `truelearners-discord-data`.

## Local development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Fill .env, then:
python app.py
```

The service listens on `http://localhost:10000` by default. For local OAuth testing, register matching localhost callback URLs with both providers and set `COOKIE_SECURE=false` locally.

## Render deployment notes

The included `render.yaml` describes a free web service. Free instances may sleep when idle, so the first request can take a little longer. The Discord bot shares the web process; if the service is stopped, the bot is offline too. For a production nonprofit server where reliable join events matter, use an always-on instance or a separate always-on bot worker. Do not run multiple web instances with this starter because each instance would start another Discord bot.

## Security notes

- Never commit `.env`, bot tokens, client secrets, or Flask secret keys.
- Do not post credentials in Discord or ChatGPT. Use Render's environment settings.
- The app checks the Microsoft tenant ID as well as the email domain. This is stronger than checking the email suffix alone.
- Keep the Discord bot's permissions limited to what it needs and keep its role below staff/admin roles.
- Discord verification does not store Microsoft passwords. Optional Outlook calendar connections store an encrypted MSAL token cache in Cloudflare D1 so the bot can refresh delegated calendar access. The bot does not request mailbox message, file, or password access.
- OAuth state tokens expire after 10 minutes and are single-use. Outlook token caches are encrypted with AES-GCM before being written to D1. Keep the Worker API key and token-encryption key private and rotate both if they are exposed.
