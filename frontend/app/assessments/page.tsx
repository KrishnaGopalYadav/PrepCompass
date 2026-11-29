"use client";
import {useEffect,useState} from "react";
import {useRouter} from "next/navigation";
import {ClipboardList,Clock3,Play,PlusCircle,RefreshCw} from "lucide-react";
import AppShell from "@/components/AppShell";
import {getCurrentUser,User,getAssessments,createAssessment,Assessment} from "@/lib/api";
const exams=[["upsc_cse","UPSC CSE"],["upsc_ifos","UPSC IFoS"],["uppsc_pcs","UPPSC PCS"],["uppsc_acf_rfo","UPPSC ACF/RFO"]];
const stages=["preliminary","mains","interview"];
export default function AssessmentsPage(){
 const router=useRouter();const[user,setUser]=useState<User|null>(null);const[items,setItems]=useState<Assessment[]>([]);const[busy,setBusy]=useState(false);const[error,setError]=useState("");const[message,setMessage]=useState("");
 const[form,setForm]=useState({title:"PYQ practice test",exam_id:"upsc_cse",stage:"preliminary",duration_minutes:"60",question_limit:"30",minimum_questions:"10",paper_code:""});
 async function load(){const r=await getAssessments();setItems(r.items)}
 useEffect(()=>{getCurrentUser().then(u=>{setUser(u);return load()}).catch(()=>router.replace("/login"))},[router]);
 async function create(e:React.FormEvent){e.preventDefault();setBusy(true);setError("");setMessage("");try{const r=await createAssessment({...form,duration_minutes:Number(form.duration_minutes),question_limit:Number(form.question_limit),minimum_questions:Number(form.minimum_questions),paper_code:form.paper_code.trim()||undefined});setMessage("PYQ-only assessment created. Start it when ready.");await load();router.push("/assessments/"+r.id)}catch(e){setError(e instanceof Error?e.message:"Could not create assessment")}finally{setBusy(false)}}
 if(!user)return <main className="auth-loading">Loading assessments…</main>;
 return <AppShell userName={user.display_name} title="Mock assessments"><div className="pc-page-heading"><div><div className="pc-kicker">STAGE 2E · PRACTICE AND PERFORMANCE</div><h1>Mock assessments</h1><p>Build timed PYQ-only tests from human-approved question records.</p></div><button className="pc-secondary" onClick={load}><RefreshCw size={15}/> Refresh</button></div>
 {error&&<div className="pc-alert">{error}</div>}{message&&<div className="pc-alert" style={{background:"#edf7f1",color:"#286d55"}}>{message}</div>}
 <section className="pc-panel" style={{marginBottom:20}}><div className="pc-kicker">CREATE A TEST</div><h2 className="pc-section-title">Configure your practice session</h2><form className="pc-form-grid" onSubmit={create}>
 <label className="pc-form">TEST TITLE<input value={form.title} onChange={e=>setForm({...form,title:e.target.value})} required minLength={3}/></label>
 <label className="pc-form">EXAM<select value={form.exam_id} onChange={e=>setForm({...form,exam_id:e.target.value})}>{exams.map(([v,l])=><option value={v} key={v}>{l}</option>)}</select></label>
 <label className="pc-form">STAGE<select value={form.stage} onChange={e=>setForm({...form,stage:e.target.value})}>{stages.map(s=><option key={s}>{s}</option>)}</select></label>
 <label className="pc-form">DURATION (MINUTES)<input type="number" min="5" max="600" value={form.duration_minutes} onChange={e=>setForm({...form,duration_minutes:e.target.value})}/></label>
 <label className="pc-form">MAXIMUM QUESTIONS<input type="number" min="1" max="200" value={form.question_limit} onChange={e=>setForm({...form,question_limit:e.target.value})}/></label>
 <label className="pc-form">MINIMUM QUESTIONS REQUIRED<input type="number" min="1" max="200" value={form.minimum_questions} onChange={e=>setForm({...form,minimum_questions:e.target.value})}/></label><label className="pc-form">PAPER CODE FILTER (OPTIONAL)<input value={form.paper_code} onChange={e=>setForm({...form,paper_code:e.target.value})} placeholder="GS1, GS2, Forestry Paper I…"/></label>
 <div className="pc-form-actions"><button className="pc-primary" disabled={busy}><PlusCircle size={15}/> Create PYQ test</button></div></form>
 <div className="pc-disclosure"><b>Assessment integrity</b><p>Only approved PYQs are included. This is a configurable practice blueprint, not a claim to reproduce the latest official examination pattern. Questions without official or corrected answer keys are not scored.</p></div></section>
 <section className="pc-panel"><div className="pc-section-head"><div><div className="pc-kicker">YOUR TESTS</div><h2 className="pc-section-title">Assessment library</h2></div><span className="pc-count">{items.length} tests</span></div>
 {items.length?items.map(t=><article className="pc-session-row" key={t.id}><span className="pc-action-icon"><ClipboardList size={18}/></span><div style={{flex:1}}><b>{t.title}</b><small>{t.exam_id} · {t.stage} · {t.question_count} questions</small><small><Clock3 size={12}/> {t.duration_minutes} minutes · {t.mode} · {t.status}</small></div><button className="pc-primary" onClick={()=>router.push("/assessments/"+t.id)}><Play size={14}/> Open</button></article>):<div className="pc-empty">No tests yet. Approve questions in the PYQ review queue, then create a practice test.</div>}</section>
 </AppShell>
}
