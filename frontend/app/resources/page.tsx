"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ExternalLink, FileText, RefreshCw, Search } from "lucide-react";
import AppShell from "@/components/AppShell";
import { getCurrentUser, getResourceDocuments, getResourceCoverage, User, ResourceDocument } from "@/lib/api";

export default function ResourcesPage() {
  const router = useRouter();
  const [user,setUser] = useState<User|null>(null);
  const [docs,setDocs] = useState<ResourceDocument[]>([]);
  const [coverage,setCoverage] = useState<any>(null);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");

  async function load() {
    setLoading(true); setError("");
    try {
      const [documents,summary] = await Promise.all([getResourceDocuments(),getResourceCoverage()]);
      setDocs(documents.items); setCoverage(summary);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the official PYQ archive");
    } finally { setLoading(false); }
  }

  useEffect(() => {
    getCurrentUser().then(setUser).catch(() => router.replace("/login"));
  },[router]);
  useEffect(() => { if(user) load(); },[user]);

  if(!user) return <main className="auth-loading">Loading official PYQ archive…</main>;
  const questions = (coverage?.questions||[]).reduce((total:number,item:any)=>total+item.count,0);

  return <AppShell userName={user.display_name} title="PYQ documents">
    <div className="pc-page-heading">
      <div><div className="pc-kicker">AUTOMATIC OFFICIAL-SOURCE REGISTRY</div><h1>PYQ document library</h1>
      <p>PrepCompass discovers official papers, identifies their exam metadata and classifies eligible questions automatically. This library is read-only; candidates do not upload, tag, verify or manage answer keys.</p></div>
      <div style={{display:"flex",gap:8,flexWrap:"wrap"}}>
        <button className="pc-secondary" onClick={load} disabled={loading}><RefreshCw size={15}/> Refresh</button>
        <a className="pc-primary" href="/pyq-library"><Search size={15}/> View automatic PYQ discovery</a>
      </div>
    </div>
    {error&&<div className="pc-alert">{error}</div>}
    <div className="pc-grid" style={{marginBottom:18}}>
      <section className="pc-panel"><div className="pc-stat-label">REGISTERED PAPERS</div><div className="pc-stat-value">{docs.length}</div><p className="pc-stat-note">Automatically mapped official papers</p></section>
      <section className="pc-panel"><div className="pc-stat-label">QUESTION RECORDS</div><div className="pc-stat-value">{questions}</div><p className="pc-stat-note">Questions extracted from eligible sources</p></section>
      <section className="pc-panel"><div className="pc-stat-label">YOUR MOCK ATTEMPTS</div><div className="pc-stat-value">{coverage?.user_attempts||0}</div><p className="pc-stat-note">Practice attempts associated with your account</p></section>
    </div>
    <section className="pc-panel">
      <div className="pc-section-head"><div><div className="pc-kicker">CONTENT INVENTORY</div><h2 className="pc-section-title">Registered official papers</h2></div><span className="pc-count">{docs.length} papers</span></div>
      {loading ? <div className="pc-empty">Loading automatically collected papers…</div> : docs.length ? docs.map(document=><article className="pc-session-row" key={document.id} style={{alignItems:"flex-start"}}>
        <span className="pc-action-icon"><FileText size={18}/></span>
        <div style={{flex:1,minWidth:0}}>
          <b>{document.title}</b>
          <small>{document.exam_id} · {document.cycle_year} · {document.stage} · {document.paper_code}</small>
          <small>{document.rights_status.replaceAll("_"," ")} · {document.extraction_status||"metadata only"} · {document.page_count||0} pages</small>
          <a href={document.document_url} target="_blank" rel="noreferrer" className="pc-inline-link">Open publisher-hosted paper <ExternalLink size={12}/></a>
        </div>
      </article>) : <div className="pc-empty"><FileText size={24}/><h3>No paper records yet</h3><p>The background worker checks registered UPSC and UPPSC official sources and adds paper records automatically. No manual discovery or classification is required.</p></div>}
    </section>
    <section className="pc-panel" style={{marginTop:18}}>
      <div className="pc-kicker">AUTOMATIC DATA QUALITY</div><h2 className="pc-section-title">Coverage and extraction status</h2>
      <p className="pc-stat-note">{coverage?.notice||"Coverage reflects collected records, not a claim that every historical paper has been acquired."}</p>
      <div className="pc-grid">{(coverage?.questions||[]).length ? coverage.questions.map((item:any,index:number)=><div key={index} className="pc-stat-note">{item.exam_id} · {item.stage} · {item.review_status}: <b>{item.count}</b></div>) : <div className="pc-empty">Question counts will populate automatically when a source document is eligible for extraction under its reuse terms.</div>}</div>
    </section>
  </AppShell>;
}
