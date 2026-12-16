# Cloudflare Worker secrets required before enabling the bot

Set these as Worker secrets (never commit values):

- DISCORD_BOT_TOKEN
- DISCORD_PUBLIC_KEY
- DISCORD_CLIENT_ID
- DISCORD_GUILD_ID
- DISCORD_REDIRECT_URI (OAuth portal flow; configure Discord Developer Portal to https://verify.truelearners.org/discord/callback if that route is enabled)
- MEMBER_ROLE_ID
- UNVERIFIED_ROLE_ID
- INTERESTED_ROLE_ID
- ZOOM_ACCOUNT_ID
- ZOOM_CLIENT_ID
- ZOOM_CLIENT_SECRET
- ZOOM_USER_ID (optional; defaults to me)
- MOODLE_URL
- MOODLE_TOKEN
- PUBLIC_BASE_URL (https://verify.truelearners.org)
- OKTA_ORG_URL (optional; defaults to truelearners.okta.com)
- ADMIN_SETUP_TOKEN (generate a long random value)

Microsoft calendar OAuth still needs its separate Microsoft client ID/secret/tenant ID, exact redirect URI, and the existing TOKEN_ENCRYPTION_KEY. The current first-pass Worker preserves the existing D1 database and does not delete Outlook records, but Outlook connect/disconnect commands remain portal-only until that OAuth/storage adapter is ported and tested.

After setting secrets:
1. Set Discord Developer Portal > Interactions Endpoint URL to https://verify.truelearners.org/discord/interactions
2. Run POST https://verify.truelearners.org/admin/register-commands with Authorization: Bearer <ADMIN_SETUP_TOKEN>
3. Run POST https://verify.truelearners.org/admin/start-gateway with the same header
4. Enable the Server Members Intent in the Discord Developer Portal.
