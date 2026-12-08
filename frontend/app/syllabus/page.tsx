"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import AppShell from "@/components/AppShell";
import { AlertTriangle, ArrowLeft, BookOpen, ExternalLink, FileCheck2, Filter, Info, Loader2, Save, ShieldCheck } from "lucide-react";
import { getCurrentUser, getOptionalSubjects, getPlannerOverview, getSyllabusCatalog, getSyllabusCoverage, getSyllabusContentCoverage, getSyllabusSourceUpdates, getSyllabusChangeProposals, getExamReferenceCatalog,
  ExamPaperCoverageReport, SyllabusCoverageResponse, SyllabusContentCoverageResponse, SyllabusSourceUpdate, SyllabusChangeProposal,
  OptionalSubjectResponse, SyllabusNode, User, saveOptionalSubjects } from "@/lib/api";

const exams = [
  { id: "upsc_cse", label: "UPSC CSE" },
  { id: "upsc_ifos", label: "UPSC IFoS" },
  { id: "uppsc_pcs", label: "UPPSC PCS" },
  { id: "uppsc_acf_rfo", label: "UPPSC ACF/RFO" },
];

export default function SyllabusPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [examId, setExamId] = useState("upsc_cse");
  const [stage, setStage] = useState("all");
  const [items, setItems] = useState<SyllabusNode[]>([]);
  const [paperCoverage, setPaperCoverage] = useState<ExamPaperCoverageReport["paper_coverage"]>([]);
  const [syllabusCoverage, setSyllabusCoverage] = useState<SyllabusCoverageResponse | null>(null);
  const [contentCoverage, setContentCoverage] = useState<SyllabusContentCoverageResponse | null>(null);
  const [sourceUpdates, setSourceUpdates] = useState<SyllabusSourceUpdate[]>([]);
  const [changeProposals, setChangeProposals] = useState<SyllabusChangeProposal[]>([]);
  const [coverageNotice, setCoverageNotice] = useState("");
  const [notice, setNotice] = useState("");
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [optional, setOptional] = useState<OptionalSubjectResponse | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [isTarget, setIsTarget] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    getCurrentUser().then(setUser).catch(() => router.replace("/login"));
  }, [router]);

  const load = useCallback(async () => {
    setCatalogLoading(true); setError(""); setSuccess("");
    try {
      const [catalog, overview, references, coverage, evidenceCoverage, updateEvents, proposals] = await Promise.all([
        getSyllabusCatalog({ exam_id: examId, stage: stage === "all" ? undefined : stage }),
        getPlannerOverview(),
        getExamReferenceCatalog(),
        getSyllabusCoverage(2028),
        getSyllabusContentCoverage(2028, examId, 2000),
        getSyllabusSourceUpdates(100),
        getSyllabusChangeProposals(100),
      ]);
      setItems(catalog.items);
      setNotice(catalog.notice);
      setPaperCoverage(references.paper_coverage || []);
      setSyllabusCoverage(coverage);
      setContentCoverage(evidenceCoverage);
      setSourceUpdates(updateEvents.items || []);
      setChangeProposals(proposals.items || []);
      setCoverageNotice(references.notice || "");
      const target = overview.exam_targets.some(t => t.exam_id === examId);
      setIsTarget(target);
      if ((examId === "upsc_ifos" || examId === "uppsc_acf_rfo") && target) {
        const choices = await getOptionalSubjects(examId);
        setOptional(choices);
        setSelected(choices.selected);
      } else {
        setOptional(null); setSelected([]);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load syllabus catalogue");
    } finally { setCatalogLoading(false); }
  }, [examId, stage]);

  useEffect(() => { if (user) load(); }, [user, load]);

  const grouped = useMemo(() => {
    const groups = new Map<string, SyllabusNode[]>();
    for (const item of items) {
      const key = item.stage.toUpperCase();
      groups.set(key, [...(groups.get(key) ?? []), item]);
    }
    return Array.from(groups.entries());
  }, [items]);

  const requiredCount = optional?.required_count ?? (examId === "upsc_cse" ? 1 : 2);

  function toggleSubject(code: string) {
    setSelected(prev => prev.includes(code) ? prev.filter(x => x !== code) : prev.length < requiredCount ? [...prev, code] : prev);
  }

  async function saveSubjects() {
    setSaving(true); setError(""); setSuccess("");
    try {
      await saveOptionalSubjects(examId, selected);
      await load();
      setSuccess("Your optional subject choices have been saved to your private profile.");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not save optional subjects"); }
    finally { setSaving(false); }
  }

  if (!user) return <main className="planner-loading"><Loader2 className="spin" size={22}/> Loading syllabus…</main>;

  return <AppShell userName={user.display_name} title="Syllabus library"><main className="syllabus-shell">
    <header className="syllabus-header">
      <Link href="/planner" className="daily-back"><ArrowLeft size={16}/> Exam planner</Link>
      <b>PrepCompass <span>SYLLABUS INTELLIGENCE</span></b>
    </header>
    <section className="syllabus-content">
      <div className="syllabus-intro">
        <div><div className="planner-kicker"><BookOpen size={13}/> SOURCE-LINKED EXAM OUTLINES</div>
          <h1>Know exactly <em>what to prepare.</em></h1>
          <p>Explore stage-wise paper outlines, official source documents and examination-specific optional subjects.</p></div>
        <Link href="/planner/daily">Daily study plan →</Link>
      </div>

      <div className="syllabus-filters">
        <label>EXAMINATION<select value={examId} onChange={e=>setExamId(e.target.value)}>{exams.map(e=><option key={e.id} value={e.id}>{e.label}</option>)}</select></label>
        <label>EXAM STAGE<select value={stage} onChange={e=>setStage(e.target.value)}><option value="all">All stages</option><option value="preliminary">Preliminary</option><option value="mains">Mains</option><option value="interview">Interview</option></select></label>
      </div>

      <div className="syllabus-alert"><AlertTriangle size={18}/><div><b>Historical source baseline — not yet a complete 2028 syllabus</b><p>{notice}</p></div></div>
      {syllabusCoverage && (() => {
        const coverage = syllabusCoverage.exams[examId];
        if (!coverage) return null;
        return <section className="pc-panel" style={{ margin: "16px 0" }}>
          <div className="pc-settings-heading"><span className="pc-action-icon"><ShieldCheck size={18}/></span><div>
            <h2>2028 syllabus source coverage</h2>
            <p>Cycle-aware inventory for {coverage.exam_name}; counts describe registered outline records, not syllabus completion.</p>
          </div></div>
          <div className="pc-grid" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(125px,1fr))", marginBottom: 12 }}>
            <div className="pc-stat-card"><span>Source cycles</span><strong>{coverage.source_count}</strong></div>
            <div className="pc-stat-card"><span>Represented papers</span><strong>{coverage.paper_count}</strong></div>
            <div className="pc-stat-card"><span>Outline nodes</span><strong>{coverage.node_count}</strong></div>
            <div className="pc-stat-card"><span>Topic nodes</span><strong>{coverage.topic_node_count}</strong></div>
            <div className="pc-stat-card"><span>Granular subtopics</span><strong>{coverage.subtopic_node_count}</strong></div>
            <div className="pc-stat-card"><span>Taxonomy linked</span><strong>{coverage.taxonomy_linked_node_count}</strong></div>
          </div>
          <div className="pc-stat-note" style={{ marginBottom: 10 }}>
            2028 source status: <b>{coverage.target_cycle_status.replaceAll("_"," ")}</b> · Catalogue status: {coverage.catalogue_status.replaceAll("_"," ")}
          </div>
          {coverage.cycles.map(cycle => <article key={cycle.source_id} style={{ borderTop: "1px solid var(--pc-line)", padding: "10px 0" }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
              <b>{cycle.cycle_year} · {cycle.source_title}</b><span className="pc-status-pill">{cycle.verification_status.replaceAll("_"," ")}</span>
            </div>
            <p className="pc-stat-note">{cycle.paper_count} papers · {cycle.node_count} nodes · {cycle.topic_node_count} topic nodes · {cycle.subtopic_node_count} subtopics · {cycle.taxonomy_linked_node_count} taxonomy-linked · {cycle.optional_node_count} optional nodes</p>
            <p className="pc-stat-note">{cycle.notes}</p>
            <a className="pc-inline-link" href={cycle.document_url} target="_blank" rel="noreferrer">Open source document <ExternalLink size={13}/></a>
          </article>)}
          <details style={{ marginTop: 8 }}>
            <summary style={{ cursor: "pointer" }}>View represented papers and audit limitations</summary>
            <div style={{ paddingTop: 8 }}>
              {coverage.papers.map((paper, index) => <p key={paper.source_id + paper.stage + paper.paper_code + index} className="pc-stat-note">{paper.cycle_year} · {paper.stage} · {paper.paper_code}: {paper.node_count} entries ({paper.topic_node_count} topic nodes, {paper.subtopic_node_count} subtopics)</p>)}
              {coverage.limitations.map((item, index) => <p key={index} className="pc-stat-note">• {item}</p>)}
            </div>
          </details>
          <p className="pc-stat-note" style={{ marginTop: 10 }}>{syllabusCoverage.notice}</p>
        </section>;
      })()}
      {contentCoverage && (() => {
        const summary = contentCoverage.exam_summaries[examId];
        if (!summary) return null;
        const topGaps = contentCoverage.items.filter(item => item.coverage_status !== "learning_material_available").slice(0, 12);
        const statusLabel = (value: string) => value.replaceAll("_", " ");
        return <section className="pc-panel" style={{ margin: "16px 0" }}>
          <div className="pc-settings-heading"><span className="pc-action-icon"><ShieldCheck size={18}/></span><div>
            <h2>Evidence-backed syllabus coverage</h2>
            <p>Coverage is counted from acquired, rights-eligible and indexed material—not from source links alone.</p>
          </div></div>
          <div className="pc-grid" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(125px,1fr))", marginBottom: 12 }}>
            <div className="pc-stat-card"><span>Learning units</span><strong>{summary.learning_units}</strong></div>
            <div className="pc-stat-card"><span>Taxonomy mapped</span><strong>{summary.taxonomy_mapped_units}</strong></div>
            <div className="pc-stat-card"><span>Sources mapped</span><strong>{summary.units_with_source_mappings}</strong></div>
            <div className="pc-stat-card"><span>Extracted documents</span><strong>{summary.units_with_extracted_documents}</strong></div>
            <div className="pc-stat-card"><span>Indexed evidence</span><strong>{summary.units_with_indexed_evidence}</strong></div>
            <div className="pc-stat-card"><span>Generated notes</span><strong>{summary.units_with_generated_material}</strong></div>
            <div className="pc-stat-card"><span>Mapped PYQs</span><strong>{summary.units_with_mapped_pyqs}</strong></div>
            <div className="pc-stat-card"><span>Classification queue</span><strong>{contentCoverage.classification_queue.unmapped_or_low_confidence_source_documents}</strong></div>
          </div>
          <p className="pc-stat-note">Coverage inventory: {summary.syllabus_nodes} syllabus nodes · {contentCoverage.cross_exam_crosswalk_count} cross-exam crosswalks. A historical cycle is not automatically treated as valid for 2028.</p>
          <details open>
            <summary style={{ cursor: "pointer", fontWeight: 700 }}>Highest-priority content gaps ({topGaps.length} shown)</summary>
            <div style={{ overflowX: "auto", marginTop: 10 }}>
              <table className="pc-table"><thead><tr><th>Topic / paper</th><th>Gap status</th><th>Priority</th><th>Sources</th><th>Evidence</th></tr></thead>
                <tbody>{topGaps.map(item=><tr key={item.node_id}>
                  <td><b>{item.title}</b><div className="pc-stat-note">{item.stage} · {item.paper_code}</div></td>
                  <td>{statusLabel(item.coverage_status)}</td><td>{item.acquisition_priority}</td>
                  <td>{item.mapped_source_count} mapped · {item.discovered_source_documents} discovered</td>
                  <td>{item.indexed_evidence_chunks} indexed · {item.generated_learning_material ? "notes available" : "no generated notes"}</td>
                </tr>)}</tbody>
              </table>
            </div>
          </details>
          <p className="pc-stat-note" style={{ marginTop: 10 }}>{contentCoverage.notice}</p>
        </section>;
      })()}
      <section className="pc-panel" style={{ margin: "16px 0" }}>
        <div className="pc-settings-heading"><span className="pc-action-icon"><FileCheck2 size={18}/></span><div>
          <h2>Official syllabus source monitoring</h2>
          <p>Automated HTTP metadata checks; a detected change is flagged, not silently applied.</p>
        </div></div>
        {sourceUpdates.length === 0 ? <p className="pc-stat-note">No official syllabus source checks have been recorded yet. The background worker populates this audit automatically.</p> :
          <div style={{ overflowX: "auto" }}><table className="pc-table"><thead><tr><th>Official source</th><th>Check</th><th>HTTP</th><th>Revision signal</th><th>Checked</th></tr></thead>
            <tbody>{sourceUpdates.filter(item=>item.exam_id===examId).slice(0,10).map(item=><tr key={item.id}>
              <td><b>{item.source_title}</b><div className="pc-stat-note">{item.cycle_year} · {item.verification_status.replaceAll("_"," ")}</div></td>
              <td>{item.check_status.replaceAll("_"," ")}</td><td>{item.http_status ?? "—"}</td>
              <td>{item.change_detected ? "Change detected — review required" : item.current_fingerprint ? "No change detected" : "No metadata available"}</td>
              <td>{new Date(item.checked_at).toLocaleString()}</td>
            </tr>)}</tbody>
          </table></div>}
        <details style={{ marginTop: 14 }}>
          <summary style={{ cursor: "pointer", fontWeight: 700 }}>Content-change proposals ({changeProposals.filter(item=>item.exam_id===examId).length})</summary>
          <p className="pc-stat-note">Proposals are generated only from versioned, rights-cleared official PDF text. AI suggestions are not applied to the syllabus automatically.</p>
          {changeProposals.filter(item=>item.exam_id===examId).slice(0,8).map(item=><div key={item.id} className="pc-list-row" style={{ padding: "10px 0" }}>
            <div><b>{item.source_title}</b><div className="pc-stat-note">{item.summary || "Official source text changed; analysis pending."}</div>
              {(item.proposal?.changes || []).slice(0,5).map((change,index)=><div key={index} className="pc-stat-note">{change.change_type}: {change.official_heading} · {change.matched_node_ids.length} mapped syllabus nodes</div>)}
            </div><span className="pc-status-pill">{item.status.replaceAll("_"," ")} · {Math.round(item.confidence*100)}%</span>
          </div>)}
        </details>
      </section>
      {(() => {
        const coverage = paperCoverage.find(item => item.exam_id === examId);
        if (!coverage) return null;
        return <section className="pc-panel" style={{ margin: "16px 0" }}>
          <div className="pc-settings-heading"><span className="pc-action-icon"><FileCheck2 size={18}/></span><div>
            <h2>Previous-paper and answer-key coverage</h2>
            <p>Local repository coverage for {coverage.start_year}–{coverage.end_year}; unregistered means not yet catalogued here, not unavailable from the commission.</p>
          </div></div>
          <div className="pc-grid" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(125px,1fr))", marginBottom: 12 }}>
            <div className="pc-stat-card"><span>Registered papers</span><strong>{coverage.registered_papers}</strong></div>
            <div className="pc-stat-card"><span>Verified papers</span><strong>{coverage.verified_papers}</strong></div>
            <div className="pc-stat-card"><span>Answer keys</span><strong>{coverage.answer_keys_available}</strong></div>
            <div className="pc-stat-card"><span>Unregistered cycles</span><strong>{coverage.not_registered_cycles}</strong></div>
          </div>
          <div style={{ display: "grid", gap: 8 }}>
            {coverage.cycles.map(cycle => <article key={cycle.cycle_year} style={{ borderTop: "1px solid var(--pc-line)", padding: "10px 0" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
                <b>{cycle.cycle_year} cycle</b><span className="pc-status-pill">{cycle.status.replaceAll("_"," ")}</span>
              </div>
              <p className="pc-stat-note">{cycle.registered_papers} registered · {cycle.verified_papers} verified · {cycle.answer_keys_available} answer keys</p>
              {cycle.papers.map(paper => <p key={paper.stage + paper.paper_code} className="pc-stat-note">{paper.stage} · {paper.paper_code} — {paper.verification_status.replaceAll("_"," ")} · {paper.answer_key_available ? "Answer key linked" : "No answer key linked"}</p>)}
            </article>)}
          </div>
          <p className="pc-stat-note" style={{ marginTop: 10 }}>{coverageNotice}</p>
          {coverage.cycle_expectation === "event_driven" && <p className="pc-stat-note">This recruitment is tracked by known recruitment cycles; annual cycles are not assumed.</p>}
        </section>;
      })()}
      {error && <div className="planner-error" role="alert">{error}</div>}
      {success && <div className="daily-plan-notice">{success}</div>}

      {(examId === "upsc_cse" || examId === "upsc_ifos" || examId === "uppsc_acf_rfo") && <section className="optional-panel">
        <div className="optional-heading"><div><div className="planner-kicker"><ShieldCheck size={13}/> CANDIDATE PROFILE</div><h2>{requiredCount === 1 ? "Choose your optional subject" : "Choose your two optional subjects"}</h2><p>Selections are private to your account and checked against the source-cycle combination restrictions.</p></div><span>{selected.length}/{requiredCount} selected</span></div>
        {!isTarget ? <p className="optional-hint">Add this examination to your <Link href="/planner">exam planner</Link> before selecting optionals.</p> : optional && <>
          <div className="optional-grid">{optional.options.map(option=><button type="button" key={option.subject_code} onClick={()=>toggleSubject(option.subject_code)} className={selected.includes(option.subject_code)?"optional-choice active":"optional-choice"}><span>{selected.includes(option.subject_code)?"✓":""}</span>{option.subject_name}</button>)}</div>
          <div className="optional-foot"><small>{requiredCount === 1 ? "One subject is required." : "Two subjects are required."} Prohibited combinations are rejected by the server.</small><button className="planner-primary" disabled={saving||selected.length!==requiredCount} onClick={saveSubjects}>{saving?<Loader2 className="spin" size={15}/>:<Save size={15}/>} Save optional subjects</button></div>
          {optional.prohibited_combinations.length>0 && <details className="optional-rules"><summary>View prohibited combinations</summary><ul>{optional.prohibited_combinations.map((rule,i)=><li key={i}>{rule.subject_a.replaceAll("_"," ")} + {rule.subject_b.replaceAll("_"," ")} — {rule.reason}</li>)}</ul></details>}
        </>}
      </section>}

      {catalogLoading ? <div className="planner-loading"><Loader2 className="spin" size={22}/> Loading source-linked syllabus…</div> :
        grouped.length===0 ? <div className="syllabus-empty">No syllabus entries found for this filter.</div> :
        grouped.map(([name, nodes])=><section className="syllabus-stage" key={name}>
          <div className="syllabus-stage-title"><span>{name}</span><small>{nodes.length} catalogue entries</small></div>
          <div className="syllabus-node-list">{nodes.map(node=><article className={`syllabus-node ${node.node_type === "subtopic" ? "syllabus-subtopic" : ""}`} key={node.node_id}>
            <div className="syllabus-node-icon">{node.node_type==="paper"?<FileCheck2 size={17}/>:<BookOpen size={17}/>}</div>
            <div className="syllabus-node-body"><div className="syllabus-node-meta">{node.paper_code} · {node.node_type.toUpperCase()} · SOURCE CYCLE {node.cycle_year}</div><h3>{node.title}</h3><p>{node.description}</p><small>{node.source_locator}</small>{node.taxonomy_topic_id && <small className="syllabus-taxonomy-id">Taxonomy ID: {node.taxonomy_topic_id}</small>}
              {node.resources?.length > 0 && <div className="syllabus-resource-links">
                <b>Recommended source links</b>
                {node.resources.map(resource => <div key={resource.source_id + resource.topic_id} className="syllabus-resource-link">
                  <a href={resource.canonical_url} target="_blank" rel="noreferrer">{resource.title} <ExternalLink size={12}/></a>
                  <span>{resource.relevance} relevance · {resource.authority_level}</span>
                  <small>{resource.rationale}</small>
                </div>)}
              </div>}
            </div>
            <a href={node.document_url} target="_blank" rel="noreferrer" aria-label="Open source document"><ExternalLink size={16}/></a>
          </article>)}</div>
          {nodes[0] && <div className="syllabus-source-line"><Info size={14}/><span>{nodes[0].source_title} · {nodes[0].verification_status.replaceAll("_"," ")}</span><a href={nodes[0].landing_url} target="_blank" rel="noreferrer">Publisher portal</a></div>}
        </section>)
      }
    </section>
  </main></AppShell>;
}
