"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { BookOpen, ExternalLink, Search, RefreshCw } from "lucide-react";
import AppShell from "@/components/AppShell";
import { getCurrentUser, getBaseMaterialCatalog, getMaterialAcquisitionStatus, getGeneratedTopicMaterials, getOriginalStudyMaterials, type BaseMaterialCatalog, type MaterialAcquisitionStatus, type GeneratedTopicMaterial, type OriginalStudyMaterial, type OriginalStudyMaterialResponse, type User } from "@/lib/api";

const exams=[
 ["","All examinations"],
 ["upsc_cse","UPSC CSE"],
 ["upsc_ifos","UPSC IFoS"],
 ["uppsc_pcs","UPPSC PCS"],
 ["uppsc_acf_rfo","UPPSC ACF/RFO"],
] as const;

export default function StudyMaterialsPage(){
 const router=useRouter();
 const[user,setUser]=useState<User|null>(null);
 const[data,setData]=useState<BaseMaterialCatalog|null>(null);
 const[acquisition,setAcquisition]=useState<MaterialAcquisitionStatus|null>(null);
 const[generatedNotes,setGeneratedNotes]=useState<GeneratedTopicMaterial[]>([]);\n const[originalLibrary,setOriginalLibrary]=useState<OriginalStudyMaterialResponse|null>(null);
 const[exam,setExam]=useState("");
 const[domain,setDomain]=useState("");
 const[query,setQuery]=useState("");
 const[loading,setLoading]=useState(true);
 const[error,setError]=useState("");
 const load=useCallback(async()=>{
  setLoading(true);setError("");
  try{const [catalog,status,notes,original]=await Promise.all([getBaseMaterialCatalog(exam||undefined,domain||undefined,query||undefined),getMaterialAcquisitionStatus(),getGeneratedTopicMaterials(exam||undefined,500),getOriginalStudyMaterials(exam||undefined)]);setData(catalog);setAcquisition(status);setGeneratedNotes(notes.items);setOriginalLibrary(original)}
  catch(e){setError(e instanceof Error?e.message:"Unable to load the study catalogue")}
  finally{setLoading(false)}
 },[exam,domain,query]);
 useEffect(()=>{getCurrentUser().then(setUser).catch(()=>router.replace("/login"))},[router]);
 useEffect(()=>{if(user)load()},[user,load]);
 const selectedDomain=useMemo(()=>data?.domains.find(x=>x.id===domain),[data,domain]);
 if(!user)return <main className="auth-loading">Loading study materials…</main>;
 return <AppShell userName={user.display_name} title="Study materials">
  <div className="pc-page-heading">
   <div><div className="pc-kicker">POPULATED KNOWLEDGE BASE · AUTOMATIC TOPIC MAPPING</div><h1>Study materials</h1><p>Topic-wise learning paths, official source links, study objectives and practice guidance across all four examinations.</p></div>
   <button className="pc-secondary" onClick={load} disabled={loading}><RefreshCw size={15}/> Refresh catalogue</button>
  </div>
  <section className="pc-panel" style={{marginBottom:16}}><div className="pc-section-head"><div><div className="pc-kicker">BACKGROUND KNOWLEDGE PIPELINE</div><h2 className="pc-section-title">Automatic source acquisition</h2></div><span className="pc-count">{acquisition?.sources.filter(x=>x.status==="completed").length??0} sources refreshed</span></div><p className="pc-stat-note">{acquisition?.notice??"Publisher sources are checked automatically in the background."}</p><p className="pc-stat-note">PDF references remain link-only unless an operator supplies an explicit, evidence-backed reuse policy. Permitted PDFs are downloaded, text-extracted/OCR-processed, versioned and indexed automatically; the AI classification queue retries low-confidence records without candidate tagging.</p><div className="pc-grid" style={{gridTemplateColumns:"repeat(auto-fit,minmax(150px,1fr))",marginTop:12}}><div><div className="pc-stat-label">PUBLISHER RECORDS</div><div className="pc-stat-value">{acquisition?.documents_total??0}</div></div><div><div className="pc-stat-label">HTML FETCHED</div><div className="pc-stat-value">{acquisition?.extracted_html??0}</div></div><div><div className="pc-stat-label">RIGHTS-ELIGIBLE CONTENT</div><div className="pc-stat-value">{acquisition?.rights_eligible_html??0}</div></div><div><div className="pc-stat-label">LINK-ONLY HTML</div><div className="pc-stat-value">{acquisition?.extracted_link_only_html??0}</div></div><div><div className="pc-stat-label">AUTO-CLASSIFIED</div><div className="pc-stat-value">{acquisition?.automatically_classified??0}</div></div><div><div className="pc-stat-label">PDF REFERENCES</div><div className="pc-stat-value">{acquisition?.pdf_references??0}</div></div><div><div className="pc-stat-label">RIGHTS-ELIGIBLE PDFS EXTRACTED</div><div className="pc-stat-value">{acquisition?.extracted_pdf??0}</div></div><div><div className="pc-stat-label">PDF PAGES WITH TEXT / OCR</div><div className="pc-stat-value">{acquisition?.pdf_pages_with_text??0} / {acquisition?.pdf_pages_total??0}</div></div><div><div className="pc-stat-label">PDF FILE VERSIONS</div><div className="pc-stat-value">{acquisition?.pdf_file_versions_preserved??0}</div></div><div><div className="pc-stat-label">DOCUMENT VERSIONS</div><div className="pc-stat-value">{acquisition?.document_versions_preserved??0}</div></div><div><div className="pc-stat-label">AWAITING CLASSIFICATION</div><div className="pc-stat-value">{acquisition?.awaiting_automatic_classification??0}</div></div><div><div className="pc-stat-label">SCHEDULED SOURCES</div><div className="pc-stat-value">{acquisition?.sources.length??0}</div></div></div><details style={{marginTop:12}}><summary style={{cursor:"pointer",fontWeight:700}}>View source refresh health</summary><div style={{overflowX:"auto",marginTop:10}}><table className="pc-table"><thead><tr><th>Publisher</th><th>Status</th><th>Records</th><th>Last successful refresh</th><th>Failures</th></tr></thead><tbody>{(acquisition?.sources??[]).map(source=><tr key={source.source_id}><td>{source.title}</td><td>{source.status.replaceAll("_"," ")}</td><td>{source.documents_seen}</td><td>{source.last_success_at?new Date(source.last_success_at).toLocaleString():"Awaiting first run"}</td><td>{source.failure_count}{source.last_error&&<div className="pc-stat-note">{source.last_error}</div>}</td></tr>)}</tbody></table></div></details></section>
  <section className="pc-panel" style={{marginBottom:16}}>
   <div className="pc-section-head"><div><div className="pc-kicker">FIRST-PARTY KNOWLEDGE BASE · NO THIRD-PARTY COURSE COPIES</div><h2 className="pc-section-title">Original PrepCompass study notes</h2></div><span className="pc-count">{originalLibrary?.coverage.material_count??0} authored modules</span></div>
   <p className="pc-stat-note">{originalLibrary?.notice??"Independently authored notes with exam and syllabus-topic mappings."}</p>
   <div className="pc-grid" style={{gridTemplateColumns:"repeat(auto-fit,minmax(150px,1fr))",marginTop:12}}>
    {exams.filter(x=>x[0]).map(x=><div key={x[0]}><div className="pc-stat-label">{x[1]}</div><div className="pc-stat-value">{originalLibrary?.coverage.exam_coverage[x[0]]??0}</div><div className="pc-stat-note">mapped modules</div></div>)}
   </div>
   {originalLibrary?.items.length ? <div style={{display:"grid",gap:12,marginTop:14}}>
    {originalLibrary.items.map(material=><details key={material.id} className="pc-panel" style={{padding:14}}>
     <summary style={{cursor:"pointer",fontWeight:700}}>{material.title}<div className="pc-stat-note">{material.domain} · {material.topic_ids.join(" · ")}</div></summary>
     <div style={{whiteSpace:"pre-wrap",lineHeight:1.7,marginTop:12}}>{material.content}</div>
     <div className="pc-stat-note" style={{marginTop:10}}>First-party PrepCompass material · {material.stage.join(", ")} · {material.paper_codes.join(", ")}</div>
    </details>)}
   </div> : <div className="pc-empty">No original notes are mapped to this examination yet.</div>}
  </section>
  <div className="pc-grid" style={{marginBottom:16}}>
   <section className="pc-panel"><div className="pc-stat-label">TOPIC LEARNING PATHS</div><div className="pc-stat-value">{data?.counts.topics??0}</div><div className="pc-stat-note">Automatically mapped from the shared topic taxonomy</div></section>
   <section className="pc-panel"><div className="pc-stat-label">SUBJECT DOMAINS</div><div className="pc-stat-value">{data?.counts.domains??0}</div><div className="pc-stat-note">General studies and specialist domains</div></section>
   <section className="pc-panel"><div className="pc-stat-label">CURATED SOURCES</div><div className="pc-stat-value">{data?.counts.sources??0}</div><div className="pc-stat-note">Official publishers and learning repositories</div></section>
  </div>
  <section className="pc-panel" style={{marginBottom:16}}>
   <div className="pc-filter-row">
    <label className="pc-field-label">Examination<select className="pc-input" value={exam} onChange={e=>{setExam(e.target.value);setDomain("")}}>{exams.map(x=><option key={x[0]} value={x[0]}>{x[1]}</option>)}</select></label>
    <label className="pc-field-label">Subject domain<select className="pc-input" value={domain} onChange={e=>setDomain(e.target.value)}><option value="">All domains</option>{(data?.domains||[]).map(d=><option key={d.id} value={d.id}>{d.name} ({d.topic_count})</option>)}</select></label>
    <label className="pc-field-label">Find a topic<div style={{display:"flex",gap:6}}><input className="pc-input" value={query} onChange={e=>setQuery(e.target.value)} placeholder="e.g. federalism, silviculture, minerals"/><button className="pc-secondary" onClick={load}><Search size={15}/></button></div></label>
   </div>
   <p className="pc-stat-note">{selectedDomain?selectedDomain.name+" topic pathway": "All available subject domains"} · {data?.count??0} matching topics</p>
  </section>
  {error&&<div className="pc-alert">{error}</div>}
  {loading?<div className="pc-empty">Loading the topic catalogue…</div>:
   data?.items.length? <div style={{display:"grid",gap:14}}>
    {data.items.map(topic=><article className="pc-panel" key={topic.topic_id}>
     <div className="pc-section-head"><div><div className="pc-kicker">{topic.domain} · {topic.topic_id}</div><h2 className="pc-section-title">{topic.title}</h2></div><span className="pc-count">{topic.resources.length} sources</span></div>
     <p className="pc-stat-note">{topic.scope_note}</p>
     <div className="pc-grid" style={{gridTemplateColumns:"repeat(auto-fit,minmax(220px,1fr))"}}>
      <div><b>What you should learn</b><ul>{topic.learning_objectives.map((x,i)=><li key={i}>{x}</li>)}</ul></div>
      <div><b>Study checklist</b><ul>{topic.checklist.slice(0,6).map((x,i)=><li key={i}>{x}</li>)}</ul></div>
     </div>
     {generatedNotes.filter(note=>note.topic_id===topic.topic_id && (!exam || note.exam_id===exam)).length>0 ? <details style={{marginTop:12}}><summary style={{cursor:"pointer",fontWeight:700}}>Open automatically generated, source-cited study notes ({generatedNotes.filter(note=>note.topic_id===topic.topic_id && (!exam || note.exam_id===exam)).length})</summary><div style={{display:"grid",gap:14,marginTop:12}}>{generatedNotes.filter(note=>note.topic_id===topic.topic_id && (!exam || note.exam_id===exam)).map(note=><section key={note.exam_id+note.topic_id} style={{borderTop:"1px solid var(--pc-line)",paddingTop:10}}><div className="pc-kicker">{exams.find(x=>x[0]===note.exam_id)?.[1]||note.exam_id} · confidence {Math.round(note.confidence*100)}% · {note.provider||"AI"}</div><div style={{whiteSpace:"pre-wrap",lineHeight:1.65}}>{note.notes_markdown}</div><div className="pc-stat-note" style={{marginTop:10}}>Sources</div><ul>{note.citations.map(citation=><li key={citation.chunk_id}><a className="pc-inline-link" href={citation.url} target="_blank" rel="noreferrer">{citation.publisher||citation.title} · {citation.locator||citation.title} <ExternalLink size={12}/></a></li>)}</ul></section>)}</div></details> : <p className="pc-stat-note" style={{marginTop:12}}>Source-grounded notes are generated automatically when the knowledge base contains enough independent evidence. No note-writing or classification is required.</p>}
     <details style={{marginTop:12}}>
      <summary style={{cursor:"pointer",fontWeight:700}}>Open complete study sequence and source links</summary>
      <div style={{display:"grid",gap:12,marginTop:12}}>
       {topic.study_sequence.map(step=><section key={step.step} style={{borderTop:"1px solid var(--pc-line)",paddingTop:10}}>
        <b>{step.step}. {step.title}</b><p>{step.guidance}</p>
        {step.resources.length>0&&<ul>{step.resources.map(source=><li key={source.id}><a className="pc-inline-link" href={source.url} target="_blank" rel="noreferrer">{source.title} <ExternalLink size={12}/></a><div className="pc-stat-note">{source.authority} source · {source.notes}</div></li>)}</ul>}
       </section>)}
      </div>
     </details>
     <details style={{marginTop:10}}><summary style={{cursor:"pointer",fontWeight:700}}>Practice and revision guidance</summary><div style={{paddingTop:10}}><p><b>Prelims:</b> {topic.practice_plan.prelims}</p><p><b>Mains:</b> {topic.practice_plan.mains}</p><p><b>Revision:</b> {topic.practice_plan.revision}</p></div></details>
    </article>)}
   </div>:<div className="pc-empty"><BookOpen size={24}/><h3>No matching topics</h3><p>Clear the search or select another examination. The complete shared catalogue remains available.</p><button className="pc-secondary" onClick={()=>{setExam("");setDomain("");setQuery("")}}>Clear filters</button></div>}
  <p className="pc-stat-note" style={{marginTop:16}}>{data?.notice} Source catalogue entries are links and metadata; copyrighted textbooks and third-party books are not copied into PrepCompass.</p>
 </AppShell>
}
