"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { FileUp, FileText, RefreshCw, ExternalLink, CheckCircle2, Search } from "lucide-react";
import AppShell from "@/components/AppShell";
import {
  getCurrentUser, getResourceDocuments, uploadResourcePdf, getResourceCoverage,
  addAnswerKeyVersion, User, ResourceDocument
} from "@/lib/api";

export default function ResourcesPage(){
 const router=useRouter();
 const[user,setUser]=useState<User|null>(null);
 const[docs,setDocs]=useState<ResourceDocument[]>([]);
 const[coverage,setCoverage]=useState<any>(null);
 const[busy,setBusy]=useState(false);
 const[message,setMessage]=useState("");
 const[error,setError]=useState("");
 async function load(){const [d,c]=await Promise.all([getResourceDocuments(),getResourceCoverage()]);setDocs(d.items);setCoverage(c)}
 useEffect(()=>{getCurrentUser().then(u=>{setUser(u);return load()}).catch(()=>router.replace("/login"))},[router]);
 async function answerKey(id:number){
  const status=(document.getElementById("key-status-"+id) as HTMLSelectElement).value;
  const source_url=(document.getElementById("key-url-"+id) as HTMLInputElement).value;
  const publisher=(document.getElementById("key-publisher-"+id) as HTMLInputElement).value;
  const raw=(document.getElementById("key-json-"+id) as HTMLTextAreaElement).value;
  try{const answers=JSON.parse(raw);await addAnswerKeyVersion(id,{status,source_url,publisher,answers,notes:"Added through PrepCompass answer-key manager"});setMessage("Answer-key version saved for paper #"+id);setError("");await load()}
  catch(e){setError(e instanceof Error?e.message:"Answer-key JSON must be valid")}
 }
 async function upload(id:number,file?:File){
  if(!file)return;
  setBusy(true);setError("");setMessage("");
  try{const result=await uploadResourcePdf(id,file);setMessage("PDF processed: "+result.page_count+" pages, "+result.questions_extracted+" question candidates. "+result.extraction_status+". "+result.notice);await load()}
  catch(e){setError(e instanceof Error?e.message:"PDF upload failed")}
  finally{setBusy(false)}
 }
 if(!user)return <main className="auth-loading">Loading resource library…</main>;
 const questions=(coverage?.questions||[]).reduce((n:number,x:any)=>n+x.count,0);
 return <AppShell userName={user.display_name} title="PYQ documents">
  <div className="pc-page-heading"><div><div className="pc-kicker">SOURCE-PRESERVING CONTENT</div><h1>PYQ document library</h1><p>Paper identity and exam metadata are created by the automatic official-source pipeline. This page manages permitted local copies and answer-key versions.</p></div><div style={{display:"flex",gap:8,flexWrap:"wrap"}}><Link className="pc-primary" href="/pyq-library"><Search size={15}/> Discover and classify papers</Link><button className="pc-secondary" onClick={()=>load()}><RefreshCw size={15}/> Refresh</button></div></div>
  {error&&<div className="pc-alert">{error}</div>}{message&&<div className="pc-alert" style={{background:"var(--pc-success-soft,#edf7f1)",color:"var(--pc-success,#286d55)"}}><CheckCircle2 size={16}/>{message}</div>}
  <div className="pc-grid" style={{marginBottom:18}}>
   <section className="pc-panel"><div className="pc-stat-label">REGISTERED PAPERS</div><div className="pc-stat-value">{docs.length}</div><p className="pc-stat-note">Automatically mapped or previously registered</p></section>
   <section className="pc-panel"><div className="pc-stat-label">QUESTION RECORDS</div><div className="pc-stat-value">{questions}</div><p className="pc-stat-note">Extracted and manually entered questions</p></section>
   <section className="pc-panel"><div className="pc-stat-label">YOUR MOCK ATTEMPTS</div><div className="pc-stat-value">{coverage?.user_attempts||0}</div><p className="pc-stat-note">Practice attempts associated with your account</p></section>
  </div>
  <section className="pc-panel">
   <div className="pc-section-head"><div><div className="pc-kicker">CONTENT INVENTORY</div><h2 className="pc-section-title">Registered papers</h2></div><span className="pc-count">{docs.length} papers</span></div>
   {docs.length?docs.map(d=><article className="pc-session-row" key={d.id} style={{alignItems:"flex-start"}}>
    <span className="pc-action-icon"><FileText size={18}/></span>
    <div style={{flex:1,minWidth:0}}>
     <b>{d.title}</b><small>{d.exam_id} · {d.cycle_year} · {d.stage} · {d.paper_code}</small>
     <small>{d.rights_status.replaceAll("_"," ")} · {d.extraction_status||"metadata only"} · {d.page_count||0} pages</small>
     <a href={d.document_url} target="_blank" rel="noreferrer" className="pc-inline-link">Open official source <ExternalLink size={12}/></a>
    </div>
    <label className="pc-secondary pc-upload-control"><FileUp size={14}/> Attach permitted PDF<input type="file" accept="application/pdf,.pdf" disabled={busy||!["user_provided","public_domain","licensed"].includes(d.rights_status)} onChange={e=>upload(d.id,e.target.files?.[0])}/></label>
    <details className="pc-key-details"><summary>Manage answer keys</summary><div className="pc-key-form">
     <label className="pc-form">KEY STATUS<select id={"key-status-"+d.id}><option value="provisional">Provisional</option><option value="official">Official</option><option value="corrected">Corrected</option></select></label>
     <label className="pc-form">SOURCE URL<input id={"key-url-"+d.id} type="url" placeholder="Official answer-key URL"/></label>
     <label className="pc-form">PUBLISHER<input id={"key-publisher-"+d.id} defaultValue={d.publisher}/></label>
     <label className="pc-form">ANSWERS JSON — QUESTION NUMBER TO ANSWER<textarea id={"key-json-"+d.id} rows={3} placeholder={'{"1":{"option":"A"},"2":{"option":"C"}}'}/></label>
     <button className="pc-secondary" onClick={()=>answerKey(d.id)}>Save answer-key version</button>
    </div></details>
   </article>):<div className="pc-empty"><FileText size={24}/><h3>No paper records yet</h3><p>Start with official UPSC or UPPSC discovery. PrepCompass will create exam, year, stage and paper records automatically whenever the official listing provides enough metadata.</p><Link className="pc-primary" href="/pyq-library"><Search size={15}/> Open automatic PYQ discovery</Link></div>}
  </section>
  <section className="pc-panel" style={{marginTop:18}}><div className="pc-kicker">DATA QUALITY</div><h2 className="pc-section-title">Coverage and review status</h2><p className="pc-stat-note">{coverage?.notice||"Coverage is based on records entered, not proof of complete official archive coverage."}</p>
   <div className="pc-grid">{(coverage?.questions||[]).length?(coverage.questions.map((x:any,i:number)=><div key={i} className="pc-stat-note">{x.exam_id} · {x.stage} · {x.review_status}: <b>{x.count}</b></div>)):<div className="pc-empty">Question counts will appear here after PDFs are uploaded and questions are extracted or entered.</div>}</div>
  </section>
 </AppShell>;
}
