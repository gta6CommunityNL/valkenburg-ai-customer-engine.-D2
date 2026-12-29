"use client";
import { FormEvent, useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { getSupabaseBrowserClient } from "../lib/supabase";

const API=(process.env.NEXT_PUBLIC_API_URL||"http://localhost:8000").replace(/\/$/,"");
const TARGET=process.env.NEXT_PUBLIC_STAGING_TARGET||"";
type Workspace={id:string;role:string};
type Run={id:string;target_url:string;status:string;summary:string|null};
type Status={ga4?:{status?:string;property_id?:string|null};search_console?:{status?:string;site?:string|null};clarity?:{status?:string;project_id?:string|null};staging_url_configured?:boolean;snapshot_storage?:string;workspace_id?:string};

async function request<T>(path:string,token:string,workspaceId:string|null=null,init:RequestInit={}):Promise<T>{
 const response=await fetch(API+path,{...init,headers:{Authorization:"Bearer "+token,...(workspaceId?{"X-Workspace-ID":workspaceId}:{}),...(init.body?{"Content-Type":"application/json"}:{}),...init.headers},cache:"no-store"});
 const body=await response.json().catch(()=>({}));
 if(!response.ok)throw new Error(typeof body.detail==="string"?body.detail:"API-fout ("+response.status+")");
 return body as T;
}

export default function Home(){
 const supabase=getSupabaseBrowserClient();
 const [session,setSession]=useState<Session|null>(null);
 const [email,setEmail]=useState("");const [password,setPassword]=useState("");
 const [workspaces,setWorkspaces]=useState<Workspace[]>([]);const [workspaceId,setWorkspaceId]=useState("");
 const [status,setStatus]=useState<Status|null>(null);const [runs,setRuns]=useState<Run[]>([]);
 const [busy,setBusy]=useState(false);const [loading,setLoading]=useState(true);
 const [message,setMessage]=useState("");const [error,setError]=useState("");
 const [ga4Property,setGa4Property]=useState("");const [gscSite,setGscSite]=useState("");
 const [clarityProject,setClarityProject]=useState("");const [clarityToken,setClarityToken]=useState("");
 const [analyticsData,setAnalyticsData]=useState<Record<string,unknown>|null>(null);
 useEffect(()=>{
  if(!supabase){setLoading(false);return}
  let alive=true;
  supabase.auth.getSession().then(({data,error:e})=>{if(!alive)return;if(e)setError(e.message);setSession(data.session);setLoading(false)});
  const {data:listener}=supabase.auth.onAuthStateChange((_event,next)=>{setSession(next);setError("");setMessage("")});
  return()=>{alive=false;listener.subscription.unsubscribe()};
 },[supabase]);
 useEffect(()=>{
  if(!session)return;
  const search=new URLSearchParams(window.location.search);
  const callback=search.get("analytics");
  const callbackWorkspace=search.get("workspace");
  if(callback){setMessage(callback==="google-connected"?"Google is gekoppeld. Vul hieronder de property-ID's in.":"Google-koppeling afgerond met status: "+callback);window.history.replaceState({},document.title,window.location.pathname)}
  let alive=true;
  request<Workspace[]>("/api/workspaces",session.access_token).then(rows=>{
   if(!alive)return;setWorkspaces(rows);
   setWorkspaceId(current=>rows.some(row=>row.id===current)?current:(rows.find(row=>row.id===callbackWorkspace)?.id||rows[0]?.id||""));
   if(!rows.length)setError("Dit account is nog geen lid van een workspace.");
  }).catch(e=>{if(alive)setError(e instanceof Error?e.message:"Workspaces konden niet worden geladen")});
  return()=>{alive=false};
 },[session]);
 async function refresh(active:Session,activeWorkspace=workspaceId){
  if(!activeWorkspace)return;
  try{const [s,r]=await Promise.all([request<Status>("/api/status",active.access_token,activeWorkspace),request<Run[]>("/api/runs",active.access_token,activeWorkspace)]);setStatus(s);setRuns(r);setGa4Property(s.ga4?.property_id||"");setGscSite(s.search_console?.site||"");setError("")}
  catch(e){setError(e instanceof Error?e.message:"Dashboard kon niet laden")}
 }
 useEffect(()=>{if(session&&workspaceId)void refresh(session,workspaceId);else{setStatus(null);setRuns([])}},[session,workspaceId]);
 async function login(e:FormEvent){e.preventDefault();if(!supabase)return;setBusy(true);setError("");const {data,error:e2}=await supabase.auth.signInWithPassword({email:email.trim(),password});setBusy(false);if(e2){setError(e2.message);return}setSession(data.session);setPassword("");setMessage("Ingelogd. Kies een workspace om de eigen cijfers te bekijken.")}
 async function logout(){if(!supabase)return;setBusy(true);const {error:e}=await supabase.auth.signOut();setBusy(false);if(e)setError(e.message);else{setMessage("Uitgelogd.");setWorkspaces([]);setWorkspaceId("")}}
 async function start(){if(!session||!workspaceId)return;if(!TARGET){setError("NEXT_PUBLIC_STAGING_TARGET ontbreekt; analyse niet gestart.");return}setBusy(true);setError("");try{const r=await request<{id:string}>("/api/runs",session.access_token,workspaceId,{method:"POST",body:JSON.stringify({target_url:TARGET,mode:"read_only"})});setMessage("Read-only analyse "+r.id+" gestart.");await refresh(session)}catch(e){setError(e instanceof Error?e.message:"Start mislukt")}finally{setBusy(false)}}
 async function connectGoogle(){if(!session||!workspaceId)return;setBusy(true);setError("");try{const r=await request<{authorization_url:string}>("/api/analytics/google/start",session.access_token,workspaceId,{method:"POST"});window.location.assign(r.authorization_url)}catch(e){setError(e instanceof Error?e.message:"Google-koppeling kon niet starten");setBusy(false)}}
 async function saveGoogleProperties(e:FormEvent){e.preventDefault();if(!session||!workspaceId)return;setBusy(true);setError("");try{await request("/api/analytics/google/properties",session.access_token,workspaceId,{method:"PUT",body:JSON.stringify({ga4_property_id:ga4Property||null,gsc_site_url:gscSite||null})});setMessage("Google-properties opgeslagen voor deze workspace.");await refresh(session)}catch(e){setError(e instanceof Error?e.message:"Properties opslaan mislukt")}finally{setBusy(false)}}
 async function connectClarity(e:FormEvent){e.preventDefault();if(!session||!workspaceId)return;setBusy(true);setError("");try{await request("/api/analytics/clarity",session.access_token,workspaceId,{method:"POST",body:JSON.stringify({project_id:clarityProject,api_token:clarityToken})});setClarityToken("");setMessage("Clarity-project gekoppeld. Het token is niet teruggestuurd naar de browser.");await refresh(session)}catch(e){setError(e instanceof Error?e.message:"Clarity koppelen mislukt")}finally{setBusy(false)}}
 async function loadAnalytics(){if(!session||!workspaceId)return;setBusy(true);setError("");try{const results=await Promise.all(["ga4","search-console","clarity"].map(async key=>{try{return [key,await request<unknown>("/api/analytics/"+key,session.access_token,workspaceId)] as const}catch(e){return [key,{error:e instanceof Error?e.message:"Ophalen mislukt"}] as const}}));setAnalyticsData(Object.fromEntries(results));setMessage("De resultaten zijn opgehaald voor de geselecteerde workspace.")}finally{setBusy(false)}}
 const panel:React.CSSProperties={background:"#fff",padding:24,border:"1px solid #e5e7eb",borderRadius:12,marginTop:18};
 const button:React.CSSProperties={background:"#172033",color:"#fff",padding:"11px 16px",border:0,borderRadius:8,cursor:"pointer"};
 if(loading)return <main style={{maxWidth:1050,margin:"40px auto",padding:24}}>Sessie controleren…</main>;
 return <main style={{maxWidth:1050,margin:"36px auto",padding:24,fontFamily:"Arial,sans-serif",color:"#172033"}}>
 <header><p style={{letterSpacing:2,fontSize:12,fontWeight:700}}>VALKENBURG VERHALEN</p><h1>Customer Intelligence</h1><p>Eigen websitecijfers, analyses en gecontroleerde website-imports</p><b>PRODUCTIE: READ-ONLY</b></header>
 {!supabase?<section style={panel}><h2>Configuratie ontbreekt</h2><p>Stel NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY, NEXT_PUBLIC_API_URL en NEXT_PUBLIC_STAGING_TARGET in. Gebruik nooit de service-role key in het dashboard.</p></section>:
 !session?<section style={panel}><h2>Inloggen</h2><p>Gebruik het Supabase-account dat lid is van een workspace.</p><form onSubmit={login} style={{display:"grid",gap:12,maxWidth:420}}>
 <label>E-mailadres<input required type="email" autoComplete="username" value={email} onChange={e=>setEmail(e.target.value)} style={field}/></label>
 <label>Wachtwoord<input required type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)} style={field}/></label>
 <button disabled={busy} style={button}>{busy?"Bezig…":"Inloggen"}</button></form></section>:
 <>
 <section style={panel}><div style={{display:"flex",justifyContent:"space-between",alignItems:"center",gap:12,flexWrap:"wrap"}}><div><h2>Workspace</h2><p>{session.user.email}</p></div><div style={{display:"flex",gap:10,alignItems:"center"}}><select aria-label="Workspace kiezen" value={workspaceId} onChange={e=>{setWorkspaceId(e.target.value);setAnalyticsData(null)}} style={field}>{workspaces.map(w=><option key={w.id} value={w.id}>{w.id.slice(0,8)} · {w.role}</option>)}</select><button style={secondary} disabled={busy} onClick={logout}>Uitloggen</button></div></div></section>
 <section style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(190px,1fr))",gap:14,marginTop:18}}>
 <Metric label="GA4" value={status?.ga4?.status||"Niet beschikbaar"}/><Metric label="Search Console" value={status?.search_console?.status||"Niet beschikbaar"}/><Metric label="Microsoft Clarity" value={status?.clarity?.status||"Niet beschikbaar"}/><Metric label="Staging" value={status?.staging_url_configured?"Geconfigureerd":"Niet ingesteld"}/>
 </section>
 {workspaces.find(w=>w.id===workspaceId)?.role==="owner"&&<section style={panel}><h2>Eigen website koppelen</h2><p>Google vraagt alleen leesrechten voor Analytics en Search Console. Tokens worden versleuteld aan de serverkant bewaard. Koppelingen gelden alleen voor deze workspace.</p><button style={button} disabled={busy} onClick={connectGoogle}>Google-account koppelen</button>
 <form onSubmit={saveGoogleProperties} style={{display:"grid",gap:12,maxWidth:620,marginTop:18}}><label>GA4 Property ID<input inputMode="numeric" value={ga4Property} onChange={e=>setGa4Property(e.target.value)} placeholder="Bijvoorbeeld 123456789" style={field}/></label><label>Search Console property<input value={gscSite} onChange={e=>setGscSite(e.target.value)} placeholder="https://voorbeeld.nl/ of sc-domain:voorbeeld.nl" style={field}/></label><button style={secondary} disabled={busy}>Properties opslaan</button></form>
 <form onSubmit={connectClarity} style={{display:"grid",gap:12,maxWidth:620,marginTop:22}}><h3>Microsoft Clarity</h3><label>Project-ID van dit token<input required value={clarityProject} onChange={e=>setClarityProject(e.target.value)} style={field}/></label><label>Data Export API-token<input required type="password" autoComplete="new-password" value={clarityToken} onChange={e=>setClarityToken(e.target.value)} style={field}/></label><button style={secondary} disabled={busy}>Clarity-project koppelen</button></form></section>}
 <section style={panel}><h2>Websitecijfers</h2><p>De Clarity-export is live geaggregeerd en beperkt tot de laatste 24 uur. Handmatig ophalen voorkomt onnodig gebruik van de dagelijkse API-limiet.</p><button style={button} disabled={busy} onClick={loadAnalytics}>{busy?"Bezig…":"Cijfers ophalen"}</button>{analyticsData&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",maxHeight:520,overflow:"auto"}}>{JSON.stringify(analyticsData,null,2)}</pre>}</section>
 <section style={panel}><h2>Nieuwe simulatie</h2><p>GET-only analyse van staging. Geen formulieren, live wijzigingen of publicaties.</p><button style={button} disabled={busy||!TARGET} onClick={start}>{busy?"Bezig…":"Start read-only analyse"}</button></section>
 <section style={panel}><div style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}><h2>Recente analyses</h2><button style={secondary} onClick={()=>session&&void refresh(session)}>Vernieuwen</button></div>
 {runs.length===0?<p>Nog geen analyses uitgevoerd.</p>:<div style={{overflowX:"auto"}}><table style={{width:"100%",borderCollapse:"collapse",textAlign:"left"}}><thead><tr><th>ID</th><th>Status</th><th>Doel</th><th>Rapport</th></tr></thead><tbody>{runs.map(r=><tr key={r.id}><td>{r.id.slice(0,8)}</td><td>{r.status}</td><td>{r.target_url}</td><td><button style={secondary} onClick={async()=>{if(!session)return;try{const data=await request<unknown>("/api/runs/"+r.id,session.access_token,workspaceId);setMessage(JSON.stringify(data,null,2))}catch(e){setError(e instanceof Error?e.message:"Rapport niet beschikbaar")}}}>Open</button></td></tr>)}</tbody></table></div>}
 </section>
 </>
 }
 {error&&<p role="alert" style={{color:"#b91c1c"}}>{error}</p>}{message&&<pre role="status" style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{message}</pre>}
 <p style={{fontSize:13,color:"#64748b"}}>Personaresultaten zijn simulaties. Productie blijft read-only.</p></main>
}
function Metric({label,value}:{label:string;value:string}){return <div style={{background:"#fff",padding:18,border:"1px solid #e5e7eb",borderRadius:12}}><small>{label}</small><h3>{value}</h3></div>}
const field:React.CSSProperties={display:"block",width:"100%",padding:12,marginTop:6,border:"1px solid #cbd5e1",borderRadius:8,fontSize:16};
const secondary:React.CSSProperties={background:"#fff",border:"1px solid #cbd5e1",borderRadius:8,padding:"9px 14px",cursor:"pointer"};
