"use client";
import {useEffect,useState} from "react";
import {useRouter} from "next/navigation";
import {Check,ExternalLink,Newspaper,RefreshCw,ShieldCheck,X,Bookmark,BookOpen,FileText,Sparkles} from "lucide-react";
import AppShell from "@/components/AppShell";
import {getCurrentUser,getCurrentAffairsSources,getCurrentAffairsItems,discoverCurrentAffairsSource,reviewCurrentAffairsItem,
 generateCurrentAffairsEdition,getCurrentAffairsEditions,getCurrentAffairsJobs,
 updateCurrentAffairsState,getCurrentAffairsEdition,getCurrentAffairsRevision,getCurrentAffairsArchiveCoverage,getCurrentAffairsRelevanceStatus,type CurrentAffairsSource,type CurrentAffairsItem,type CurrentAffairsEdition,type CurrentAffairsRelevanceStatus,type User} from "@/lib/api";

const EXAMS=[["upsc_cse","UPSC CSE"],["upsc_ifos","UPSC IFoS"],["uppsc_pcs","UPPCS PCS"],["uppsc_acf_rfo","UPPSC ACF/RFO"]];
function localDateString(value=new Date()){const y=value.getFullYear(),m=String(value.getMonth()+1).padStart(2,"0"),d=String(value.getDate()).padStart(2,"0");return [y,m,d].join("-")}
export default function CurrentAffairsPage(){
 const router=useRouter();
 const today=localDateString();
 const [user,setUser]=useState<User|null>(null),[sources,setSources]=useState<CurrentAffairsSource[]>([]);
 const [filterStart,setFilterStart]=useState(""),[filterEnd,setFilterEnd]=useState(""),[filterExam,setFilterExam]=useState("");
 const [pending,setPending]=useState<CurrentAffairsItem[]>([]),[approved,setApproved]=useState<CurrentAffairsItem[]>([]);
 const [editions,setEditions]=useState<CurrentAffairsEdition[]>([]),[jobs,setJobs]=useState<any[]>([]),[revision,setRevision]=useState<any[]>([]),[archiveCoverage,setArchiveCoverage]=useState<any[]>([]);
 const [relevanceStatus,setRelevanceStatus]=useState<CurrentAffairsRelevanceStatus|null>(null);
 const [busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
 const [exam,setExam]=useState("upsc_cse"),[kind,setKind]=useState("daily"),[start,setStart]=useState(today),[end,setEnd]=useState(today);
 const [activeEdition,setActiveEdition]=useState<CurrentAffairsEdition|null>(null);
 async function refresh(filters:{start_date?:string;end_date?:string;exam_id?:string}={start_date:filterStart,end_date:filterEnd,exam_id:filterExam}){
  const [s,p,a,e,j,v,c,r]=await Promise.all([getCurrentAffairsSources(),getCurrentAffairsItems("pending_review",300,filters),getCurrentAffairsItems("approved",500,filters),getCurrentAffairsEditions(),getCurrentAffairsJobs(),getCurrentAffairsRevision(),getCurrentAffairsArchiveCoverage(),getCurrentAffairsRelevanceStatus()]);
  setSources(s.items);setPending(p.items);setApproved(a.items);setEditions(e.items);setJobs(j.items);setRevision(v.items);setArchiveCoverage(c.sources||[]);setRelevanceStatus(r);
 }
 useEffect(()=>{getCurrentUser().then(async u=>{setUser(u);try{await refresh()}catch(e){setError(e instanceof Error?e.message:"Unable to load current affairs.")}}).catch(()=>router.replace("/login"))},[router]);
 async function act(fn:()=>Promise<any>,message?:string){setBusy(true);setError("");setNotice("");try{const result=await fn();await refresh();if(message)setNotice(message);return result}catch(e){setError(e instanceof Error?e.message:"Operation failed.");return null}finally{setBusy(false)}}
 async function generate(){
  const result=await act(()=>generateCurrentAffairsEdition({edition_type:kind,exam_id:exam,period_start:start,period_end:end}),"Cited edition generated and saved.");
  if(result)setActiveEdition(result);
 }
 async function openEdition(id:number){const r=await act(()=>getCurrentAffairsEdition(id));if(r)setActiveEdition(r)}
 if(!user)return <main className="auth-loading">Loading current affairs…</main>;
 return <AppShell userName={user.display_name} title="Current affairs">
  <div className="pc-page-heading"><div><div className="pc-kicker">STAGE 4 · CURRENT AFFAIRS INTELLIGENCE</div><h1>Current affairs</h1><p>One verified source record, automatically linked to relevant exams with a different syllabus lens, explanation and practice focus for each.</p></div></div>
  <div className="pc-grid" style={{gridTemplateColumns:"repeat(auto-fit,minmax(180px,1fr))",marginBottom:16}}>
   <div className="pc-stat-card"><span>Pending review</span><strong>{pending.length}</strong><small>Candidate items awaiting verification</small></div>
   <div className="pc-stat-card"><span>Approved records</span><strong>{approved.length}</strong><small>Eligible for mapping and briefs</small></div>
   <div className="pc-stat-card"><span>Saved editions</span><strong>{editions.length}</strong><small>Daily, weekly and monthly</small></div>
   <div className="pc-stat-card"><span>Source feeds</span><strong>{sources.filter(s=>s.enabled&&s.has_feed).length}</strong><small>Configured for automated polling</small></div>
  </div>
  <section className="pc-panel" style={{marginBottom:16}}>
   <div className="pc-settings-heading"><span className="pc-action-icon"><BookOpen size={19}/></span><div><h2>Syllabus + PYQ relevance engine</h2><p>{relevanceStatus?.method||"Loading classifier coverage…"}</p></div></div>
   <div className="pc-grid" style={{gridTemplateColumns:"repeat(auto-fit,minmax(170px,1fr))",marginTop:12}}>
    {EXAMS.map(([id,label])=>{const coverage=relevanceStatus?.exams[id];return <div key={id} className="pc-stat-card"><span>{label}</span><strong>{coverage?.approved_topic_tagged_pyq_question_count??"—"}</strong><small>Topic-tagged approved PYQs · {coverage?.approved_pyq_question_count??0} approved total · {coverage?.registered_pyq_paper_count??0} registered papers</small></div>})}
   </div>
   <p className="pc-stat-note" style={{marginTop:10}}>Only approved and topic-tagged PYQs contribute learning evidence. Historical frequency is descriptive, not a forecast. Unreviewed questions and unverified syllabus cycles are excluded from the evidence score.</p>
  </section>
  <section className="pc-panel" style={{marginBottom:16}}>
   <div className="pc-kicker">EXAM-SPECIFIC CURRENT AFFAIRS</div>
   <p className="pc-stat-note">A single verified story can appear in multiple exam sections. Each section receives its own syllabus topics, relevance notes and generated practice material.</p>
   <div style={{display:"flex",gap:8,flexWrap:"wrap",marginTop:10}}>
    <button className={!filterExam?"pc-primary":"pc-secondary"} onClick={()=>{setFilterExam("");refresh({start_date:filterStart,end_date:filterEnd,exam_id:""}).catch(e=>setError(e instanceof Error?e.message:"Unable to load all exams."))}}>All exams</button>
    {EXAMS.map(([id,label])=><button key={id} className={filterExam===id?"pc-primary":"pc-secondary"} onClick={()=>{setFilterExam(id);setExam(id);refresh({start_date:filterStart,end_date:filterEnd,exam_id:id}).catch(e=>setError(e instanceof Error?e.message:"Unable to load exam section."))}}>{label}</button>)}
   </div>
  </section>
  <section className="pc-panel" style={{marginBottom:16}}>
   <div className="pc-settings-heading"><span className="pc-action-icon"><Sparkles size={19}/></span><div><h2>Generate a cited exam-specific edition</h2><p>Uses only approved items mapped to the selected exam and date window. Requires a configured free/local AI provider.</p></div></div>
   <div className="pc-grid" style={{gridTemplateColumns:"repeat(auto-fit,minmax(145px,1fr))",alignItems:"end"}}>
    <label className="pc-field-label">Edition type<select className="pc-input" value={kind} onChange={e=>{const v=e.target.value;setKind(v);if(v==="daily"){setStart(today);setEnd(today)}else if(v==="weekly"){const from=new Date();from.setDate(from.getDate()-6);setStart(localDateString(from));setEnd(today)}else{const now=new Date();setStart(localDateString(new Date(now.getFullYear(),now.getMonth(),1)));setEnd(today)}}}><option value="daily">Daily brief</option><option value="weekly">Weekly magazine</option><option value="monthly">Monthly magazine</option></select></label>
    <label className="pc-field-label">Exam<select className="pc-input" value={exam} onChange={e=>setExam(e.target.value)}>{EXAMS.map(x=><option key={x[0]} value={x[0]}>{x[1]}</option>)}</select></label>
    <label className="pc-field-label">From<input className="pc-input" type="date" value={start} onChange={e=>setStart(e.target.value)}/></label>
    <label className="pc-field-label">To<input className="pc-input" type="date" value={end} onChange={e=>setEnd(e.target.value)}/></label>
    <button className="pc-primary" disabled={busy} onClick={generate}>{busy?<RefreshCw className="pc-spin" size={14}/>:<FileText size={14}/>} Generate edition</button>
   </div>
   <p className="pc-stat-note">Daily, weekly and monthly editions are tailored to the selected exam and use only approved stories mapped to that exam. You can set a custom range; the server validates the dates and evidence.</p>
  </section>
  {activeEdition&&<section className="pc-panel" style={{marginBottom:16}}>
   <div style={{display:"flex",justifyContent:"space-between",gap:12,alignItems:"center"}}><div><div className="pc-kicker">SAVED · VERSION {activeEdition.version}</div><h2>{activeEdition.title}</h2><p className="pc-stat-note">{activeEdition.edition_type} · {activeEdition.exam_id} · {activeEdition.period_start} to {activeEdition.period_end} · {activeEdition.source_count} cited sources</p></div><button className="pc-secondary" onClick={()=>setActiveEdition(null)}>Close</button></div>
   <p style={{lineHeight:1.7}}>{activeEdition.content?.executive_summary||activeEdition.content?.summary}</p>
   {(activeEdition.content?.stories||[]).map((story:any,i:number)=><article key={i} style={{borderTop:"1px solid var(--pc-line)",padding:"14px 0"}}><h3>{story.headline}</h3><p>{story.why_it_matters}</p><p className="pc-stat-note">Exam relevance: {story.exam_relevance}</p><p className="pc-stat-note">Topic IDs: {(story.topic_ids||[]).join(", ")}</p><p className="pc-stat-note">Source record IDs: {(story.source_item_ids||[]).join(", ")}</p></article>)}
   {(activeEdition.content?.practice_questions||[]).length>0&&<div style={{marginTop:16}}><h3>Current-affairs practice questions</h3>{activeEdition.content.practice_questions.map((q:any,i:number)=><article key={i} style={{borderTop:"1px solid var(--pc-line)",padding:"12px 0"}}><b>Q{i+1}. {q.question}</b><ol type="A">{(q.options||[]).map((o:string,j:number)=><li key={j} style={{fontWeight:j===q.correct_option?750:400}}>{o}{j===q.correct_option?" ✓":""}</li>)}</ol><p className="pc-stat-note">Explanation: {q.explanation}</p><p className="pc-stat-note">Source IDs: {(q.source_item_ids||[]).join(", ")}</p></article>)}</div>}
   {(activeEdition.content?.sources||[]).length>0&&<div style={{marginTop:16}}><h3>Verified source links</h3>{activeEdition.content.sources.map((s:any)=><p key={s.item_id} className="pc-stat-note"><a className="pc-inline-link" href={s.url} target="_blank" rel="noreferrer">{s.publisher}: {s.title} <ExternalLink size={13}/></a></p>)}</div>}
   {["prelims_takeaways","mains_dimensions","revision_prompts"].map(k=><div key={k} style={{marginTop:12}}><h3>{k.replaceAll("_"," ")}</h3><ul>{(activeEdition.content?.[k]||[]).map((v:any,i:number)=><li key={i}>{typeof v==="string"?v:JSON.stringify(v)}</li>)}</ul></div>)}
  </section>}
  <div className="pc-grid" style={{gridTemplateColumns:"minmax(0,1.1fr) minmax(280px,.9fr)",alignItems:"start"}}>
   <section className="pc-panel">
    <div className="pc-settings-heading"><span className="pc-action-icon"><Newspaper size={19}/></span><div><h2>Source registry and feed health</h2><p>Enabled feeds are polled every six hours by the local worker. Items remain pending until reviewed.</p></div></div>
    {sources.map(s=><article key={s.id} style={{borderBottom:"1px solid var(--pc-line)",padding:"10px 0"}}><div style={{display:"flex",justifyContent:"space-between",gap:8}}><b>{s.name}</b><span className="pc-status-pill">{s.enabled&&s.has_feed?"Feed enabled":s.has_archive?"Archive available":"Reference only"}</span></div><p className="pc-stat-note">{s.publisher} · {s.trust_tier.replaceAll("_"," ")}</p><div style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}><a className="pc-inline-link" href={s.base_url} target="_blank" rel="noreferrer">Publisher site <ExternalLink size={13}/></a>{s.archive_url&&<a className="pc-inline-link" href={s.archive_url} target="_blank" rel="noreferrer">Historical archive <ExternalLink size={13}/></a>}{s.enabled&&s.has_feed&&<button className="pc-secondary" disabled={busy} onClick={()=>act(()=>discoverCurrentAffairsSource(s.id),"Feed discovery completed.")}><RefreshCw size={13}/> Discover now</button>}</div>{s.last_error&&<p className="pc-stat-note">{s.last_error}</p>}</article>)}
   </section>
   <section className="pc-panel">
    <div className="pc-settings-heading"><span className="pc-action-icon"><ShieldCheck size={19}/></span><div><h2>Editorial review queue</h2><p>{pending.length} items await verification against their publisher source.</p></div></div>
    {pending.length===0?<p className="pc-stat-note">No pending records. New items appear after feed polling.</p>:pending.map(item=><article key={item.id} style={{borderBottom:"1px solid var(--pc-line)",padding:"12px 0"}}><b>{item.title}</b><p className="pc-stat-note">{item.source_name} · {item.published_at||"Date unavailable"}</p><p>{item.summary}</p><p className="pc-stat-note">Automatically suggested for: {(item.exam_ids||[]).map(id=>EXAMS.find(x=>x[0]===id)?.[1]||id).join(" · ")||"No confident exam match yet"}</p><a className="pc-inline-link" href={item.canonical_url} target="_blank" rel="noreferrer">Verify at publisher <ExternalLink size={13}/></a><div style={{display:"flex",gap:8,marginTop:10}}><button className="pc-primary" disabled={busy} onClick={()=>act(()=>reviewCurrentAffairsItem(item.id,"approved"),"Item approved.")}><Check size={13}/> Approve</button><button className="pc-secondary" disabled={busy} onClick={()=>act(()=>reviewCurrentAffairsItem(item.id,"rejected"))}><X size={13}/> Reject</button></div></article>)}
   </section>
  </div>
  <section className="pc-panel" style={{marginTop:16}}>
   <div className="pc-settings-heading"><span className="pc-action-icon"><BookOpen size={19}/></span><div><h2>Approved current affairs</h2><p>Filter the source archive by publication date and target examination.</p></div></div>
   <div className="pc-filter-row">
    <label className="pc-field-label">Published from<input className="pc-input" type="date" value={filterStart} onChange={e=>setFilterStart(e.target.value)}/></label>
    <label className="pc-field-label">Published to<input className="pc-input" type="date" value={filterEnd} onChange={e=>setFilterEnd(e.target.value)}/></label>
    <label className="pc-field-label">Exam<select className="pc-input" value={filterExam} onChange={e=>setFilterExam(e.target.value)}><option value="">All exams</option>{EXAMS.map(x=><option key={x[0]} value={x[0]}>{x[1]}</option>)}</select></label>
    <div className="pc-filter-actions"><button className="pc-primary" disabled={busy} onClick={()=>{setError("");refresh().catch(e=>setError(e instanceof Error?e.message:"Unable to apply filters."))}}>Apply filters</button><button className="pc-secondary" disabled={busy} onClick={()=>{setFilterStart("");setFilterEnd("");setFilterExam("");refresh({}).catch(e=>setError(e instanceof Error?e.message:"Unable to clear filters."))}}>Clear</button></div>
   </div>
   <div className="pc-review-source"><span>{approved.length} matching approved records</span><span>Records remain linked to their original publisher</span></div>
   {approved.length===0?<p className="pc-stat-note">Approved source records for the selected exam and date range will appear here. A story is shown only when automatic classification finds a relevant syllabus connection.</p>:approved.map(item=><article key={item.id} style={{borderBottom:"1px solid var(--pc-line)",padding:"12px 0"}}><b>{item.title}</b><p className="pc-stat-note">{item.source_name} · {item.mapping_status||"automatically mapped"} · {(item.topic_ids||[]).join(", ")}</p><p>{item.summary}</p>{item.exam_relevance&&<div style={{margin:"8px 0",padding:12,borderRadius:10,background:"var(--pc-surface-soft,var(--pc-panel))"}}><b>{filterExam?EXAMS.find(x=>x[0]===filterExam)?.[1]||filterExam:"Exam relevance"}</b><p style={{margin:"5px 0 0"}}>{item.exam_relevance}</p><p className="pc-stat-note" style={{margin:"8px 0 0"}}>Relevance score: {Math.round((item.relevance_score||0)*100)}% · {item.pyq_support_count||0} approved PYQ tag occurrences · {item.classifier_version||"legacy mapping"}</p>{(item.stage_relevance||[]).length>0&&<p className="pc-stat-note" style={{margin:"4px 0 0"}}>Syllabus stage/papers: {(item.stage_relevance||[]).map(x=>x.join(" · ")).join(" / ")}</p>}<details style={{marginTop:8}}><summary style={{cursor:"pointer",fontSize:13}}>View classification evidence</summary><div style={{paddingTop:8}}>{(item.relevance_evidence?.topics||[]).map(t=><div key={t.topic_id} style={{padding:"7px 0",borderTop:"1px solid var(--pc-line)"}}><b>{t.label}</b><p className="pc-stat-note" style={{margin:"3px 0"}}>{t.topic_id} · score {Math.round(t.score*100)}% · {t.pyq_support_count} approved PYQs</p><p className="pc-stat-note" style={{margin:"3px 0"}}>Matched evidence: {(t.matched_terms||[]).join(", ")||"Syllabus wording"}</p>{(t.syllabus_nodes||[]).length>0&&<div className="pc-stat-note" style={{margin:"3px 0"}}>Official syllabus: {t.syllabus_nodes.map(n=><span key={n.node_id}>{n.title} ({n.paper_code}, {n.source_cycle_year||"cycle not stated"}) · {n.source_document_url?<a href={n.source_document_url} target="_blank" rel="noreferrer" className="pc-inline-link">Source document</a>:n.source_id}; </span>)}</div>}</div>)}{(item.relevance_evidence?.limitations||[]).map((x,i)=><p key={i} className="pc-stat-note">{x}</p>)}</div></details></div>}<p className="pc-stat-note">Also relevant to: {(item.exam_mappings||[]).map(x=>EXAMS.find(e=>e[0]===x.exam_id)?.[1]||x.exam_id).join(" · ")||"This exam only"}</p><div style={{display:"flex",gap:8,flexWrap:"wrap"}}><button className="pc-secondary" disabled={busy} onClick={()=>act(()=>updateCurrentAffairsState(item.id,{saved:true,revision_status:"review"}),"Saved for revision.")}><Bookmark size={13}/> Save for revision</button><a className="pc-inline-link" href={item.canonical_url} target="_blank" rel="noreferrer">Source <ExternalLink size={13}/></a></div></article>)}
  </section>
  <section className="pc-panel" style={{marginTop:16}}><div className="pc-settings-heading"><span className="pc-action-icon"><Bookmark size={19}/></span><div><h2>Revision queue</h2><p>Items saved for later review are stored per account.</p></div></div>{revision.length===0?<p className="pc-stat-note">Save approved items above to build your revision queue.</p>:revision.map((r:any)=><article key={r.id} style={{borderBottom:"1px solid var(--pc-line)",padding:"10px 0"}}><b>{r.title}</b><p className="pc-stat-note">{r.source_name} · {r.revision_status}</p><div style={{display:"flex",gap:8,flexWrap:"wrap"}}><select className="pc-input" value={r.revision_status} onChange={async e=>{await act(()=>updateCurrentAffairsState(r.id,{revision_status:e.target.value}));}}><option value="new">New</option><option value="learning">Learning</option><option value="review">Review</option><option value="mastered">Mastered</option></select><button className="pc-secondary" disabled={busy} onClick={()=>act(()=>updateCurrentAffairsState(r.id,{read:!r.is_read}))}>{r.is_read?"Mark unread":"Mark read"}</button><button className="pc-secondary" disabled={busy} onClick={()=>act(()=>updateCurrentAffairsState(r.id,{saved:false}))}>Remove saved</button><a className="pc-inline-link" href={r.canonical_url} target="_blank" rel="noreferrer">Source <ExternalLink size={13}/></a></div></article>)}</section>
  <section className="pc-panel" style={{marginTop:16}}>
   <div className="pc-settings-heading"><span className="pc-action-icon"><FileText size={19}/></span><div><h2>Edition archive and automation history</h2><p>Saved, versioned editions and feed polling results.</p></div></div>
   <h3>Saved editions</h3>{editions.length===0?<p className="pc-stat-note">No editions generated yet.</p>:editions.map(e=><div key={e.id} style={{display:"flex",justifyContent:"space-between",padding:"8px 0",borderBottom:"1px solid var(--pc-line)"}}><div><b>{e.title}</b><p className="pc-stat-note">{e.edition_type} · {e.exam_id} · {e.period_start}–{e.period_end} · {e.source_count} sources</p></div><button className="pc-secondary" onClick={()=>openEdition(e.id)}>Open</button></div>)}
   <h3 style={{marginTop:18}}>Recent automation jobs</h3>{jobs.slice(0,8).map(j=><p className="pc-stat-note" key={j.id}>{j.started_at} · {j.job_type} · {j.status} · {j.job_type==="relevance_refresh"?j.discovered_count:j.new_item_count}{j.job_type==="scheduled_editions"?" editions generated":j.job_type==="relevance_refresh"?" items re-scored · "+j.new_item_count+" mapped":" new records"} · {j.error||"No errors"}</p>)}
   <h3 style={{marginTop:22}}>Historical archive coverage</h3>
   <p className="pc-stat-note">Rolling 12-month source checks. “Checked empty” means no dated links were found; it does not prove that the publisher had no releases. All discoveries remain pending editorial review.</p>
   {archiveCoverage.length===0?<p className="pc-stat-note">No archive coverage has been recorded yet. The worker records this after its first scheduled archive scan.</p>:archiveCoverage.map((source:any)=><article key={source.source_key} style={{borderTop:"1px solid var(--pc-line)",padding:"12px 0"}}>
    <div style={{display:"flex",justifyContent:"space-between",gap:10,flexWrap:"wrap"}}><b>{source.name}</b><span className="pc-status-pill">{source.months_checked}/{source.months_expected} months checked · {source.records_found_months} with records</span></div>
    <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(105px,1fr))",gap:6,marginTop:10}}>
     {(source.months||[]).map((month:any)=><div key={month.month_key} title={month.error||month.status} style={{border:"1px solid var(--pc-line)",borderRadius:8,padding:"7px",fontSize:12}}>
      <b>{month.month_key}</b><div style={{color:"var(--pc-muted)",marginTop:3}}>{month.status==="records_found"?month.discovered_count+" found":month.status==="checked_empty"?"Checked · empty":month.status==="failed"?"Failed":"Not checked"}</div>
     </div>)}
    </div>
   </article>)}
  </section>
  {error&&<div className="pc-alert" style={{marginTop:16}}>{error}</div>}{notice&&<div className="pc-alert" style={{marginTop:16}}>{notice}</div>}
 </AppShell>
}
