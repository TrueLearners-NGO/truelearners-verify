/**
 * TrueLearners Discord bot + verification portal on Cloudflare Workers.
 * Gateway lives in a Durable Object; HTTP interactions are handled here.
 * Required secrets are documented in cloudflare/SECRETS.md.
 */
const API = "https://discord.com/api/v10";
const commands = [
 {name:"z",description:"Start an instant TrueLearners Zoom meeting",type:1},
 {name:"schedule",description:"Show upcoming scheduled TrueLearners Zoom meetings",type:1},
 {name:"ping",description:"Check whether the TrueLearners bot is responding",type:1},
 {name:"courses",description:"Browse courses offered by TrueLearners",type:1},
 {name:"verify",description:"Open the TrueLearners Discord verification page",type:1},
 {name:"help",description:"Show TrueLearners bot commands and access information",type:1},
 {name:"resources",description:"Open TrueLearners learning resources",type:1},
 {name:"okta",description:"Open the TrueLearners Okta sign-in and app dashboard",type:1},
 {name:"connectcalendar",description:"Connect your own Outlook calendar",type:1},
 {name:"disconnectcalendar",description:"Disconnect your Outlook calendar",type:1},
 {name:"connections",description:"Check your personal account connections",type:1}
];
const json=(data,status=200,headers={})=>new Response(JSON.stringify(data),{status,headers:{"content-type":"application/json",...headers}});
const ephemeral=(content,components)=>({type:4,data:{content,flags:64,...(components?{components}:{})}});
const row=(button)=>({type:1,components:[button]});
const link=(label,url)=>({type:2,style:5,label,url});
async function discord(env,path,init={}) {
 const r=await fetch(API+path,{...init,headers:{Authorization:"Bot "+env.DISCORD_BOT_TOKEN,"Content-Type":"application/json",...(init.headers||{})}});
 const body=await r.text(); if(!r.ok) throw new Error("Discord API "+r.status+": "+body.slice(0,500));
 return body?JSON.parse(body):null;
}
async function verifySignature(request,env,body) {
 const key=await crypto.subtle.importKey("raw",hex(env.DISCORD_PUBLIC_KEY),{name:"Ed25519"},false,["verify"]);
 return crypto.subtle.verify("Ed25519",key,hex(request.headers.get("X-Signature-Ed25519")||""),new TextEncoder().encode((request.headers.get("X-Signature-Timestamp")||"")+body));
}
function hex(s){if(!s||s.length%2) return new Uint8Array();const a=new Uint8Array(s.length/2);for(let i=0;i<a.length;i++)a[i]=parseInt(s.slice(i*2,i*2+2),16);return a;}
async function isVerified(env,userId,guildId) {
 if(String(guildId)!==String(env.DISCORD_GUILD_ID)) return false;
 const member=await discord(env,`/guilds/${env.DISCORD_GUILD_ID}/members/${userId}`);
 return (member.roles||[]).includes(String(env.MEMBER_ROLE_ID));
}
async function zoomToken(env){
 const auth=btoa(env.ZOOM_CLIENT_ID+":"+env.ZOOM_CLIENT_SECRET);
 const r=await fetch("https://zoom.us/oauth/token?grant_type=account_credentials&account_id="+encodeURIComponent(env.ZOOM_ACCOUNT_ID),{method:"POST",headers:{Authorization:"Basic "+auth}});
 const j=await r.json();if(!r.ok)throw new Error("Zoom auth failed: "+JSON.stringify(j));return j.access_token;
}
async function zoomCreate(env,topic,duration=60){
 const token=await zoomToken(env),r=await fetch("https://api.zoom.us/v2/users/"+encodeURIComponent(env.ZOOM_USER_ID||"me")+"/meetings",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:JSON.stringify({topic,type:1,duration,settings:{join_before_host:false,waiting_room:true,host_video:false,participant_video:false,mute_upon_entry:true}})});
 const j=await r.json();if(!r.ok)throw new Error("Zoom meeting failed: "+JSON.stringify(j));return j;
}
async function zoomSchedule(env){
 const token=await zoomToken(env),r=await fetch("https://api.zoom.us/v2/users/"+encodeURIComponent(env.ZOOM_USER_ID||"me")+"/meetings?type=scheduled&page_size=100",{headers:{Authorization:"Bearer "+token}});
 const j=await r.json();if(!r.ok)throw new Error("Zoom schedule failed");return (j.meetings||[]).filter(m=>m.start_time&&Date.parse(m.start_time)>=Date.now()).sort((a,b)=>Date.parse(a.start_time)-Date.parse(b.start_time)).slice(0,10);
}
async function courses(env){
 const u=new URL(env.MOODLE_URL.replace(/\/$/,"")+"/webservice/rest/server.php");
 u.searchParams.set("wstoken",env.MOODLE_TOKEN);u.searchParams.set("wsfunction","core_course_get_courses");u.searchParams.set("moodlewsrestformat","json");
 const r=await fetch(u),data=await r.json();if(!r.ok||!Array.isArray(data))throw new Error("Moodle course lookup failed");
 return data.filter(c=>Number(c.id)>1&&c.visible!==0).slice(0,12);
}
async function handleCommand(i,env){
 const name=i.data?.name, user=i.member?.user||i.user, guild=i.guild_id, uid=user?.id;
 const everyone=["verify","help","resources"];
 if(!everyone.includes(name)&&!await isVerified(env,uid,guild)) return ephemeral("This command is for Verified Members. Use /verify to complete TrueLearners verification first.");
 try {
  if(name==="verify") return ephemeral("Start or finish TrueLearners Discord verification here: "+(env.PUBLIC_BASE_URL||"https://verify.truelearners.org"));
  if(name==="help") return ephemeral("**TrueLearners bot commands**\n**Everyone:** /verify, /help, /resources\n**Verified Members:** /z, /schedule, /courses, /okta, /ping, /connectcalendar, /disconnectcalendar, /connections\nUse /verify if you still need access.");
  if(name==="resources") return ephemeral("**TrueLearners resources**\nWebsite and learning platform: https://truelearners.org\nUse /courses to browse the current Moodle course catalog.");
  if(name==="okta") return ephemeral("**TrueLearners Okta**\nhttps://"+(env.OKTA_ORG_URL||"truelearners.okta.com")+"/app/UserHome");
  if(name==="ping") return ephemeral("Pong! TrueLearners bot is responding.");
  if(name==="courses"){
   const list=await courses(env);return ephemeral("**TrueLearners courses**\n"+(list.map(c=>"• **"+c.fullname+"**"+(c.shortname?" ("+c.shortname+")":"")).join("\n")||"No visible courses found."));
  }
  if(name==="z"){
   const meeting=await zoomCreate(env,"TrueLearners Meeting",60);
   return ephemeral("**Your Zoom meeting is ready!**\nJoin: "+meeting.join_url+"\nHost: "+meeting.start_url);
  }
  if(name==="schedule"){
   const list=await zoomSchedule(env);return ephemeral("**Upcoming TrueLearners Zoom meetings**\n"+(list.map(m=>"• **"+m.topic+"** — "+new Date(m.start_time).toLocaleString()+"\n"+m.join_url).join("\n")||"There are no upcoming scheduled Zoom meetings."));
  }
  if(["connectcalendar","disconnectcalendar","connections"].includes(name)){
   return ephemeral("Outlook calendar linking is being moved to the Cloudflare portal. Open https://verify.truelearners.org to manage your connection. Existing saved connections have not been changed.");
  }
  return ephemeral("Unknown command. Use /help.");
 } catch(e){console.error(name,e.message);return ephemeral("I couldn't complete that request right now. Please try again later.");}
}
export class DiscordGateway {
 constructor(state,env){this.state=state;this.env=env;this.ws=null;this.heartbeat=null;this.seq=null;this.sessionId=null;this.resumeUrl=null;this.stopped=false;}
 async fetch(request){
  if(request.method==="POST"){const msg=await request.json();if(msg.action==="start"){this.stopped=false;this.connect();return json({ok:true});}if(msg.action==="stop"){this.stopped=true;this.ws?.close();return json({ok:true});}}
  return json({ok:true,connected:this.ws?.readyState===1,sessionId:this.sessionId});
 }
 async connect(){
  if(this.stopped||!this.env.DISCORD_BOT_TOKEN)return;
  try{
   const url=this.resumeUrl||"wss://gateway.discord.gg/?v=10&encoding=json";
   const ws=new WebSocket(url);this.ws=ws;
   ws.addEventListener("message",e=>this.onMessage(JSON.parse(e.data)));
   ws.addEventListener("close",()=>{if(!this.stopped)setTimeout(()=>this.connect(),5000);});
   ws.addEventListener("error",()=>ws.close());
  }catch(e){console.error("Gateway connect",e);if(!this.stopped)setTimeout(()=>this.connect(),10000);}
 }
 onMessage(p){
  if(p.s!==null)this.seq=p.s;
  if(p.op===10){const interval=p.d.heartbeat_interval;this.heartbeat=setInterval(()=>{if(this.ws?.readyState===1)this.ws.send(JSON.stringify({op:1,d:this.seq}));},interval);this.ws.send(JSON.stringify({op:2,d:{token:this.env.DISCORD_BOT_TOKEN,intents:1|2|512,properties:{"$os":"cloudflare-workers","$browser":"truelearners","$device":"truelearners"},...(this.sessionId?{presence:{status:"online"}}:{})}}));}
  if(p.op===1)this.ws?.send(JSON.stringify({op:1,d:this.seq}));
  if(p.op===7||p.op===9){this.ws?.close();return;}
  if(p.t==="READY"){this.sessionId=p.d.session_id;this.resumeUrl=p.d.resume_gateway_url+"?v=10&encoding=json";}
  if(p.t==="RESUMED")console.log("Discord Gateway resumed");
  if(p.t==="GUILD_MEMBER_ADD")this.memberJoin(p.d).catch(e=>console.error("member join",e));
 }
 async memberJoin(member){
  const env=this.env,guild=env.DISCORD_GUILD_ID;
  if(String(member.guild_id)!==String(guild))return;
  if(env.UNVERIFIED_ROLE_ID)await discord(env,`/guilds/${guild}/members/${member.user.id}/roles/${env.UNVERIFIED_ROLE_ID}`,{method:"PUT",body:"{}"});
  const msg="Welcome to TrueLearners! Please complete Discord verification here: "+(env.PUBLIC_BASE_URL||"https://verify.truelearners.org");
  try{await discord(env,"/users/@me/channels",{method:"POST",body:JSON.stringify({recipient_id:member.user.id})}).then(ch=>discord(env,`/channels/${ch.id}/messages`,{method:"POST",body:JSON.stringify({content:msg})}));}catch(e){console.log("Welcome DM unavailable",e.message);}
 }
}
export default {
 async fetch(request,env){
  const url=new URL(request.url);
  if(url.pathname==="/health")return json({ok:true,service:"truelearners-cloudflare",bot:"gateway-durable-object"});
  if(url.pathname==="/discord/interactions"&&request.method==="POST"){
   const body=await request.text();try{if(!await verifySignature(request,env,body))return new Response("invalid signature",{status:401});}catch{return new Response("signature verification unavailable",{status:401});}
   const i=JSON.parse(body);if(i.type===1)return json({type:1});
   if(i.type===2)return json(await handleCommand(i,env));
   return json({type:5});
  }
  if(url.pathname==="/admin/register-commands"&&request.method==="POST"){
   if(request.headers.get("Authorization")!=="Bearer "+env.ADMIN_SETUP_TOKEN)return new Response("Unauthorized",{status:401});
   const r=await discord(env,`/applications/${env.DISCORD_CLIENT_ID}/guilds/${env.DISCORD_GUILD_ID}/commands`,{method:"PUT",body:JSON.stringify(commands)});
   return json({ok:true,registered:r.length});
  }
  if(url.pathname==="/admin/start-gateway"&&request.method==="POST"){
   if(request.headers.get("Authorization")!=="Bearer "+env.ADMIN_SETUP_TOKEN)return new Response("Unauthorized",{status:401});
   const id=env.DISCORD_GATEWAY.idFromName("truelearners-main");await env.DISCORD_GATEWAY.get(id).fetch("https://gateway.internal/",{method:"POST",body:JSON.stringify({action:"start"})});return json({ok:true});
  }
  if(url.pathname==="/admin/gateway") {const id=env.DISCORD_GATEWAY.idFromName("truelearners-main");return env.DISCORD_GATEWAY.get(id).fetch("https://gateway.internal/");}
  if(url.pathname==="/")return new Response("TrueLearners verification service",{headers:{"content-type":"text/plain"}});
  return new Response("Not found",{status:404});
 },
 async scheduled(controller,env,ctx){/* HCB polling and Zoom reminders intentionally disabled. */}
};
