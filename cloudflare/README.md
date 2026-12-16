# Cloudflare portal

This folder contains the first Cloudflare Workers implementation of the TrueLearners verification portal.

## Worker

- Worker name: `truelearners-verify-portal`
- Entry point: `worker.js`
- D1 binding: `DB` → existing `truelearners-discord-data`
- The existing `oauth_states`, `outlook_connections`, and `meeting_events` tables are preserved. The portal adds `verification_sessions`.

## Required Worker secrets / variables

Set these in the Worker settings before enabling OAuth:

- `DISCORD_CLIENT_ID`
- `DISCORD_CLIENT_SECRET`
- `DISCORD_REDIRECT_URI` = `https://verify.truelearners.org/discord/callback`
- `DISCORD_BOT_TOKEN`
- `DISCORD_GUILD_ID`
- `MEMBER_ROLE_ID`
- `INTERESTED_ROLE_ID`
- `UNVERIFIED_ROLE_ID`
- `MICROSOFT_CLIENT_ID`
- `MICROSOFT_CLIENT_SECRET`
- `MICROSOFT_TENANT_ID`
- `MICROSOFT_REDIRECT_URI` = `https://verify.truelearners.org/microsoft/callback`

Never commit secrets or paste them into chat.

## Microsoft redirect

Add the exact Microsoft callback URI above to the existing Entra app registration as a Web redirect URI. Add the Discord callback URI above to the Discord application's OAuth2 redirect list.

## Cloudflare Access

The main portal can use the existing Okta Access app. The two OAuth callback paths must be excluded from interactive Access login (or explicitly bypassed with narrow path-specific Access policies), because Discord and Microsoft cannot complete browser OAuth callbacks through an Okta login interstitial. Do not make the whole hostname public.

## Scope

This is the portal-only first stage. It implements the portal page, Discord identity step, interest role assignment, Microsoft tenant/domain verification, and verified-role assignment. It does **not** replace the persistent Discord Gateway bot or its slash commands yet. The Render bot must remain running until the separate bot migration (including `/z`, `/schedule`, `/courses`, `/okta`, calendar commands, and member-join role assignment) is implemented and tested.

No HCB polling or Zoom reminder jobs are included.
