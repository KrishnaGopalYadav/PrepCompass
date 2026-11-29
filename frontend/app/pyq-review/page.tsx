"use client";
import {useEffect,useState} from "react";
import {useRouter} from "next/navigation";
import {Check,ChevronDown,RefreshCw,Save,ThumbsDown} from "lucide-react";
import AppShell from "@/components/AppShell";
import {getCurrentUser,User,getResourceDocuments,getDocumentQuestions,editPyqQuestion,reviewPyqQuestion,suggestPyqTopics,ResourceDocument,PyqQuestion} from "@/lib/api";

export default function PyqReviewPage(){
 const router=useRouter();const[user,setUser]=useState<User|null>(null);const[docs,setDocs]=useState<ResourceDocument[]>([]);const[documentId,setDocumentId]=useState<number>(0);const[questions,setQuestions]=useState<PyqQuestion[]>([]);const[busy,setBusy]=useState(false);const[error,setError]=useState("");const[message,setMessage]=useState("");const[suggestions,setSuggestions]=useState<Record<number,{topic_id:string;label:string;confidence:number}[]>>({});
 async function loadDocs(){const r=await getResourceDocuments();setDocs(r.items);if(!documentId&&r.items.length)setDocumentId(r.items[0].id)}
 async function loadQuestions(id:number){const r=await getDocumentQuestions(id);setQuestions(r.items)}
 useEffect(()=>{getCurrentUser().then(u=>{setUser(u);return loadDocs()}).catch(()=>router.replace("/login"))},[router]);
 useEffect(()=>{if(documentId)loadQuestions(documentId).catch(e=>setError(e.message))},[documentId]);
 async function suggest(q:PyqQuestion){try{const text=(document.getElementById("question-"+q.id) as HTMLTextAreaElement).value;const r=await suggestPyqTopics(text);setSuggestions(old=>({...old,[q.id]:r.items}))}catch(e){setError(e instanceof Error?e.message:"Topic suggestions unavailable")}}
 async function save(q:PyqQuestion,decision?:"approve"|"reject"){
  setBusy(true);setError("");setMessage("");
  try{const area=document.getElementById("question-"+q.id) as HTMLTextAreaElement;const tags=document.getElementById("topics-"+q.id) as HTMLInputElement;const options=document.getElementById("options-"+q.id) as HTMLTextAreaElement;const page=document.getElementById("page-"+q.id) as HTMLInputElement;const marks=document.getElementById("marks-"+q.id) as HTMLInputElement;const negative=document.getElementById("negative-"+q.id) as HTMLInputElement;
   await editPyqQuestion(q.id,{question_text:area.value,options:options.value.split("\n").map(x=>x.trim()).filter(Boolean),question_type:q.question_type,topic_ids:tags.value.split(",").map(x=>x.trim()).filter(Boolean),page_number:page.value?Number(page.value):null,marks:marks.value?Number(marks.value):null,negative_marks:negative.value?Number(negative.value):null});
   if(decision)await reviewPyqQuestion(q.id,decision,"Reviewed in PrepCompass");
   setMessage(decision==="approve"?"Question approved and available for PYQ mocks.":decision==="reject"?"Question rejected.":"Question edits saved; it remains pending review.");
   await loadQuestions(documentId);
  }catch(e){setError(e instanceof Error?e.message:"Could not save question")}finally{setBusy(false)}
 }
 if(!user)return <main className="auth-loading">Loading review queue…</main>;
 return <AppShell userName={user.display_name} title="Question review"><div className="pc-page-heading"><div><div className="pc-kicker">STAGE 2D · HUMAN QUALITY GATE</div><h1>PYQ review queue</h1><p>Check extracted text, options, page provenance and topic tags before approval.</p></div><button className="pc-secondary" onClick={()=>documentId&&loadQuestions(documentId)}><RefreshCw size={15}/> Refresh</button></div>
 {error&&<div className="pc-alert">{error}</div>}{message&&<div className="pc-alert" style={{background:"#edf7f1",color:"#286d55"}}>{message}</div>}
 <section className="pc-panel" style={{marginBottom:16}}><label className="pc-form">SELECT PAPER<select value={documentId||""} onChange={e=>setDocumentId(Number(e.target.value))}><option value="">Choose a paper</option>{docs.map(d=><option key={d.id} value={d.id}>{d.title} · {d.cycle_year}</option>)}</select></label><p className="pc-stat-note">Only pending-review questions are shown. Approval is a human decision, not an automatic extraction confidence threshold.</p></section>
 {questions.length?questions.map(q=><article className="pc-panel" key={q.id} style={{marginBottom:14}}><div className="pc-section-head"><div><div className="pc-kicker">QUESTION {q.question_number} · PAGE {q.page_number||"NOT SET"}</div><h2 className="pc-section-title">Review extracted question</h2></div><span className="pc-count">{Math.round((q.extraction_confidence||0)*100)}% extraction confidence</span></div>
 <label className="pc-form">QUESTION TEXT<textarea id={"question-"+q.id} rows={5} defaultValue={q.question_text}/></label>
 <label className="pc-form" style={{marginTop:12}}>OPTIONS — ONE PER LINE<textarea id={"options-"+q.id} rows={4} defaultValue={q.options.join("\n")}/></label>
 <div className="pc-grid" style={{marginTop:12}}><label className="pc-form">MARKS<input id={"marks-"+q.id} type="number" min="0" max="100" step="0.01" defaultValue={q.marks??""}/></label><label className="pc-form">NEGATIVE MARKS<input id={"negative-"+q.id} type="number" min="0" max="100" step="0.01" defaultValue={q.negative_marks??""}/></label><label className="pc-form">TOPIC IDS — COMMA SEPARATED<input id={"topics-"+q.id} defaultValue={q.topic_ids.join(", ")} placeholder="gs.polity_governance"/></label><label className="pc-form">SOURCE PAGE<input id={"page-"+q.id} type="number" min="1" defaultValue={q.page_number||""}/></label></div>
 <div className="pc-form-actions"><button className="pc-secondary" type="button" onClick={()=>suggest(q)}>Suggest topic tags</button>{(suggestions[q.id]||[]).map(s=><button type="button" className="pc-secondary" key={s.topic_id} title={s.confidence+" confidence"} onClick={()=>{const input=document.getElementById("topics-"+q.id) as HTMLInputElement;const values=input.value.split(",").map(x=>x.trim()).filter(Boolean);if(!values.includes(s.topic_id))input.value=[...values,s.topic_id].join(", ")}}>{s.label} · {s.topic_id}</button>)}</div><div className="pc-review-source"><span>Origin: {q.record_origin}</span><span>Type: {q.question_type}</span><span>Answer key: {q.answer_status}</span></div>
 <div className="pc-form-actions"><button className="pc-secondary" disabled={busy} onClick={()=>save(q)}><Save size={14}/> Save edits</button><button className="pc-secondary" disabled={busy} onClick={()=>save(q,"reject")}><ThumbsDown size={14}/> Reject</button><button className="pc-primary" disabled={busy} onClick={()=>save(q,"approve")}><Check size={15}/> Save & approve</button></div></article>):<div className="pc-empty"><Check size={25}/><h2>No pending questions</h2><p>Choose another paper or upload a PDF to create extraction candidates.</p></div>}
 </AppShell>
}
