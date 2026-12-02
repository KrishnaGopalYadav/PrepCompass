"use client";
import {useCallback,useEffect,useState} from "react";
import {useRouter} from "next/navigation";
import {BarChart3,BookOpenCheck,RefreshCw,Timer,TrendingUp,FilePenLine} from "lucide-react";
import AppShell from "@/components/AppShell";
import {getCurrentUser,User,getPyqTrends,getPerformanceAnalytics,getMainsQuestions,evaluateMainsAnswer,PyqTrendData,PerformanceData,MainsQuestion,MainsEvaluation} from "@/lib/api";

const exams=[["upsc_cse","UPSC CSE"],["upsc_ifos","UPSC IFoS"],["uppsc_pcs","UPPSC PCS"],["uppsc_acf_rfo","UPPSC ACF/RFO"]];
const stages=[["","All stages"],["preliminary","Prelims"],["mains","Mains"]];
const pct=(v:number)=>Math.max(0,Math.min(100,v));
export default function IntelligencePage(){
 const router=useRouter();
 const[user,setUser]=useState<User|null>(null);
 const[exam,setExam]=useState("upsc_cse");
 const[stage,setStage]=useState("");
 const[trends,setTrends]=useState<PyqTrendData|null>(null);
 const[performance,setPerformance]=useState<PerformanceData|null>(null);
 const[questions,setQuestions]=useState<MainsQuestion[]>([]);
 const[selectedQuestion,setSelectedQuestion]=useState("");
 const[answer,setAnswer]=useState("");
 const[evaluation,setEvaluation]=useState<MainsEvaluation|null>(null);
 const[busy,setBusy]=useState(false);
 const[loading,setLoading]=useState(true);
 const[error,setError]=useState("");
 const load=useCallback(async()=>{
  setLoading(true);setError("");
  try{
   const [t,p,q]=await Promise.all([getPyqTrends(exam,stage||undefined),getPerformanceAnalytics(exam),getMainsQuestions(exam)]);
   setTrends(t);setPerformance(p);setQuestions(q.items);
   setSelectedQuestion(old=>q.items.some(x=>String(x.id)===old)?old:(q.items[0]?String(q.items[0].id):""));
  }catch(e){setError(e instanceof Error?e.message:"Could not load intelligence data")}
  finally{setLoading(false)}
 },[exam,stage]);
 useEffect(()=>{getCurrentUser().then(setUser).catch(()=>router.replace("/login"))},[router]);
 useEffect(()=>{if(user)load()},[user,load]);
 async function submitAnswer(e:React.FormEvent){
  e.preventDefault();if(!selectedQuestion||answer.trim().length<20)return;
  setBusy(true);setError("");setEvaluation(null);
  try{const result=await evaluateMainsAnswer(Number(selectedQuestion),answer);setEvaluation(result)}
  catch(err){setError(err instanceof Error?err.message:"Evaluation could not be completed")}
  finally{setBusy(false)}
 }
 if(!user)return <main className="auth-loading">Loading performance intelligence…</main>;
 return <AppShell userName={user.display_name} title="PYQ & performance intelligence">
  <div className="pc-page-heading"><div><div className="pc-kicker">STAGE 6 · PERFORMANCE INTELLIGENCE</div><h1>PYQ & answer intelligence</h1><p>Understand exam trends, diagnose practice performance and improve Mains answer writing.</p></div><button className="pc-secondary" onClick={load} disabled={loading}><RefreshCw size={15}/> Refresh</button></div>
  {error&&<div className="pc-alert">{error}</div>}
  <section className="pc-panel" style={{marginBottom:16}}><div className="pc-form-grid">
   <label className="pc-form">EXAMINATION<select value={exam} onChange={e=>setExam(e.target.value)}>{exams.map(([v,l])=><option value={v} key={v}>{l}</option>)}</select></label>
   <label className="pc-form">PYQ STAGE<select value={stage} onChange={e=>setStage(e.target.value)}>{stages.map(([v,l])=><option value={v} key={v}>{l}</option>)}</select></label>
  </div></section>
  <div className="pc-grid pc-result-stats" style={{marginBottom:16}}>
   <div className="pc-panel"><span className="pc-stat-label">APPROVED PYQS IN INDEX</span><b className="pc-stat-value">{trends?.approved_question_count??"—"}</b></div>
   <div className="pc-panel"><span className="pc-stat-label">SUBMITTED MOCKS</span><b className="pc-stat-value">{performance?.submitted_attempts??"—"}</b></div>
   <div className="pc-panel"><span className="pc-stat-label">SCORED RESPONSES</span><b className="pc-stat-value">{performance?.scored_responses??"—"}</b></div>
  </div>
  <section className="pc-panel" style={{marginBottom:16}}>
   <div className="pc-settings-heading"><span className="pc-action-icon"><BarChart3 size={19}/></span><div><h2>PYQ topic frequency</h2><p>Counts of approved, topic-tagged questions by year. These are catalogue coverage statistics, not predictions.</p></div></div>
   {loading?<p className="pc-stat-note">Loading PYQ data…</p>:trends?.topics.length? <div style={{overflowX:"auto"}}><table className="pc-data-table"><thead><tr><th>Topic</th><th>Questions</th><th>Year-wise distribution</th></tr></thead><tbody>{trends.topics.slice(0,30).map(t=><tr key={t.exam_id+":"+t.topic_id}><td><b>{t.topic_label}</b><small>{t.exam_id} · {t.topic_id}</small></td><td>{t.question_count}</td><td><div style={{display:"flex",gap:6,flexWrap:"wrap"}}>{t.years.map(y=><span className="pc-status-pill" key={y.year}>{y.year}: {y.count}</span>)}</div></td></tr>)}</tbody></table></div>:<div className="pc-empty">No approved PYQs with topic tags are available for this filter yet. Add and review paper records to build this dataset.</div>}
   {trends&&<p className="pc-stat-note">{trends.notice}</p>}
  </section>
  <section className="pc-panel" style={{marginBottom:16}}>
   <div className="pc-settings-heading"><span className="pc-action-icon"><TrendingUp size={19}/></span><div><h2>Your mock performance</h2><p>Accuracy and explicit time-per-response measurements from submitted, scored attempts.</p></div></div>
   {performance&&performance.topics.length?<div style={{overflowX:"auto"}}><table className="pc-data-table"><thead><tr><th>Topic</th><th>Accuracy</th><th>Responses</th><th>Avg. time</th></tr></thead><tbody>{performance.topics.map(t=><tr key={t.exam_id+":"+t.topic_id}><td><b>{t.topic_label}</b><small>{t.exam_id}</small></td><td><div style={{minWidth:110}}><b>{t.accuracy_percent}%</b><div style={{height:6,background:"var(--pc-surface-soft)",borderRadius:8,marginTop:5}}><div style={{height:6,width:pct(t.accuracy_percent)+"%",background:"var(--pc-accent)",borderRadius:8}}/></div></div></td><td>{t.correct}/{t.attempts}</td><td>{t.average_seconds===null?"Not recorded":Math.round(t.average_seconds)+" sec"}</td></tr>)}</tbody></table></div>:<div className="pc-empty">Complete timed mock assessments with verified answer keys and topic tags to unlock personal performance analytics.</div>}
   {performance&&<><h3 style={{marginTop:22}}>Difficulty breakdown</h3><div className="pc-grid" style={{gridTemplateColumns:"repeat(auto-fit,minmax(160px,1fr))"}}>{performance.difficulty.map(d=><div className="pc-panel" key={d.key}><b style={{textTransform:"capitalize"}}>{d.key}</b><div className="pc-stat-value">{d.accuracy_percent}%</div><small>{d.attempts} scored · {d.average_seconds===null?"time unavailable":Math.round(d.average_seconds)+" sec avg"}</small></div>)}</div><p className="pc-stat-note">{performance.notice}</p></>}
  </section>
  <section className="pc-panel" style={{marginBottom:16}}>
   <div className="pc-settings-heading"><span className="pc-action-icon"><FilePenLine size={19}/></span><div><h2>Mains answer evaluator</h2><p>Submit an answer to an approved written PYQ. Feedback is formative, source-grounded where retrieval finds relevant material, and never an official mark.</p></div></div>
   {questions.length?<form className="pc-form" onSubmit={submitAnswer}>
    <label className="pc-form">SELECT A MAINS QUESTION<select value={selectedQuestion} onChange={e=>{setSelectedQuestion(e.target.value);setEvaluation(null)}}>{questions.map(q=><option value={q.id} key={q.id}>{q.cycle_year} · Q{q.question_number} · {q.question_text.slice(0,110)}</option>)}</select></label>
    {questions.find(q=>String(q.id)===selectedQuestion)&&<div className="pc-panel" style={{margin:"12px 0"}}><b>{questions.find(q=>String(q.id)===selectedQuestion)?.question_text}</b><small>{questions.find(q=>String(q.id)===selectedQuestion)?.marks||15} marks · {questions.find(q=>String(q.id)===selectedQuestion)?.topic_ids.join(", ")}</small></div>}
    <label className="pc-form">YOUR ANSWER<textarea rows={12} minLength={20} maxLength={30000} value={answer} onChange={e=>{setAnswer(e.target.value);setEvaluation(null)}} placeholder="Write your introduction, structured arguments, evidence/examples and conclusion…" required/></label>
    <div className="pc-form-actions"><span className="pc-stat-note">{answer.trim()?answer.trim().split(/\s+/).length:0} words</span><button className="pc-primary" disabled={busy||answer.trim().length<20||!selectedQuestion}>{busy?"Evaluating…":"Evaluate answer"}</button></div>
   </form>:<div className="pc-empty">No approved written Mains questions found for this exam. Add a Mains paper, enter written questions, and approve them in Question review.</div>}
   {evaluation&&<div className="pc-panel" style={{marginTop:16}}><div className="pc-kicker">FORMATIVE FEEDBACK · {evaluation.status.replaceAll("_"," ")}</div><div className="pc-grid" style={{gridTemplateColumns:"repeat(auto-fit,minmax(130px,1fr))"}}>{Object.entries(evaluation.rubric).map(([k,v])=><div className="pc-panel" key={k}><small style={{textTransform:"capitalize"}}>{k.replaceAll("_"," ")}</small><b className="pc-stat-value">{v}/10</b></div>)}</div>{evaluation.overall_score!==null&&<h3>Indicative rubric total: {evaluation.overall_score} / {evaluation.max_score}</h3>}<p>{evaluation.feedback.summary}</p>{(["strengths","improvements","missing_dimensions","suggested_outline"] as const).map(k=><div key={k}><h3 style={{textTransform:"capitalize"}}>{k.replaceAll("_"," ")}</h3><ul>{evaluation.feedback[k].map((x,i)=><li key={i}>{x}</li>)}</ul></div>)}{evaluation.citations.map(c=><div className="pc-source-card" key={c.chunk_id}><b>{c.title}</b><p>{c.excerpt}</p>{c.url&&<a href={c.url} target="_blank" rel="noreferrer">Open source</a>}</div>)}<p className="pc-stat-note">{evaluation.notice}</p></div>}
  </section>
  <section className="pc-panel"><div className="pc-settings-heading"><span className="pc-action-icon"><BookOpenCheck size={19}/></span><div><h2>How to improve data quality</h2><p>Stage 6 only becomes useful as the reviewed question catalogue and your timed attempts grow.</p></div></div><ul><li>Record exam, stage, year, paper code and confirmed syllabus tags for every PYQ.</li><li>Mark difficulty as easy, moderate or difficult only after review; otherwise leave it unclassified.</li><li>Use official or corrected answer keys before interpreting objective-test accuracy.</li><li>Log elapsed question time during practice; missing time remains missing rather than inferred.</li><li>For Mains, use approved written PYQs and treat AI feedback as a coaching aid, not examiner marks.</li></ul></section>
 </AppShell>
}
