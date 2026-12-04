"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Check, ExternalLink, FileSearch, RefreshCw, ShieldCheck } from "lucide-react";
import AppShell from "@/components/AppShell";
import {
  getCurrentUser, getDiscoveredPyqMappings,
  getDiscoveredPyqPdfs, getPyqCoverageMatrix, getResourceSources,
  DiscoveredPyqLink, PyqLinkMapping,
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

  if(!user) return <main className="auth-loading">Loading official PYQ pipeline…</main>;

  return <AppShell userName={user.display_name} title="Official PYQ pipeline">
    <div className="pc-page-heading">
      <div><div className="pc-kicker">OFFICIAL SOURCES · AUTOMATIC CLASSIFICATION</div><h1>PYQ acquisition pipeline</h1>
      <p>PrepCompass discovers official papers, identifies exam/year/stage/paper, maps them to your selected exams and classifies eligible extracted questions in the background.</p></div>
      <button className="pc-secondary" disabled={busy} onClick={()=>refresh()}><RefreshCw size={15}/> Refresh</button>
    </div>
    {error && <div className="pc-alert">{error}</div>}
    {notice && <div className="pc-alert" style={{background:"var(--pc-success-soft, #edf7f1)",color:"var(--pc-success, #286d55)"}}>{notice}</div>}

    <section className="pc-panel" style={{marginBottom:16}}>
      <div className="pc-section-head"><div><div className="pc-kicker">AUTOMATED STEP 1</div><h2 className="pc-section-title">Official paper discovery</h2></div><ShieldCheck size={22}/></div>
      <p className="pc-stat-note">Only registered UPSC and UPPSC hosts are checked. Discovery captures the official link label and URL. If those contain enough evidence, paper metadata is created automatically; uncertain links are retained without guessed exam or year values.</p>
      <div className="pc-grid">
        <label className="pc-form">VIEW SOURCE<select value={sourceId} onChange={e=>setSourceId(e.target.value)}>{sources.map(s=><option key={s.source_id} value={s.source_id}>{s.title}</option>)}</select>
          {sources.find(s=>s.source_id===sourceId)?.landing_url && <a href={sources.find(s=>s.source_id===sourceId)!.landing_url} target="_blank" rel="noreferrer" style={{display:"inline-block",marginTop:8}}>Open publisher listing ↗</a>}
        </label>
        <p className="pc-stat-note">Discovery and metadata classification run automatically in the background. This page is for viewing the results; no candidate action is needed.</p>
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
              : link.metadata_status==="suggested" ? <div><b>{link.inferred_title||"Suggested paper identity"}</b><div className="pc-stat-note">{inferredExams.map(id=>examLabel[id]||id).join(", ")} · {link.inferred_cycle_year||"Year pending"} · {link.inferred_stage||"Stage pending"} · {link.inferred_paper_code||"Paper pending"}</div><div className="pc-stat-note">AI confidence {Math.round((link.inference_confidence||0)*100)}% · awaiting automatic confidence validation</div></div>
              : link.metadata_status==="needs_review" ? <span className="pc-stat-note">Low-confidence metadata is queued for automatic reprocessing; no candidate review is required</span>
              : <span className="pc-stat-note">Awaiting enough official metadata; no details have been invented</span>}</td>
          </tr>;
        })}
      </tbody></table></div> : <div className="pc-empty"><FileSearch size={22}/><p>No links are recorded for this source yet. The background worker will check the publisher listing on its next scheduled run.</p></div>}
    </section>

    <section className="pc-panel" style={{marginBottom:16}}>
      <div className="pc-section-head"><div><div className="pc-kicker">AUTOMATED STEPS 2–4</div><h2 className="pc-section-title">Automatically mapped papers</h2><p className="pc-stat-note">The background worker extracts and classifies questions. No individual topic tagging or classification action is required.</p></div></div>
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
          {m.rights_status==="link_only" && <p className="pc-stat-note">Publisher-hosted source link. PrepCompass keeps this as a searchable reference and will only ingest the file if its reuse terms permit it.</p>}
          {paper?.file_size && paper.file_size>0 && paper.verification_status!=="verified" && <p className="pc-stat-note">Automated extraction is available; the document remains excluded from scored mocks until integrity and source checks pass.</p>}
          {paper?.verification_status==="verified" && <span className="pc-count"><Check size={13}/> Paper verified</span>}
        </article>;
      }) : <div className="pc-empty"><p>Paper records appear automatically as the scheduled source worker discovers and classifies official links. Ambiguous records are retried automatically; no candidate tagging or review is required.</p></div>}

    </section>

    <section className="pc-panel">
      <div className="pc-section-head"><div><div className="pc-kicker">STEP 5</div><h2 className="pc-section-title">Recorded PYQ coverage</h2></div><ExternalLink size={20}/></div>
      {coverage?.notice && <p className="pc-stat-note">{coverage.notice}</p>}
      {coverage?.papers.length ? <div style={{overflowX:"auto"}}><table className="pc-table"><thead><tr><th>Exam</th><th>Year</th><th>Stage</th><th>Paper</th><th>File status</th><th>Questions</th><th>Approved</th></tr></thead><tbody>
        {coverage.papers.map(p=><tr key={p.id}><td>{examLabel[p.exam_id]||p.exam_id}</td><td>{p.cycle_year}</td><td>{p.stage}</td><td>{p.paper_code} · {p.title}</td><td>{p.verification_status} / {p.extraction_status}</td><td>{p.extracted_questions}</td><td>{p.approved_questions}</td></tr>)}
      </tbody></table></div> : <div className="pc-empty"><p>No source documents are currently eligible for local extraction. Official links and metadata continue to be collected automatically; files are only ingested when reuse rights allow it.</p></div>}
      <div className="pc-review-source">{coverage?.discovery_candidates.map((x,i)=><span key={i}>{x.source_id}: {x.review_status} — {x.count}</span>)}</div>
    </section>
  </AppShell>;
}
