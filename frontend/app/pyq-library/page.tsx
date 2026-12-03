"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Check, Download, ExternalLink, FileSearch, RefreshCw, ShieldCheck } from "lucide-react";
import AppShell from "@/components/AppShell";
import {
  acquireMappedOfficialPyq, discoverOfficialPyqPdfs, getCurrentUser, getDiscoveredPyqMappings,
  getDiscoveredPyqPdfs, getPyqCoverageMatrix, getResourceSources, mapDiscoveredPyq,
  reviewDiscoveredPyqMapping, verifyPyqDocument, DiscoveredPyqLink, PyqLinkMapping, PyqCoverageMatrix,
  ResourceSource, User
} from "@/lib/api";

const AUTOMATED_SOURCES = new Set(["upsc-pyq-current","upsc-pyq-archive","upsc-exam-details","uppsc-pyq"]);

export default function PyqLibraryPage() {
  const router = useRouter();
  const [user,setUser] = useState<User|null>(null);
  const [sources,setSources] = useState<ResourceSource[]>([]);
  const [sourceId,setSourceId] = useState("upsc-pyq-current");
  const [links,setLinks] = useState<DiscoveredPyqLink[]>([]);
  const [mappings,setMappings] = useState<PyqLinkMapping[]>([]);
  const [coverage,setCoverage] = useState<PyqCoverageMatrix|null>(null);
  const [selected,setSelected] = useState<DiscoveredPyqLink|null>(null);
  const [examId,setExamId] = useState("upsc_cse");
  const [year,setYear] = useState(String(new Date().getFullYear()-1));
  const [stage,setStage] = useState("preliminary");
  const [paperCode,setPaperCode] = useState("GS-I");
  const [title,setTitle] = useState("");
  const [language,setLanguage] = useState("en");
  const [rights,setRights] = useState("permission_pending");
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [notice,setNotice] = useState("");

  async function refresh() {
    const [l,m,c] = await Promise.all([
      getDiscoveredPyqPdfs(sourceId), getDiscoveredPyqMappings(), getPyqCoverageMatrix()
    ]);
    setLinks(l.items); setMappings(m.items); setCoverage(c);
  }
  useEffect(() => {
    getCurrentUser().then(async u => {
      setUser(u);
      const result = await getResourceSources();
      setSources(result.items.filter(s => AUTOMATED_SOURCES.has(s.source_id)));
    }).catch(() => router.replace("/login"));
  },[router]);
  useEffect(() => { if(user) refresh().catch(e => setError(e instanceof Error ? e.message : "Could not load PYQ registry")); },[user,sourceId]);

  async function discover() {
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await discoverOfficialPyqPdfs(sourceId);
      setNotice(`Discovery check complete: ${result.discovered_this_check} PDF links found; ${result.total_candidates} candidates in the registry.`);
      await refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "Discovery failed"); }
    finally { setBusy(false); }
  }

  async function submitMapping(e:FormEvent) {
    e.preventDefault();
    if(!selected) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await mapDiscoveredPyq({
        source_id:selected.source_id, document_url:selected.document_url, exam_id:examId,
        cycle_year:Number(year), stage, paper_code:paperCode, title, language, publisher:"UPSC / UPPSC",
        rights_status:rights
      });
      setNotice(`Paper record #${result.document_id} created. Confirm the metadata before acquisition.`);
      setSelected(null); setTitle("");
      await refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "Could not map the candidate"); }
    finally { setBusy(false); }
  }

  async function review(documentId:number, decision:"approve"|"reject") {
    setBusy(true); setError(""); setNotice("");
    try {
      await reviewDiscoveredPyqMapping(documentId,decision,"Paper identity checked against the official listing.");
      setNotice(decision === "approve" ? "Paper identity approved. Acquisition is available only when rights status permits it." : "Mapping rejected.");
      await refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "Review failed"); }
    finally { setBusy(false); }
  }

  async function verifyPaper(e:FormEvent<HTMLFormElement>, documentId:number) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await verifyPyqDocument(documentId,{
        identity_confirmed:form.get("identity_confirmed")==="on",
        page_count_confirmed:form.get("page_count_confirmed")==="on",
        completeness_confirmed:form.get("completeness_confirmed")==="on",
        source_authority_confirmed:form.get("source_authority_confirmed")==="on",
        rights_confirmed:form.get("rights_confirmed")==="on",
        reviewer_note:String(form.get("reviewer_note")||"")
      });
      setNotice(result.notice);
      await refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "Paper verification failed"); }
    finally { setBusy(false); }
  }

  async function acquire(mapping:PyqLinkMapping) {
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await acquireMappedOfficialPyq(mapping.document_id);
      setNotice(`PDF acquired and processed: ${result.page_count} pages, ${result.questions_extracted} question candidates. All extracted questions still require human review.`);
      await refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "Acquisition failed"); }
    finally { setBusy(false); }
  }

  if(!user) return <main className="auth-loading">Loading official PYQ pipeline…</main>;
  return <AppShell userName={user.display_name} title="Official PYQ pipeline">
    <div className="pc-page-heading">
      <div><div className="pc-kicker">OFFICIAL SOURCES · TRACEABLE INGESTION</div><h1>PYQ acquisition pipeline</h1>
      <p>Discover official PDF links, manually map paper identity, review metadata, acquire permitted files and verify extracted questions.</p></div>
      <button className="pc-secondary" disabled={busy} onClick={()=>refresh()}><RefreshCw size={15}/> Refresh</button>
    </div>
    {error && <div className="pc-alert">{error}</div>}
    {notice && <div className="pc-alert" style={{background:"var(--pc-success-soft, #edf7f1)",color:"var(--pc-success, #286d55)"}}>{notice}</div>}

    <section className="pc-panel" style={{marginBottom:16}}>
      <div className="pc-section-head"><div><div className="pc-kicker">STEP 1</div><h2 className="pc-section-title">Discover official PDF links</h2></div><ShieldCheck size={22}/></div>
      <p className="pc-stat-note">Automated discovery is restricted to registered UPSC and UPPSC hosts. It records links only; it does not guess exam, year or paper metadata.</p>
      <div className="pc-grid">
        <label className="pc-form">OFFICIAL SOURCE<select value={sourceId} onChange={e=>setSourceId(e.target.value)}>{sources.map(s=><option key={s.source_id} value={s.source_id}>{s.title}</option>)}</select>
          {sources.find(s=>s.source_id===sourceId)?.landing_url && <a href={sources.find(s=>s.source_id===sourceId)!.landing_url} target="_blank" rel="noreferrer" style={{display:"inline-block",marginTop:8}}>Open official source listing ↗</a>}
        </label>
        <div className="pc-form-actions" style={{alignItems:"end"}}><button className="pc-primary" disabled={busy} onClick={discover}><FileSearch size={15}/> Discover PDFs</button></div>
      </div>
      <div className="pc-review-source"><span>Registered sources: {sources.length}</span><span>Discovered candidates: {links.length}</span></div>
      {links.length ? <div style={{overflowX:"auto"}}><table className="pc-table"><thead><tr><th>Official PDF URL</th><th>Seen</th><th>Checks</th><th>Status</th><th></th></tr></thead><tbody>
        {links.map(link=><tr key={link.document_url}><td style={{maxWidth:420,wordBreak:"break-all"}}>{link.document_url}</td><td>{new Date(link.last_seen_at).toLocaleDateString()}</td><td>{link.discovery_count}</td><td>{link.review_status}</td><td><button className="pc-secondary" disabled={busy} onClick={()=>{setSelected(link);setTitle("");}}>Map paper</button></td></tr>)}
      </tbody></table></div> : <div className="pc-empty"><FileSearch size={22}/><p>No candidates recorded for this source yet. Run a discovery check.</p></div>}
    </section>

    {selected && <section className="pc-panel" style={{marginBottom:16}}>
      <div className="pc-section-head"><div><div className="pc-kicker">STEP 2</div><h2 className="pc-section-title">Map candidate to an exam paper</h2></div><button className="pc-secondary" onClick={()=>setSelected(null)}>Cancel</button></div>
      <p className="pc-stat-note" style={{wordBreak:"break-all"}}>{selected.document_url}</p>
      <form onSubmit={submitMapping}>
        <div className="pc-grid">
          <label className="pc-form">EXAM<select value={examId} onChange={e=>setExamId(e.target.value)}><option value="upsc_cse">UPSC CSE</option><option value="upsc_ifos">UPSC IFoS</option><option value="uppsc_pcs">UPPSC PCS</option><option value="uppsc_acf_rfo">UPPSC ACF/RFO</option></select></label>
          <label className="pc-form">EXAM CYCLE YEAR<input type="number" min="1990" max="2035" value={year} onChange={e=>setYear(e.target.value)} required/></label>
          <label className="pc-form">STAGE<select value={stage} onChange={e=>setStage(e.target.value)}><option value="preliminary">Preliminary</option><option value="mains">Mains</option><option value="interview">Interview</option><option value="preliminary_and_mains">Preliminary and Mains</option></select></label>
          <label className="pc-form">PAPER CODE<input value={paperCode} onChange={e=>setPaperCode(e.target.value)} required/></label>
          <label className="pc-form">PAPER TITLE<input value={title} onChange={e=>setTitle(e.target.value)} minLength={3} maxLength={240} required placeholder="Enter the exact paper title"/></label>
          <label className="pc-form">LANGUAGE<select value={language} onChange={e=>setLanguage(e.target.value)}><option value="en">English</option><option value="hi">Hindi</option><option value="en-hi">English / Hindi</option></select></label>
          <label className="pc-form">FILE RIGHTS STATUS<select value={rights} onChange={e=>setRights(e.target.value)}><option value="permission_pending">Permission pending — link only</option><option value="link_only">Link only</option><option value="user_provided">User-provided copy</option><option value="licensed">Licensed for storage</option><option value="public_domain">Public domain</option></select></label>
        </div>
        <p className="pc-stat-note">Paper metadata is your explicit assertion and starts in pending review. File acquisition remains blocked until the mapping is approved and a permitted rights status is selected.</p>
        <div className="pc-form-actions"><button className="pc-primary" type="submit" disabled={busy || !title.trim()}>Save mapping for review</button></div>
      </form>
    </section>}

    <section className="pc-panel" style={{marginBottom:16}}>
      <div className="pc-section-head"><div><div className="pc-kicker">STEP 3–4</div><h2 className="pc-section-title">Paper identity review and acquisition</h2></div></div>
      {mappings.length ? mappings.map(m=><div key={m.document_id} className="pc-review-source" style={{padding:"12px 0",borderBottom:"1px solid var(--pc-border, #e5e7eb)",alignItems:"center"}}>
        <div style={{minWidth:0,flex:1}}><b>{m.title}</b><div className="pc-stat-note">{m.exam_id} · {m.cycle_year} · {m.stage} · {m.paper_code} · rights: {m.rights_status}</div><small style={{wordBreak:"break-all"}}>{m.document_url}</small></div>
        <span className="pc-count">{m.review_status}</span>
        {m.review_status==="pending_review" && <><button className="pc-secondary" disabled={busy} onClick={()=>review(m.document_id,"reject")}>Reject</button><button className="pc-primary" disabled={busy} onClick={()=>review(m.document_id,"approve")}><Check size={14}/> Approve</button></>}
        {m.review_status==="approved" && (() => {
          const paper = coverage?.papers.find(p=>p.id===m.document_id);
          if (paper?.verification_status==="verified") return <span className="pc-count"><Check size={13}/> Paper verified</span>;
          if (paper?.file_size && paper.file_size>0) return <details style={{minWidth:260}}>
            <summary className="pc-secondary">Verify extracted paper</summary>
            <form onSubmit={e=>verifyPaper(e,m.document_id)} className="pc-panel" style={{marginTop:8,padding:12}}>
              <label className="pc-form"><input type="checkbox" name="identity_confirmed" required/> Paper identity and title match the official listing</label>
              <label className="pc-form"><input type="checkbox" name="page_count_confirmed" required/> Page count and page sequence checked</label>
              <label className="pc-form"><input type="checkbox" name="completeness_confirmed" required/> All pages and questions appear complete</label>
              <label className="pc-form"><input type="checkbox" name="source_authority_confirmed" required/> Source authority and URL checked</label>
              <label className="pc-form"><input type="checkbox" name="rights_confirmed" required/> Storage rights confirmed for this copy</label>
              <label className="pc-form">REVIEW NOTE<textarea name="reviewer_note" minLength={10} required rows={2} placeholder="What did you check?"/></label>
              <button className="pc-primary" type="submit" disabled={busy}>Confirm paper verification</button>
            </form>
          </details>;
          if (["licensed","public_domain"].includes(m.rights_status)) return <button className="pc-primary" disabled={busy} onClick={()=>acquire(m)}><Download size={14}/> Acquire & extract</button>;
          return <span className="pc-stat-note">Attach a permitted user-provided copy in PYQ documents</span>;
        })()}
      </div>) : <div className="pc-empty"><p>No paper mappings yet. Map a discovered link to begin review.</p></div>}
      <div className="pc-form-actions"><button className="pc-secondary" onClick={()=>router.push("/pyq-review")}><Check size={14}/> Open question review queue</button></div>
    </section>

    <section className="pc-panel">
      <div className="pc-section-head"><div><div className="pc-kicker">STEP 5</div><h2 className="pc-section-title">Recorded coverage matrix</h2></div><ExternalLink size={20}/></div>
      {coverage?.notice && <p className="pc-stat-note">{coverage.notice}</p>}
      {coverage?.papers.length ? <div style={{overflowX:"auto"}}><table className="pc-table"><thead><tr><th>Exam</th><th>Year</th><th>Stage</th><th>Paper</th><th>File status</th><th>Questions</th><th>Approved</th></tr></thead><tbody>
        {coverage.papers.map((p,i)=><tr key={i}><td>{p.exam_id}</td><td>{p.cycle_year}</td><td>{p.stage}</td><td>{p.paper_code} · {p.title}</td><td>{p.verification_status} / {p.extraction_status}</td><td>{p.extracted_questions}</td><td>{p.approved_questions}</td></tr>)}
      </tbody></table></div> : <div className="pc-empty"><p>No paper records yet. Coverage grows as papers are mapped and processed.</p></div>}
      <div className="pc-review-source">{coverage?.discovery_candidates.map((x,i)=><span key={i}>{x.source_id}: {x.review_status} — {x.count}</span>)}</div>
    </section>
  </AppShell>;
}
