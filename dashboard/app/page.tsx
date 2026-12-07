"use client";
import {useEffect,useState} from "react";
const API=process.env.NEXT_PUBLIC_API_URL||"http://localhost:8000";
type Run={id:string;target_url:string;status:string;summary:string|null};
export default function Home(){
 const [status,setStatus]=useState<any>(null),[runs,setRuns]=useState<Run[]>([]),[busy,setBusy]=useState(false),[msg,setMsg]=useState("");
 async function refresh(){try{const [s,r]=await Promise.all([fetch(`${API}/api/status`),fetch(`${API}/api/runs`)]);setStatus(await s.json());setRuns(await r.json())}catch{setMsg("API niet bereikbaar.")}}
 useEffect(()=>{refresh()},[]);
 async function start(){setBusy(true);setMsg("");try{const r=await fetch(`${API}/api/runs`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({target_url:"https://wordpress-1665759-6824869.cloudwaysapps.com",mode:"read_only"})});const d=await r.json();if(!r.ok)throw Error(d.detail||"Start mislukt");setMsg(`Analyse ${d.id} gestart (read-only).`);await refresh()}catch(e:any){setMsg(e.message)}finally{setBusy(false)}}
 return <main style={{maxWidth:1050,margin:"40px auto",padding:24}}>
 <header><p>VALKENBURG VERHALEN</p><h1>Customer Intelligence</h1><p>AI-simulaties, conversieanalyse en verbetercontrole</p><b>PRODUCTIE: READ-ONLY</b></header>
 <section style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(210px,1fr))",gap:16,marginTop:24}}>
 <Metric label="GA4" value={status?.ga4?.status||"laden"}/><Metric label="Search Console" value={status?.search_console?.status||"laden"}/><Metric label="Staging" value={status?.staging_url_configured?"geconfigureerd":"nog instellen"}/>
 </section>
 <section style={{background:"white",padding:24,borderRadius:12,marginTop:20}}><h2>Nieuwe simulatie</h2><p>Start een GET-only crawl en persona-analyse. Er worden geen formulieren verstuurd of wijzigingen aangebracht.</p><button disabled={busy} onClick={start}>{busy?"Bezig...":"Start read-only analyse"}</button>{msg&&<p>{msg}</p>}</section>
 <section style={{background:"white",padding:24,borderRadius:12,marginTop:20}}><h2>Recente analyses</h2>{runs.length===0?<p>Nog geen analyses uitgevoerd.</p>:runs.map(r=><p key={r.id}><b>Run #{r.id}</b> · {r.status} · {r.summary||r.target_url} <a href={`${API}/api/runs/${r.id}`} target="_blank">Rapport</a></p>)}</section>
 <small>Personaresultaten zijn simulaties, geen echte klantdata. Deze starter kan niet naar productie publiceren.</small></main>
}
function Metric({label,value}:{label:string,value:string}){return <div style={{background:"white",padding:20,borderRadius:12}}><small>{label}</small><h2>{value}</h2></div>}
