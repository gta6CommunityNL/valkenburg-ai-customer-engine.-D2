"use client";
import { FormEvent, useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { getSupabaseBrowserClient } from "../lib/supabase";

const API=(process.env.NEXT_PUBLIC_API_URL||"http://localhost:8000").replace(/\/$/,"");
const TARGET=process.env.NEXT_PUBLIC_STAGING_TARGET||"";
type Run={id:string;target_url:string;status:string;summary:string|null};
type Status={ga4?:{status?:string};search_console?:{status?:string};staging_url_configured?:boolean;snapshot_storage?:string};

async function request<T>(path:string,token:string,init:RequestInit={}):Promise<T>{
 const response=await fetch(API+path,{...init,headers:{Authorization:"Bearer "+token,...(init.body?{"Content-Type":"application/json"}:{}),...init.headers},cache:"no-store"});
 const body=await response.json().catch(()=>({}));
 if(!response.ok)throw new Error(typeof body.detail==="string"?body.detail:"API-fout ("+response.status+")");
 return body as T;
}

export default function Home(){
 const supabase=getSupabaseBrowserClient();
 const [session,setSession]=useState<Session|null>(null);
 const [email,setEmail]=useState("");const [password,setPassword]=useState("");
 const [status,setStatus]=useState<Status|null>(null);const [runs,setRuns]=useState<Run[]>([]);
 const [busy,setBusy]=useState(false);const [loading,setLoading]=useState(true);
 const [message,setMessage]=useState("");const [error,setError]=useState("");
 useEffect(()=>{
  if(!supabase){setLoading(false);return}
  let alive=true;
  supabase.auth.getSession().then(({data,error:e})=>{if(!alive)return;if(e)setError(e.message);setSession(data.session);setLoading(false)});
  const {data:listener}=supabase.auth.onAuthStateChange((_event,next)=>{setSession(next);setError("");setMessage("")});
  return()=>{alive=false;listener.subscription.unsubscribe()};
 },[supabase]);
 async function refresh(active:Session){
  try{const [s,r]=await Promise.all([request<Status>("/api/status",active.access_token),request<Run[]>("/api/runs",active.access_token)]);setStatus(s);setRuns(r);setError("")}
  catch(e){setError(e instanceof Error?e.message:"Dashboard kon niet laden")}
 }
 useEffect(()=>{if(session)void refresh(session);else{setStatus(null);setRuns([])}},[session]);
 async function login(e:FormEvent){e.preventDefault();if(!supabase)return;setBusy(true);setError("");const {data,error:e2}=await supabase.auth.signInWithPassword({email:email.trim(),password});setBusy(false);if(e2){setError(e2.message);return}setSession(data.session);setPassword("");setMessage("Ingelogd. Workspace-toegang wordt door de backend gecontroleerd.")}
 async function logout(){if(!supabase)return;setBusy(true);const {error:e}=await supabase.auth.signOut();setBusy(false);if(e)setError(e.message);else setMessage("Uitgelogd.")}
 async function start(){if(!session)return;if(!TARGET){setError("NEXT_PUBLIC_STAGING_TARGET ontbreekt; analyse niet gestart.");return}setBusy(true);setError("");try{const r=await request<{id:string}>("/api/runs",session.access_token,{method:"POST",body:JSON.stringify({target_url:TARGET,mode:"read_only"})});setMessage("Read-only analyse "+r.id+" gestart.");await refresh(session)}catch(e){setError(e instanceof Error?e.message:"Start mislukt")}finally{setBusy(false)}}
 const panel:React.CSSProperties={background:"#fff",padding:24,border:"1px solid #e5e7eb",borderRadius:12,marginTop:18};
 const button:React.CSSProperties={background:"#172033",color:"#fff",padding:"11px 16px",border:0,borderRadius:8,cursor:"pointer"};
 if(loading)return <main style={{maxWidth:1050,margin:"40px auto",padding:24}}>Sessie controleren…</main>;
 return <main style={{maxWidth:1050,margin:"36px auto",padding:24,fontFamily:"Arial,sans-serif",color:"#172033"}}>
 <header><p style={{letterSpacing:2,fontSize:12,fontWeight:700}}>VALKENBURG VERHALEN</p><h1>Customer Intelligence</h1><p>AI-simulaties, conversieanalyse en gecontroleerde website-imports</p><b>PRODUCTIE: READ-ONLY</b></header>
 {!supabase?<section style={panel}><h2>Configuratie ontbreekt</h2><p>Stel NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY, NEXT_PUBLIC_API_URL en NEXT_PUBLIC_STAGING_TARGET in. Gebruik nooit de service-role key in het dashboard.</p></section>:
 !session?<section style={panel}><h2>Inloggen</h2><p>Gebruik het Supabase-account dat lid is van de workspace.</p><form onSubmit={login} style={{display:"grid",gap:12,maxWidth:420}}>
 <label>E-mailadres<input required type="email" autoComplete="username" value={email} onChange={e=>setEmail(e.target.value)} style={field}/></label>
 <label>Wachtwoord<input required type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)} style={field}/></label>
 <button disabled={busy} style={button}>{busy?"Bezig…":"Inloggen"}</button></form></section>:
 <>
 <section style={panel}><div style={{display:"flex",justifyContent:"space-between",alignItems:"center",gap:12}}><div><h2>Workspace</h2><p>{session.user.email}</p></div><button style={secondary} disabled={busy} onClick={logout}>Uitloggen</button></div></section>
 <section style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(190px,1fr))",gap:14,marginTop:18}}>
 <Metric label="GA4" value={status?.ga4?.status||"Niet beschikbaar"}/><Metric label="Search Console" value={status?.search_console?.status||"Niet beschikbaar"}/><Metric label="Staging" value={status?.staging_url_configured?"Geconfigureerd":"Niet ingesteld"}/><Metric label="Private snapshots" value={status?.snapshot_storage==="private_supabase_storage"?"Geconfigureerd":"Niet ingesteld"}/>
 </section>
 <section style={panel}><h2>Nieuwe simulatie</h2><p>GET-only analyse van staging. Geen formulieren, live wijzigingen of publicaties.</p><button style={button} disabled={busy||!TARGET} onClick={start}>{busy?"Bezig…":"Start read-only analyse"}</button></section>
 <section style={panel}><div style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}><h2>Recente analyses</h2><button style={secondary} onClick={()=>void refresh(session)}>Vernieuwen</button></div>
 {runs.length===0?<p>Nog geen analyses uitgevoerd.</p>:<div style={{overflowX:"auto"}}><table style={{width:"100%",borderCollapse:"collapse",textAlign:"left"}}><thead><tr><th>ID</th><th>Status</th><th>Doel</th><th>Rapport</th></tr></thead><tbody>{runs.map(r=><tr key={r.id}><td>{r.id.slice(0,8)}</td><td>{r.status}</td><td>{r.target_url}</td><td><button style={secondary} onClick={async()=>{try{const data=await request<unknown>("/api/runs/"+r.id,session.access_token);setMessage(JSON.stringify(data,null,2))}catch(e){setError(e instanceof Error?e.message:"Rapport niet beschikbaar")}}}>Open</button></td></tr>)}</tbody></table></div>}
 </section>
 </>
 }
 {error&&<p role="alert" style={{color:"#b91c1c"}}>{error}</p>}{message&&<pre role="status" style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{message}</pre>}
 <p style={{fontSize:13,color:"#64748b"}}>Personaresultaten zijn simulaties. Productie blijft read-only.</p></main>
}
function Metric({label,value}:{label:string;value:string}){return <div style={{background:"#fff",padding:18,border:"1px solid #e5e7eb",borderRadius:12}}><small>{label}</small><h3>{value}</h3></div>}
const field:React.CSSProperties={display:"block",width:"100%",padding:12,marginTop:6,border:"1px solid #cbd5e1",borderRadius:8,fontSize:16};
const secondary:React.CSSProperties={background:"#fff",border:"1px solid #cbd5e1",borderRadius:8,padding:"9px 14px",cursor:"pointer"};
