const API = "https://discord.com/api/v10";
const encoder = new TextEncoder();

const PAGE_STYLE = `
:root{color-scheme:light;--ink:#252b3a;--muted:#687080;--orange:#f39a32;--orange-dark:#dc791d;--yellow:#ffd76a;--cream:#fff9ed;--line:#f0e7d7}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;padding:28px 18px;display:flex;align-items:center;justify-content:center;color:var(--ink);font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;background:radial-gradient(ellipse at 12% 12%,rgba(255,215,106,.34),transparent 32%),radial-gradient(ellipse at 88% 86%,rgba(243,154,50,.18),transparent 34%),var(--cream)}
.shell{width:min(100%,1040px);display:grid;grid-template-columns:1.02fr .98fr;gap:22px;align-items:stretch}
.left{display:flex;flex-direction:column;justify-content:space-between;padding:30px 10px 24px 12px}
.brand{display:inline-flex;align-items:center;gap:11px;text-decoration:none;color:var(--ink);font-weight:900;font-size:23px;letter-spacing:-1px}
.brand-mark{width:42px;height:42px;border-radius:14px;display:grid;place-items:center;background:linear-gradient(145deg,#ffe58d,#ffbd57);color:#55330e;box-shadow:0 5px 14px #ca802222}
.brand span span{color:var(--orange-dark)}
.kicker{display:inline-flex;align-items:center;gap:8px;margin:0 0 18px;padding:8px 12px;border-radius:999px;background:#fff1d4;color:#93601e;font-size:11px;font-weight:850;letter-spacing:.1em;text-transform:uppercase}
h1{max-width:570px;margin:0;font-size:clamp(38px,5.8vw,64px);line-height:1.02;letter-spacing:-.055em}
.lead{max-width:490px;margin:22px 0 0;color:var(--muted);font-size:16px;line-height:1.75}
.features{display:grid;gap:13px;margin-top:32px}
.feature{display:flex;gap:12px;align-items:flex-start;color:#555e6d;font-size:13px;line-height:1.55}
.feature-icon{width:29px;height:29px;flex:0 0 29px;display:grid;place-items:center;border-radius:10px;background:#fff1d4;color:#a56b20;font-weight:900}
.panel{position:relative;overflow:hidden;padding:clamp(26px,5vw,42px);border:1px solid rgba(232,216,190,.9);border-radius:27px;background:rgba(255,255,255,.95);box-shadow:0 22px 65px #45341917,0 3px 10px #4534190a}
.panel:before{content:"";position:absolute;inset:0 0 auto;height:6px;background:linear-gradient(90deg,#ffd76a,#f39a32,#ffcf65)}
.eyebrow{display:inline-flex;padding:7px 11px;margin:3px 0 18px;border-radius:999px;background:#fff5df;color:#96601e;font-size:11px;font-weight:800;letter-spacing:.09em;text-transform:uppercase}
h2{margin:0;font-size:clamp(27px,4vw,35px);line-height:1.12;letter-spacing:-1.2px}
.message{margin:14px 0 24px;color:var(--muted);font-size:14px;line-height:1.7}
.actions{display:grid;gap:11px;margin-top:24px}
.btn{min-height:54px;display:flex;align-items:center;justify-content:center;gap:10px;padding:14px 18px;border:1px solid transparent;border-radius:14px;font:inherit;font-size:14px;font-weight:800;text-decoration:none;transition:transform .18s ease,box-shadow .18s ease,background .18s ease}
.btn:hover{transform:translateY(-2px)}
.btn:focus-visible,.brand:focus-visible,.footer a:focus-visible{outline:3px solid #e7a13c;outline-offset:3px}
.primary{color:#38240d;background:linear-gradient(135deg,#ffdf7c,#ffbd58);box-shadow:0 7px 17px #e0973138}
.secondary{color:#41495a;background:#fff;border-color:#e8e3d9}
.secondary:hover{background:#fffaf0;border-color:#e8c98d}
.note{display:flex;gap:10px;margin-top:21px;padding:13px 14px;border-radius:13px;background:#fffaf0;color:#777064;font-size:12px;line-height:1.55}
.note strong{color:#55452d}
.error{margin-top:17px;padding:13px 15px;border:1px solid #f4cccc;border-radius:12px;background:#fff4f2;color:#9b3430;font-size:13px;line-height:1.55;overflow-wrap:anywhere}
.footer{margin-top:22px;color:#8a867d;font-size:12px;line-height:1.8}
.footer a{color:#9a641f;font-weight:700;text-decoration:none}
@media(max-width:760px){body{padding:18px 13px}.shell{max-width:540px;grid-template-columns:1fr;gap:14px}.left{padding:12px 6px 8px}.left-copy{padding:30px 0 8px}.features{display:none}.panel{border-radius:22px}.footer{margin-top:12px}}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{transition:none!important}}
`;

