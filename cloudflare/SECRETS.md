# Cloudflare Worker setup

Add these under Workers & Pages → truelearners-verify-portal → Settings → Variables and Secrets. Mark credential values as **Secret**. Never commit or paste the values into GitHub/chat.

## Required secrets for Discord + verification
- FLASK_SECRET_KEY — long random signing key for the secure portal session cookie.
- DISCORD_CLIENT_ID
- DISCORD_CLIENT_SECRET
- DISCORD_BOT_TOKEN
- DISCORD_PUBLIC_KEY — Discord application's public key used to verify interaction signatures.
- DISCORD_GUILD_ID
- DISCORD_REDIRECT_URI — https://verify.truelearners.org/discord/callback
- MEMBER_ROLE_ID
- INTERESTED_ROLE_ID
- UNVERIFIED_ROLE_ID
- MICROSOFT_CLIENT_ID
- MICROSOFT_CLIENT_SECRET
- MICROSOFT_TENANT_ID
- CF_ACCESS_AUD — set in wrangler.toml; the Audience tag from the TrueLearners Verify Access application.
- CF_ACCESS_TEAM_DOMAIN — set in wrangler.toml; late-wave-c2d9.cloudflareaccess.com.
- PUBLIC_BASE_URL — https://verify.truelearners.org
- ADMIN_SETUP_TOKEN — long random admin-only setup token.

## Required for Zoom commands
- ZOOM_ACCOUNT_ID
- ZOOM_CLIENT_ID
- ZOOM_CLIENT_SECRET
- ZOOM_USER_ID — optional; defaults to me.

Zoom uses Server-to-Server OAuth in the current app. There is no Zoom redirect URI to configure.

## Required for Moodle course lookup
- MOODLE_URL — https://truelearners.org
- MOODLE_TOKEN

## Required for existing personal Outlook calendar connections
- STORAGE_API_URL — existing TrueLearners Cloudflare storage Worker URL.
- STORAGE_API_KEY — existing storage Worker API key.
- TOKEN_ENCRYPTION_KEY — preserve the exact existing 32-byte base64 key. Do not rotate it, or previously saved Outlook token caches cannot be decrypted.
- OUTLOOK_REDIRECT_URI — https://verify.truelearners.org/outlook/callback
- MICROSOFT_CLIENT_ID / MICROSOFT_CLIENT_SECRET / MICROSOFT_TENANT_ID — same Entra app credentials as the verification flow.

The Worker keeps using the existing storage service and its existing D1 database. It does not delete Outlook connections. The first token refresh migrates a successfully decrypted MSAL cache into the Worker token-cache format.

## Optional variables
- OKTA_ORG_URL — defaults to https://truelearners.okta.com
- VERIFY_CHANNEL_ID — existing #verify channel ID, if set.
- COOKIE_SECURE — not needed; cookies are always Secure.

## Discord Developer Portal changes (after code is deployed and secrets are set)
1. Set Interactions Endpoint URL to https://verify.truelearners.org/discord/interactions.
2. Enable the Server Members Intent.
3. Keep the bot installed in the TrueLearners server with Manage Roles, View Channels, Send Messages, Read Message History, and Create Instant Invite only if needed. Its highest role must be above Unverified, Interested, and Verified Member.
4. Register the guild commands by POSTing to https://verify.truelearners.org/admin/register-commands with header Authorization: Bearer <ADMIN_SETUP_TOKEN>.
5. Start the persistent Gateway by POSTing to https://verify.truelearners.org/admin/start-gateway with the same header.

## OAuth redirect URIs
Add the Discord callback URI above to the Discord application's OAuth2 redirect list.
Add the Outlook callback URI above to the Microsoft Entra app's Web redirect URIs. Microsoft OAuth is only used for personal Outlook calendar connections; organization verification uses Cloudflare Access.

## Cloudflare Access application path setup (required before cutover)
The Access app must protect only https://verify.truelearners.org/access-check, not the whole portal hostname. Keep the existing Okta and Microsoft identity providers and the @truelearners.org email-domain Allow policy. On the existing self-hosted app, add public path overrides for these exact paths so Discord and OAuth callbacks can reach the Worker without being intercepted by Access:
- /
- /start
- /interest
- /discord/callback
- /discord/interactions
- /outlook/callback
- /health

Do not add a public override for /access-check. Do not add a public override for /admin/*; admin routes still require the ADMIN_SETUP_TOKEN. Verify in a private browser that /start opens Discord OAuth and /access-check prompts for Okta or Microsoft.
