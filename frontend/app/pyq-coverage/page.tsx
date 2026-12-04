"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import AppShell from "@/components/AppShell";
import { getCurrentUser, getSyllabusPyqCoverage, reclassifyPendingPyqQuestions, SyllabusPyqCoverageReport, User } from "@/lib/api";

const exams = [
  ["upsc_cse","UPSC CSE"],["upsc_ifos","UPSC IFoS"],
  ["uppsc_pcs","UPPSC PCS"],["uppsc_acf_rfo","UPPSC ACF/RFO"],
] as const;

export default function PyqCoveragePage() {
  const router = useRouter();
  const [user,setUser] = useState<User|null>(null);
  const [exam,setExam] = useState("upsc_cse");
  const [cycle,setCycle] = useState("");
  const [stage,setStage] = useState("");
  const [report,setReport] = useState<SyllabusPyqCoverageReport|null>(null);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");
  const [actionNotice,setActionNotice] = useState("");
  const [backfillBusy,setBackfillBusy] = useState(false);

  useEffect(() => {
    getCurrentUser().then(setUser).catch(() => router.replace("/login"));
  },[router]);

  useEffect(() => {
    if(!user) return;
    let active = true;
    setLoading(true); setError("");
    getSyllabusPyqCoverage(exam,cycle ? Number(cycle) : undefined,stage || undefined)
      .then(value => { if(active) setReport(value); })
      .catch(e => { if(active) setError(e instanceof Error ? e.message : "Could not load syllabus coverage"); })
      .finally(() => { if(active) setLoading(false); });
    return () => { active = false; };
  },[user,exam,cycle,stage]);

  async function backfillMappings() {
    setBackfillBusy(true); setError(""); setActionNotice("");
    try {
      const result = await reclassifyPendingPyqQuestions(exam,undefined,500);
      setActionNotice(`Refreshed ${result.processed} pending extracted questions: ${result.mapped} mapped and ${result.unmapped} still unclassified. ${result.notice}`);
      const next = await getSyllabusPyqCoverage(exam,cycle ? Number(cycle) : undefined,stage || undefined);
      setReport(next);
    } catch(e) { setError(e instanceof Error ? e.message : "Could not refresh pending PYQ mappings"); }
    finally { setBackfillBusy(false); }
  }

  if(!user) return <main className="auth-loading">Loading syllabus coverage…</main>;

  const summary = report?.summary;
  const stats = summary ? [
    ["Topic coverage",summary.topic_coverage_percent+"%"],
    ["Topics with PYQs",summary.nodes_with_pyq+" / "+summary.taxonomy_linked_nodes],
    ["Questions mapped",summary.questions_with_taxonomy_mapping+" / "+summary.questions],
    ["Documents missing keys",String(summary.documents_missing_answer_keys)],
  ] : [];

  return <AppShell userName={user.display_name} title="Syllabus & PYQ coverage">
    <div className="pc-page-heading">
      <div>
        <div className="pc-kicker">SYLLABUS AUDIT · PYQ CORPUS</div>
        <h1>Syllabus and PYQ coverage</h1>
        <p>See which taxonomy-linked syllabus topics have stored PYQs, where questions remain unmapped, and which paper documents still lack an answer-key record.</p>
      </div>
      <div style={{display:"flex",gap:8,flexWrap:"wrap"}}>
        <button className="pc-secondary" disabled={loading || backfillBusy} onClick={() => {
          setLoading(true); setError(""); setActionNotice("");
          getSyllabusPyqCoverage(exam,cycle ? Number(cycle) : undefined,stage || undefined)
            .then(setReport).catch(e => setError(e instanceof Error ? e.message : "Refresh failed"))
            .finally(() => setLoading(false));
        }}>Refresh coverage</button>
        <button className="pc-primary" disabled={loading || backfillBusy} onClick={backfillMappings}>
          {backfillBusy ? "Reclassifying…" : "Reclassify pending PYQs"}
        </button>
      </div>
    </div>

    <section className="pc-panel" style={{marginBottom:16}}>
      <div className="pc-grid" style={{gridTemplateColumns:"repeat(auto-fit,minmax(180px,1fr))"}}>
        <label className="pc-form">EXAMINATION
          <select value={exam} onChange={e=>setExam(e.target.value)}>
            {exams.map(([id,label])=><option key={id} value={id}>{label}</option>)}
          </select>
        </label>
        <label className="pc-form">PYQ CYCLE YEAR
          <select value={cycle} onChange={e=>setCycle(e.target.value)}>
            <option value="">All recorded years</option>
            {Array.from({length:12},(_,i)=>2026-i).map(year=><option key={year} value={year}>{year}</option>)}
          </select>
        </label>
        <label className="pc-form">STAGE
          <select value={stage} onChange={e=>setStage(e.target.value)}>
            <option value="">All stages</option>
            <option value="preliminary">Preliminary</option>
            <option value="mains">Mains</option>
            <option value="interview">Interview</option>
          </select>
        </label>
      </div>
    </section>

    {error && <div className="pc-alert">{error}</div>}
    {actionNotice && <div className="pc-alert" style={{marginTop:8}}>{actionNotice}</div>}
    {loading && <div className="pc-panel">Calculating topic and question coverage…</div>}
    {!loading && report && <>
      <section className="pc-grid" style={{gridTemplateColumns:"repeat(auto-fit,minmax(170px,1fr))",marginBottom:16}}>
        {stats.map(([label,value])=><div className="pc-panel" key={label}>
          <div className="pc-kicker">{label}</div>
          <div style={{fontSize:26,fontWeight:700,marginTop:8}}>{value}</div>
        </div>)}
      </section>
      <section className="pc-panel" style={{marginBottom:16}}>
        <div className="pc-section-head"><div><div className="pc-kicker">CORPUS STATUS</div><h2 className="pc-section-title">Recorded evidence</h2></div></div>
        <div className="pc-grid" style={{gridTemplateColumns:"repeat(auto-fit,minmax(160px,1fr))"}}>
          <div><b>{summary?.documents}</b><div className="pc-stat-note">paper documents</div></div>
          <div><b>{summary?.questions}</b><div className="pc-stat-note">question records</div></div>
          <div><b>{summary?.unmapped_questions}</b><div className="pc-stat-note">questions without a matching topic</div></div>
          <div><b>{summary?.nodes_without_taxonomy_link}</b><div className="pc-stat-note">syllabus nodes not yet taxonomy-linked</div></div>
          <div><b>{summary?.documents_with_answer_keys}</b><div className="pc-stat-note">documents with answer-key versions</div></div>
        </div>
      </section>
      <section className="pc-panel" style={{marginBottom:16}}>
        <div className="pc-section-head"><div><div className="pc-kicker">TOPIC-LEVEL AUDIT</div><h2 className="pc-section-title">PYQ coverage by syllabus topic</h2></div></div>
        {report.topics.length ? <div style={{overflowX:"auto"}}>
          <table style={{width:"100%",borderCollapse:"collapse",fontSize:13}}>
            <thead><tr>{["Stage","Paper","Syllabus topic","Mapped PYQs","Approved","Coverage","Source status"].map(x=><th key={x} style={{textAlign:"left",padding:"10px 8px",borderBottom:"1px solid var(--pc-border, #ddd)"}}>{x}</th>)}</tr></thead>
            <tbody>{report.topics.map(item=><tr key={item.node_id}>
              <td style={{padding:"10px 8px",borderBottom:"1px solid var(--pc-border, #ddd)"}}>{item.stage}</td>
              <td style={{padding:"10px 8px",borderBottom:"1px solid var(--pc-border, #ddd)"}}>{item.paper_code}</td>
              <td style={{padding:"10px 8px",borderBottom:"1px solid var(--pc-border, #ddd)"}}><b>{item.title}</b><div className="pc-stat-note">{item.taxonomy_topic_id}</div></td>
              <td style={{padding:"10px 8px",borderBottom:"1px solid var(--pc-border, #ddd)"}}>{item.mapped_questions}</td>
              <td style={{padding:"10px 8px",borderBottom:"1px solid var(--pc-border, #ddd)"}}>{item.approved_questions}</td>
              <td style={{padding:"10px 8px",borderBottom:"1px solid var(--pc-border, #ddd)"}}><span className={item.has_pyq?"pc-status-good":"pc-status-pending"}>{item.has_pyq?"Has recorded PYQs":"No mapped PYQ"}</span></td>
              <td style={{padding:"10px 8px",borderBottom:"1px solid var(--pc-border, #ddd)"}}>{item.verification_status}</td>
            </tr>)}</tbody>
          </table>
        </div> : <p className="pc-stat-note">No taxonomy-linked syllabus topics match these filters yet.</p>}
      </section>
      {!!report.nodes_without_taxonomy_link.length && <section className="pc-panel">
        <div className="pc-kicker">CATALOGUE GAPS</div>
        <h2 className="pc-section-title">Syllabus nodes awaiting taxonomy links</h2>
        <ul>{report.nodes_without_taxonomy_link.map(node=><li key={node.node_id}>{node.title} — {node.paper_code} ({node.stage})</li>)}</ul>
      </section>}
      <p className="pc-stat-note" style={{marginTop:12}}>{report.notice}</p>
    </>}
  </AppShell>;
}