function esc(value = "") {
  return String(value).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
function html(message, error = "", buttons = true, status = 200) {
  const actionHtml = buttons ? `
    <div class="actions">
      <a class="btn primary" href="/start"><span aria-hidden="true">✓</span> Verify with Microsoft</a>
      <a class="btn secondary" href="/interest"><span aria-hidden="true">＋</span> I'm Interested</a>
    </div>
    <div class="note"><span aria-hidden="true">🔒</span><span><strong>Your account, your access.</strong><br>Use your @truelearners.org account to verify, or register your interest to access the introductory community channels.</span></div>` : "";
  return new Response(`<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#fff8e9"><meta name="description" content="Official TrueLearners Discord verification portal."><title>Community Verification | TrueLearners</title><style>${PAGE_STYLE}</style></head><body><div class="shell"><section class="left"><a class="brand" href="https://truelearners.org"><span class="brand-mark" aria-hidden="true">✦</span><span>True<span>Learners</span></span></a><div class="left-copy"><div class="kicker">✦ TrueLearners community</div><h1>Learning is better when we grow together.</h1><p class="lead">Connect your Discord account to the TrueLearners community. A quick check helps us keep member spaces safe and welcoming.</p><div class="features"><div class="feature"><span class="feature-icon">✓</span><span><strong>Verified members</strong><br>Use your official TrueLearners account to unlock member channels.</span></div><div class="feature"><span class="feature-icon">＋</span><span><strong>Just interested?</strong><br>Join the introductory spaces while you explore what we offer.</span></div><div class="feature"><span class="feature-icon">⌁</span><span><strong>Secure sign-in</strong><br>Sign-in is handled by Discord and Microsoft. We never ask for your passwords here.</span></div></div></div><footer class="footer">A community built around learning and growing together.<br><a href="https://truelearners.org">Visit truelearners.org</a></footer></section><main class="panel"><div class="eyebrow">TrueLearners Discord Server</div><h2>Let's get you connected.</h2><p class="message">${esc(message)}</p>${actionHtml}${error ? `<div class="error" role="alert">${esc(error)}</div>` : ""}</main></div></body></html>`, {status,headers:{"content-type":"text/html; charset=utf-8","cache-control":"no-store","x-content-type-options":"nosniff","referrer-policy":"same-origin","permissions-policy":"camera=(), microphone=(), geolocation=()"}});
}
function json(data, status = 200) {
  return Response.json(data,{status,headers:{"cache-control":"no-store","x-content-type-options":"nosniff"}});
}
function randomToken(bytes = 32) {
  const data = crypto.getRandomValues(new Uint8Array(bytes));
  return btoa(String.fromCharCode(...data)).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"");
}
function required(env, keys) {
  const missing = keys.filter(k => !env[k]);
  if (missing.length) throw new Error("Worker setup is missing: " + missing.join(", "));
}
async function saveState(db, state, purpose, discordUserId = "", nonce = "") {
  const now = Math.floor(Date.now()/1000);
  await db.prepare("INSERT INTO verification_sessions (state,purpose,discord_user_id,nonce,expires_at,created_at) VALUES (?,?,?,?,?,?)")
    .bind(state,purpose,discordUserId,nonce,now+600,new Date().toISOString()).run();
}
async function takeState(db, state, purpose) {
  const row = await db.prepare("SELECT state,purpose,discord_user_id,nonce,expires_at FROM verification_sessions WHERE state=? AND purpose=?")
    .bind(state,purpose).first();
  if (!row || Number(row.expires_at) < Math.floor(Date.now()/1000)) {
    if (row) await db.prepare("DELETE FROM verification_sessions WHERE state=?").bind(state).run();
    return null;
  }
  await db.prepare("DELETE FROM verification_sessions WHERE state=?").bind(state).run();
  return row;
}
async function discordToken(code, env) {
  const body = new URLSearchParams({client_id:env.DISCORD_CLIENT_ID,client_secret:env.DISCORD_CLIENT_SECRET,grant_type:"authorization_code",code,redirect_uri:env.DISCORD_REDIRECT_URI});
  const r = await fetch(API + "/oauth2/token",{method:"POST",headers:{"content-type":"application/x-www-form-urlencoded"},body});
  const data = await r.json();
  if (!r.ok || !data.access_token) throw new Error("Discord sign-in could not be completed.");
  return data.access_token;
}
async function discordUser(token) {
  const r = await fetch(API + "/users/@me",{headers:{authorization:"Bearer "+token}});
  if (!r.ok) throw new Error("Could not read your Discord account.");
  return r.json();
}
async function changeRole(userId, addRole, removeRoles, env) {
  const base = API + "/guilds/" + env.DISCORD_GUILD_ID + "/members/" + userId;
  const check = await fetch(base,{headers:{authorization:"Bot "+env.DISCORD_BOT_TOKEN}});
  if (check.status === 404) throw new Error("Join the TrueLearners Discord server first, then try again.");
  if (!check.ok) throw new Error("Could not check your Discord server membership.");
  const add = await fetch(base + "/roles/" + addRole,{method:"PUT",headers:{authorization:"Bot "+env.DISCORD_BOT_TOKEN}});
  if (!add.ok) throw new Error("Discord could not assign your role. Please contact a moderator.");
  for (const role of removeRoles.filter(Boolean)) {
    if (role === addRole) continue;
    const del = await fetch(base + "/roles/" + role,{method:"DELETE",headers:{authorization:"Bot "+env.DISCORD_BOT_TOKEN}});
    if (!del.ok && del.status !== 404) throw new Error("Discord could not update your roles. Please contact a moderator.");
  }
}
async function microsoftConfig(tenant) {
  const r = await fetch("https://login.microsoftonline.com/" + encodeURIComponent(tenant) + "/v2.0/.well-known/openid-configuration");
  if (!r.ok) throw new Error("Microsoft sign-in settings could not be loaded.");
  return r.json();
}
function decodePart(part) {
  const normalized = part.replace(/-/g,"+").replace(/_/g,"/");
  const raw = atob(normalized + "=".repeat((4-normalized.length%4)%4));
  return JSON.parse(decodeURIComponent(Array.from(raw,c=>"%"+c.charCodeAt(0).toString(16).padStart(2,"0")).join("")));
}
async function validateIdToken(token, env, expectedNonce) {
  const pieces = token.split(".");
  if (pieces.length !== 3) throw new Error("Microsoft returned an invalid sign-in token.");
  const header = decodePart(pieces[0]);
  const claims = decodePart(pieces[1]);
  if (header.alg !== "RS256" || !header.kid) throw new Error("Microsoft sign-in token uses an unsupported signature.");
  const config = await microsoftConfig(env.MICROSOFT_TENANT_ID);
  const jwksResponse = await fetch(config.jwks_uri);
  if (!jwksResponse.ok) throw new Error("Microsoft signing keys could not be loaded.");
  const jwks = await jwksResponse.json();
  const jwk = jwks.keys.find(k=>k.kid===header.kid);
  if (!jwk) throw new Error("Microsoft signing key was not recognized.");
  const key = await crypto.subtle.importKey("jwk",jwk,{name:"RSASSA-PKCS1-v1_5",hash:"SHA-256"},false,["verify"]);
  const signature = Uint8Array.from(atob(pieces[2].replace(/-/g,"+").replace(/_/g,"/")+"=".repeat((4-pieces[2].length%4)%4)),c=>c.charCodeAt(0));
  const data = encoder.encode(pieces[0]+"."+pieces[1]);
  const valid = await crypto.subtle.verify("RSASSA-PKCS1-v1_5",key,signature,data);
  const now = Math.floor(Date.now()/1000);
  if (!valid || claims.aud !== env.MICROSOFT_CLIENT_ID || claims.tid?.toLowerCase() !== env.MICROSOFT_TENANT_ID.toLowerCase() || claims.nonce !== expectedNonce || Number(claims.exp) <= now || Number(claims.nbf || 0) > now+60 || claims.iss !== config.issuer) {
    throw new Error("Microsoft account verification failed. Please start again.");
  }
  return claims;
}
async function beginDiscord(request, env, purpose) {
  required(env,["DB","DISCORD_CLIENT_ID","DISCORD_REDIRECT_URI"]);
  const state = randomToken();
  await saveState(env.DB,state,"discord","",purpose);
  const url = new URL("https://discord.com/oauth2/authorize");
  url.search = new URLSearchParams({client_id:env.DISCORD_CLIENT_ID,redirect_uri:env.DISCORD_REDIRECT_URI,response_type:"code",scope:"identify",state}).toString();
  return Response.redirect(url.toString(),302);
}
async function discordCallback(request, env) {
  required(env,["DB","DISCORD_CLIENT_ID","DISCORD_CLIENT_SECRET","DISCORD_REDIRECT_URI","DISCORD_BOT_TOKEN","DISCORD_GUILD_ID","INTERESTED_ROLE_ID","UNVERIFIED_ROLE_ID","MEMBER_ROLE_ID","MICROSOFT_TENANT_ID","MICROSOFT_CLIENT_ID","MICROSOFT_REDIRECT_URI"]);
  const u = new URL(request.url);
  if (u.searchParams.has("error")) return html("Discord sign-in was cancelled. You can try again.",u.searchParams.get("error"),true,400);
  const state = await takeState(env.DB,u.searchParams.get("state")||"","discord");
  if (!state) return html("The sign-in session expired. Please start again.","Security check failed.",true,400);
  const token = await discordToken(u.searchParams.get("code")||"",env);
  const user = await discordUser(token);
  if (state.nonce === "interest") {
    await changeRole(user.id,env.INTERESTED_ROLE_ID,[env.UNVERIFIED_ROLE_ID],env);
    return html("You're registered as interested! You now have access to the introductory community channels.", "", false);
  }
  const msState = randomToken();
  const nonce = randomToken();
  await saveState(env.DB,msState,"microsoft",user.id,nonce);
  const config = await microsoftConfig(env.MICROSOFT_TENANT_ID);
  const auth = new URL(config.authorization_endpoint);
  auth.search = new URLSearchParams({client_id:env.MICROSOFT_CLIENT_ID,response_type:"code",redirect_uri:env.MICROSOFT_REDIRECT_URI,response_mode:"query",scope:"openid profile email",state:msState,nonce,prompt:"select_account"}).toString();
  return Response.redirect(auth.toString(),302);
}
async function microsoftCallback(request, env) {
  required(env,["DB","MICROSOFT_CLIENT_ID","MICROSOFT_CLIENT_SECRET","MICROSOFT_TENANT_ID","MICROSOFT_REDIRECT_URI","DISCORD_BOT_TOKEN","DISCORD_GUILD_ID","MEMBER_ROLE_ID","UNVERIFIED_ROLE_ID","INTERESTED_ROLE_ID"]);
  const u = new URL(request.url);
  if (u.searchParams.has("error")) return html("Microsoft sign-in was cancelled or could not be completed.",u.searchParams.get("error_description")||u.searchParams.get("error"),true,400);
  const state = await takeState(env.DB,u.searchParams.get("state")||"","microsoft");
  if (!state || !state.discord_user_id) return html("The sign-in session expired. Please start again.","Security check failed.",true,400);
  const config = await microsoftConfig(env.MICROSOFT_TENANT_ID);
  const body = new URLSearchParams({client_id:env.MICROSOFT_CLIENT_ID,client_secret:env.MICROSOFT_CLIENT_SECRET,grant_type:"authorization_code",code:u.searchParams.get("code")||"",redirect_uri:env.MICROSOFT_REDIRECT_URI,scope:"openid profile email"});
  const tokenResponse = await fetch(config.token_endpoint,{method:"POST",headers:{"content-type":"application/x-www-form-urlencoded"},body});
  const tokenData = await tokenResponse.json();
  if (!tokenResponse.ok || !tokenData.id_token) return html("Microsoft could not verify this account. Please try again.",tokenData.error_description||"Sign-in failed.",true,401);
  const claims = await validateIdToken(tokenData.id_token,env,state.nonce);
  const email = String(claims.preferred_username||claims.email||"").trim().toLowerCase();
  if (!email.endsWith("@truelearners.org")) return html("Please sign in with your @truelearners.org account.","Email domain check failed.",true,403);
  await changeRole(state.discord_user_id,env.MEMBER_ROLE_ID,[env.UNVERIFIED_ROLE_ID,env.INTERESTED_ROLE_ID],env);
  return html("Verification successful! Your Verified Member role has been assigned. Welcome to TrueLearners.","",false);
}
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    try {
      if (request.method !== "GET") return new Response("Method not allowed",{status:405,headers:{allow:"GET"}});
      if (url.pathname === "/health") return json({status:"ok",service:"TrueLearners Verify Portal",runtime:"cloudflare-workers"});
      if (url.pathname === "/") return html("Welcome! Verify your TrueLearners account to access member channels, or register your interest in joining.");
      if (url.pathname === "/start") return await beginDiscord(request,env,"verify");
      if (url.pathname === "/interest") return await beginDiscord(request,env,"interest");
      if (url.pathname === "/discord/callback") return await discordCallback(request,env);
      if (url.pathname === "/microsoft/callback") return await microsoftCallback(request,env);
      return html("That page could not be found.","",false,404);
    } catch (error) {
      console.error("TrueLearners Verify request failed:",error?.stack||error);
      const message = error instanceof Error ? error.message : "Something went wrong.";
      return html("We couldn't complete that step. Please try again or contact a TrueLearners moderator.",message,true,500);
    }
  }
};
