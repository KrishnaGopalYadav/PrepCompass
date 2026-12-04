"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Check, Download, ExternalLink, FileSearch, RefreshCw, ShieldCheck, Upload } from "lucide-react";
import AppShell from "@/components/AppShell";
import {
  acquireMappedOfficialPyq, discoverOfficialPyqPdfs, getCurrentUser, getDiscoveredPyqMappings,
  getDiscoveredPyqPdfs, getPyqCoverageMatrix, getResourceSources,
  updatePyqRights, uploadResourcePdf, verifyPyqDocument, autoClassifyPendingPyqs, DiscoveredPyqLink, PyqLinkMapping,
  PyqCoverageMatrix, ResourceSource, User
} from "@/lib/api";

const AUTOMATED_SOURCES = new Set(["upsc-pyq-current","upsc-pyq-archive","upsc-exam-details","uppsc-pyq"]);
const examLabel: Record<string,string> = {
  upsc_cse:"UPSC CSE", upsc_ifos:"UPSC IFoS", uppsc_pcs:"UPPSC PCS", uppsc_acf_rfo:"UPPSC ACF/RFO"
};

export default function PyqLibraryPage() {
  const router = useRouter();
  const [user,setUser] = useState<User|null>(null);
  const [sources,setSources] = useState<ResourceSource[]>([]);
  const [sourceId,setSourceId] = useState("upsc-pyq-current");
  const [links,setLinks] = useState<DiscoveredPyqLink[]>([]);
  const [mappings,setMappings] = useState<PyqLinkMapping[]>([]);
  const [coverage,setCoverage] = useState<PyqCoverageMatrix|null>(null);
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
  useEffect(() => {
    if(user) refresh().catch(e => setError(e instanceof Error ? e.message : "Could not load PYQ registry"));
  },[user,sourceId]);

  async function discover() {
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await discoverOfficialPyqPdfs(sourceId);
      setNotice(`Discovery complete: ${result.discovered_this_check} links checked, ${result.auto_mapped} new paper mappings created automatically, ${result.needs_metadata_review} links need more source metadata. No paper mapping form is required.`);
      await refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "Discovery failed"); }
    finally { setBusy(false); }
  }


  async function saveRights(documentId:number) {
    const rights = (document.getElementById(`rights-${documentId}`) as HTMLSelectElement).value as
      "link_only"|"licensed"|"public_domain"|"user_provided"|"permission_pending";
    const confirmed = (document.getElementById(`rights-confirmed-${documentId}`) as HTMLInputElement).checked;
    const note = (document.getElementById(`rights-note-${documentId}`) as HTMLTextAreaElement).value;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await updatePyqRights(documentId,{rights_status:rights,rights_confirmed:confirmed,reviewer_note:note});
      setNotice(result.notice);
      await refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "Could not save rights status"); }
    finally { setBusy(false); }
  }

  async function uploadUserCopy(documentId:number) {
    const file = (document.getElementById(`pdf-${documentId}`) as HTMLInputElement).files?.[0];
    if(!file) { setError("Choose the PDF copy you are entitled to use."); return; }
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await uploadResourcePdf(documentId,file);
      setNotice(`Your PDF was processed: ${result.page_count} pages and ${result.questions_extracted} question candidates. Extracted questions remain pending review.`);
      await refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "PDF upload failed"); }
    finally { setBusy(false); }
  }

  async function acquire(mapping:PyqLinkMapping) {
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await acquireMappedOfficialPyq(mapping.document_id);
      setNotice(`PDF acquired and processed: ${result.page_count} pages, ${result.questions_extracted} question candidates. Topic classification ran automatically; extraction quality and answer-key checks remain separate.`);
      await refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "Acquisition failed"); }
    finally { setBusy(false); }
  }

  async function classifyAllPending() {
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await autoClassifyPendingPyqs();
      setNotice(`AI classification processed ${result.questions_processed} questions across ${result.documents_processed} papers; ${result.questions_classified} received topic mappings and ${result.questions_needing_review} remain flagged for low-confidence review.`);
      await refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "Automatic classification failed"); }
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

  if(!user) return <main className="auth-loading">Loading official PYQ pipeline…</main>;

  return <AppShell userName={user.display_name} title="Official PYQ pipeline">
    <div className="pc-page-heading">
      <div><div className="pc-kicker">OFFICIAL SOURCES · AUTOMATIC CLASSIFICATION</div><h1>PYQ acquisition pipeline</h1>
      <p>Discover official papers. PrepCompass automatically identifies exam, year, stage and paper from the official link context, then classifies extracted questions by subject and syllabus topic.</p></div>
      <button className="pc-secondary" disabled={busy} onClick={()=>refresh()}><RefreshCw size={15}/> Refresh</button>
    </div>
    {error && <div className="pc-alert">{error}</div>}
    {notice && <div className="pc-alert" style={{background:"var(--pc-success-soft, #edf7f1)",color:"var(--pc-success, #286d55)"}}>{notice}</div>}

    <section className="pc-panel" style={{marginBottom:16}}>
      <div className="pc-section-head"><div><div className="pc-kicker">STEP 1</div><h2 className="pc-section-title">Discover official papers</h2></div><ShieldCheck size={22}/></div>
      <p className="pc-stat-note">Only registered UPSC and UPPSC hosts are checked. Discovery captures the official link label and URL. If those contain enough evidence, paper metadata is created automatically; uncertain links are retained without guessed exam or year values.</p>
      <div className="pc-grid">
        <label className="pc-form">OFFICIAL SOURCE<select value={sourceId} onChange={e=>setSourceId(e.target.value)}>{sources.map(s=><option key={s.source_id} value={s.source_id}>{s.title}</option>)}</select>
          {sources.find(s=>s.source_id===sourceId)?.landing_url && <a href={sources.find(s=>s.source_id===sourceId)!.landing_url} target="_blank" rel="noreferrer" style={{display:"inline-block",marginTop:8}}>Open official source listing ↗</a>}
        </label>
        <div className="pc-form-actions" style={{alignItems:"end"}}><button className="pc-primary" disabled={busy} onClick={discover}><FileSearch size={15}/> Discover and auto-classify</button></div>
      </div>
      <div className="pc-review-source"><span>Registered official sources: {sources.length}</span><span>Discovered candidates: {links.length}</span><span>Auto-mapped papers: {mappings.length}</span></div>
      {links.length ? <div style={{overflowX:"auto"}}><table className="pc-table"><thead><tr><th>Official PDF URL</th><th>Last seen</th><th>Discovery checks</th><th>Automatic mapping</th></tr></thead><tbody>
        {links.map(link=>{
          const matched=mappings.filter(m=>m.document_url===link.document_url);
          let inferredExams:string[]=[];
          try { inferredExams=JSON.parse(link.inferred_exam_ids_json||"[]"); } catch { inferredExams=[]; }
          return <tr key={link.document_url}>
            <td style={{maxWidth:390,wordBreak:"break-all"}}><a href={link.document_url} target="_blank" rel="noreferrer">{link.document_url}</a></td>
            <td>{new Date(link.last_seen_at).toLocaleDateString()}</td><td>{link.discovery_count}</td>
            <td>{matched.length ? matched.map(m=><div key={m.document_id}>{examLabel[m.exam_id]||m.exam_id} · {m.cycle_year} · {m.stage} · {m.paper_code}</div>)
              : link.metadata_status==="suggested" ? <div><b>{link.inferred_title||"Suggested paper identity"}</b><div className="pc-stat-note">{inferredExams.map(id=>examLabel[id]||id).join(", ")} · {link.inferred_cycle_year||"Year pending"} · {link.inferred_stage||"Stage pending"} · {link.inferred_paper_code||"Paper pending"}</div><div className="pc-stat-note">AI confidence {Math.round((link.inference_confidence||0)*100)}% · still awaiting identity review</div></div>
              : link.metadata_status==="needs_review" ? <span className="pc-stat-note">Metadata suggestion needs review; no paper identity has been approved</span>
              : <span className="pc-stat-note">Awaiting enough official metadata; no details have been invented</span>}</td>
          </tr>;
        })}
      </tbody></table></div> : <div className="pc-empty"><FileSearch size={22}/><p>No links are recorded for this source yet. Run discovery to populate the registry from its official listing.</p></div>}
    </section>

    <section className="pc-panel" style={{marginBottom:16}}>
      <div className="pc-section-head"><div><div className="pc-kicker">STEP 2–4</div><h2 className="pc-section-title">Automatically mapped papers</h2><p className="pc-stat-note">Question-level classification is performed in batches by the AI agent. No individual topic tagging is expected from candidates.</p></div><button className="pc-primary" disabled={busy} onClick={classifyAllPending}><RefreshCw size={14}/> Classify all pending questions</button></div>
      {mappings.length ? mappings.map(m=>{
        const paper=coverage?.papers.find(p=>p.id===m.document_id);
        return <article key={m.document_id} className="pc-review-source" style={{padding:"14px 0",borderBottom:"1px solid var(--pc-border, #e5e7eb)",alignItems:"flex-start"}}>
          <div style={{minWidth:0,flex:1}}>
            <b>{m.title}</b>
            <div className="pc-stat-note">{examLabel[m.exam_id]||m.exam_id} · {m.cycle_year} · {m.stage} · {m.paper_code} · {m.language.toUpperCase()}</div>
            <div className="pc-stat-note">Identity: {m.review_status.replaceAll("_"," ")} · Rights: {m.rights_status.replaceAll("_"," ")}</div>
            <small style={{wordBreak:"break-all"}}>{m.document_url}</small>
          </div>
          {m.review_status==="pending_review" && <p className="pc-stat-note">This record did not reach the automatic metadata-confidence threshold. It remains a source candidate; PrepCompass will retry classification on a later source refresh. No manual topic tagging is required.</p>}{m.review_status==="auto_classified" && <span className="pc-count"><Check size={13}/> Metadata auto-classified</span>}
          {(m.review_status==="approved" || m.review_status==="auto_classified") && m.rights_status==="permission_pending" && <details style={{minWidth:280}}>
            <summary className="pc-secondary">Confirm rights basis</summary>
            <div className="pc-panel" style={{marginTop:8,padding:12}}>
              <label className="pc-form">RIGHTS STATUS
                <select id={`rights-${m.document_id}`} defaultValue="user_provided">
                  <option value="user_provided">I will upload my own permitted copy</option>
                  <option value="licensed">I have a licence permitting storage</option>
                  <option value="public_domain">I confirm this copy is public domain</option>
                  <option value="link_only">Keep official link only</option>
                </select>
              </label>
              <label className="pc-form"><input id={`rights-confirmed-${m.document_id}`} type="checkbox"/> I confirm this rights status is accurate</label>
              <label className="pc-form">REVIEW NOTE<textarea id={`rights-note-${m.document_id}`} rows={2} minLength={10} defaultValue="I checked the applicable rights basis for this copy."/></label>
              <button className="pc-primary" disabled={busy} onClick={()=>saveRights(m.document_id)}>Save rights status</button>
            </div>
          </details>}
          {(m.review_status==="approved" || m.review_status==="auto_classified") && m.rights_status==="user_provided" && (!paper?.file_size || paper.file_size===0) && <div style={{minWidth:240}}>
            <label className="pc-form">YOUR PERMITTED PDF COPY<input id={`pdf-${m.document_id}`} type="file" accept="application/pdf,.pdf"/></label>
            <button className="pc-primary" disabled={busy} onClick={()=>uploadUserCopy(m.document_id)}><Upload size={14}/> Upload and extract</button>
          </div>}
          {(m.review_status==="approved" || m.review_status==="auto_classified") && ["licensed","public_domain"].includes(m.rights_status) && (!paper?.file_size || paper.file_size===0) && <button className="pc-primary" disabled={busy} onClick={()=>acquire(m)}><Download size={14}/> Acquire and extract</button>}
          {(m.review_status==="approved" || m.review_status==="auto_classified") && paper?.file_size && paper.file_size>0 && paper.verification_status!=="verified" && <details style={{minWidth:260}}>
            <summary className="pc-secondary">Verify paper completeness</summary>
            <form onSubmit={e=>verifyPaper(e,m.document_id)} className="pc-panel" style={{marginTop:8,padding:12}}>
              <label className="pc-form"><input type="checkbox" name="identity_confirmed" required/> Paper identity and title match the official listing</label>
              <label className="pc-form"><input type="checkbox" name="page_count_confirmed" required/> Page count and page sequence checked</label>
              <label className="pc-form"><input type="checkbox" name="completeness_confirmed" required/> All pages and questions appear complete</label>
              <label className="pc-form"><input type="checkbox" name="source_authority_confirmed" required/> Source authority and URL checked</label>
              <label className="pc-form"><input type="checkbox" name="rights_confirmed" required/> Storage rights confirmed for this copy</label>
              <label className="pc-form">REVIEW NOTE<textarea name="reviewer_note" minLength={10} required rows={2} placeholder="What did you check?"/></label>
              <button className="pc-primary" type="submit" disabled={busy}>Confirm paper verification</button>
            </form>
          </details>}
          {paper?.verification_status==="verified" && <span className="pc-count"><Check size={13}/> Paper verified</span>}
        </article>;
      }) : <div className="pc-empty"><p>Paper records appear here automatically when the official link contains a clear exam, year, stage and paper identity. Discover a source above to begin; ambiguous links remain visible rather than being assigned guessed metadata.</p></div>}
      <div className="pc-form-actions"><button className="pc-secondary" onClick={()=>router.push("/pyq-review")}><Check size={14}/> Open question review queue</button></div>
    </section>

    <section className="pc-panel">
      <div className="pc-section-head"><div><div className="pc-kicker">STEP 5</div><h2 className="pc-section-title">Recorded PYQ coverage</h2></div><ExternalLink size={20}/></div>
      {coverage?.notice && <p className="pc-stat-note">{coverage.notice}</p>}
      {coverage?.papers.length ? <div style={{overflowX:"auto"}}><table className="pc-table"><thead><tr><th>Exam</th><th>Year</th><th>Stage</th><th>Paper</th><th>File status</th><th>Questions</th><th>Approved</th></tr></thead><tbody>
        {coverage.papers.map(p=><tr key={p.id}><td>{examLabel[p.exam_id]||p.exam_id}</td><td>{p.cycle_year}</td><td>{p.stage}</td><td>{p.paper_code} · {p.title}</td><td>{p.verification_status} / {p.extraction_status}</td><td>{p.extracted_questions}</td><td>{p.approved_questions}</td></tr>)}
      </tbody></table></div> : <div className="pc-empty"><p>No papers have been acquired or uploaded yet. Automatic metadata mapping is independent of file storage; add a permitted copy to begin extraction and question-level subject/topic classification.</p></div>}
      <div className="pc-review-source">{coverage?.discovery_candidates.map((x,i)=><span key={i}>{x.source_id}: {x.review_status} — {x.count}</span>)}</div>
    </section>
  </AppShell>;
}
