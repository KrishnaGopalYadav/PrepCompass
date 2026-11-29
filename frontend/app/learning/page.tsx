"use client";
import {useCallback,useEffect,useState} from "react";
import {useRouter} from "next/navigation";
import {BrainCircuit,CalendarClock,CheckCircle2,Clock3,RefreshCw,Sparkles,Target} from "lucide-react";
import AppShell from "@/components/AppShell";
import {getCurrentUser,User,getLearningOverview,LearningOverview,createLearningWeeklyProposal,decideLearningWeeklyProposal,recordLearningRevision,updateLearningFocusTask} from "@/lib/api";

export default function LearningPage(){
 const router=useRouter();
 const [user,setUser]=useState<User|null>(null);
 const [data,setData]=useState<LearningOverview|null>(null);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 const [message,setMessage]=useState("");
 const [quality,setQuality]=useState<Record<string,number>>({});
 const load=useCallback(async()=>{const next=await getLearningOverview();setData(next)},[]);
 useEffect(()=>{getCurrentUser().then(u=>{setUser(u);return load()}).catch(()=>router.replace("/login"))},[router,load]);
 async function act(fn:()=>Promise<unknown>,success:string){setBusy(true);setError("");setMessage("");try{await fn();await load();setMessage(success)}catch(e){setError(e instanceof Error?e.message:"Action failed")}finally{setBusy(false)}}
 if(!user)return <main className="auth-loading">Loading adaptive learning…</main>;
 const mastery=data?.mastery||[],due=data?.due_revisions||[],proposal=data?.proposal,tasks=data?.focus_tasks||[];
 return <AppShell userName={user.display_name} title="Adaptive learning">
 <div className="pc-page-heading"><div><div className="pc-kicker">STAGE 5 · PERSONAL LEARNING INTELLIGENCE</div><h1>Adaptive learning</h1><p>Turn scored practice and revision history into a focused next-week plan.</p></div><button className="pc-secondary" onClick={()=>act(load,"Learning evidence refreshed")} disabled={busy}><RefreshCw size={15}/> Refresh</button></div>
 {error&&<div className="pc-alert">{error}</div>}{message&&<div className="pc-alert" role="status">{message}</div>}
 <div className="pc-grid">
  <section className="pc-panel"><div className="pc-stat-label">TOPICS WITH SCORED EVIDENCE</div><div className="pc-stat-value">{data?.evidence.scored_topic_count||0}</div><p className="pc-stat-note">{data?.evidence.scored_responses||0} scored, topic-tagged responses</p></section>
  <section className="pc-panel"><div className="pc-stat-label">REVIEWS DUE</div><div className="pc-stat-value">{due.length}</div><p className="pc-stat-note">Based on spaced-revision schedule</p></section>
  <section className="pc-panel"><div className="pc-stat-label">FOCUS TASKS</div><div className="pc-stat-value">{tasks.filter(x=>x.status!=="completed"&&x.status!=="skipped").length}</div><p className="pc-stat-note">Accepted adaptive tasks</p></section>
 </div>
 <section className="pc-panel" style={{marginTop:16}}><div className="pc-settings-heading"><span className="pc-action-icon"><Target size={19}/></span><div><h2>Topic mastery</h2><p>Evidence-weighted estimates from submitted mocks, not claims of complete syllabus mastery.</p></div></div>
 {mastery.length? <div style={{overflowX:"auto"}}><table className="pc-table" style={{width:"100%",borderCollapse:"collapse"}}><thead><tr><th align="left">Topic</th><th align="right">Score</th><th align="right">Accuracy</th><th align="right">Evidence</th><th align="left">Status</th></tr></thead><tbody>{mastery.map(t=><tr key={t.exam_id+":"+t.topic_id}><td style={{padding:"12px 8px"}}><b>{t.topic_label}</b><div className="pc-stat-note">{t.exam_id} · {t.topic_id}</div></td><td align="right">{t.mastery_score}%</td><td align="right">{t.accuracy_percent}%</td><td align="right">{t.attempts} Q</td><td>{t.mastery_level.replace("_"," ")}</td></tr>)}</tbody></table></div>:<div className="pc-empty"><BrainCircuit size={24}/><p>No topic-level evidence yet. Complete a mock using approved, topic-tagged questions with verified answer keys.</p></div>}
 <p className="pc-stat-note" style={{marginTop:12}}>{data?.evidence.notice}</p></section>
 <section className="pc-panel" style={{marginTop:16}}><div className="pc-settings-heading"><span className="pc-action-icon"><Clock3 size={19}/></span><div><h2>Current-affairs coverage</h2><p>Approved, mapped items from the last 30 days, tracked by exam and topic.</p></div></div>
 {(data?.current_affairs_coverage||[]).length?(data!.current_affairs_coverage.map(x=><div className="pc-session-row" key={x.exam_id+":"+x.topic_id}><div style={{flex:1}}><b>{x.topic_label}</b><small>{x.exam_id} · {x.topic_id}</small></div><span>{x.read_items}/{x.approved_items} read</span><span className="pc-stat-note">{x.unread_items} unread</span></div>)):<div className="pc-empty">No approved, mapped current-affairs items were found in the last 30 days for your account's exam mappings.</div>}
 </section>
 <section className="pc-panel" style={{marginTop:16}}><div className="pc-settings-heading"><span className="pc-action-icon"><CalendarClock size={19}/></span><div><h2>Spaced revision</h2><p>Rate how well you recalled each topic. Weak recall shortens the next interval.</p></div></div>
 {due.length?due.map(r=><div key={r.exam_id+":"+r.topic_id} className="pc-session-row" style={{alignItems:"center"}}><div style={{flex:1}}><b>{r.topic_label||r.topic_id}</b><small>{r.exam_id} · Due {r.due_date} · previous interval {r.interval_days} day(s)</small></div><select aria-label={"Recall quality for "+r.topic_label} className="pc-input" style={{maxWidth:190}} value={quality[r.exam_id+":"+r.topic_id]??3} onChange={e=>setQuality(p=>({...p,[r.exam_id+":"+r.topic_id]:Number(e.target.value)}))}><option value={0}>0 · No recall</option><option value={1}>1 · Very difficult</option><option value={2}>2 · Difficult</option><option value={3}>3 · Recalled with effort</option><option value={4}>4 · Good recall</option><option value={5}>5 · Easy recall</option></select><button className="pc-primary" disabled={busy} onClick={()=>act(()=>recordLearningRevision(r.exam_id,r.topic_id,quality[r.exam_id+":"+r.topic_id]??3),"Revision recorded")}>Record</button></div>):<div className="pc-empty">No revisions are due. New review dates are scheduled after scored practice or a revision rating.</div>}
 </section>
 <section className="pc-panel" style={{marginTop:16}}><div className="pc-settings-heading"><span className="pc-action-icon"><Sparkles size={19}/></span><div><h2>Weekly adaptive proposal</h2><p>Prioritises weak topics and due revisions. Nothing changes in your main planner until you accept.</p></div><button className="pc-primary" disabled={busy} onClick={()=>act(createLearningWeeklyProposal,"A new weekly proposal is ready")}>Generate proposal</button></div>
 {proposal?<><p>{proposal.summary}</p><p className="pc-stat-note">{proposal.week_start} – {proposal.week_end} · {proposal.status}</p>{proposal.items.map((x,i)=><article key={x.topic_id} style={{padding:"12px 0",borderTop:"1px solid var(--pc-line)"}}><div style={{display:"flex",justifyContent:"space-between",gap:12,flexWrap:"wrap"}}><b>{i+1}. {x.topic_label}</b><span className="pc-stat-note">{x.task_type.replaceAll("_"," ")} · {x.estimated_minutes} min</span></div><p className="pc-stat-note">{x.rationale}</p><p>{x.instruction}</p></article>)}{proposal.status==="pending"&&<div style={{display:"flex",gap:10,flexWrap:"wrap"}}><button className="pc-primary" disabled={busy} onClick={()=>act(()=>decideLearningWeeklyProposal(proposal.id,"accept"),"Proposal accepted; focus tasks created")}>Accept weekly focus</button><button className="pc-secondary" disabled={busy} onClick={()=>act(()=>decideLearningWeeklyProposal(proposal.id,"reject"),"Proposal rejected")}>Reject</button></div>}</>:<div className="pc-empty">Generate a proposal to see the next set of focused study actions.</div>}
 </section>
 <section className="pc-panel" style={{marginTop:16}}><div className="pc-settings-heading"><span className="pc-action-icon"><CheckCircle2 size={19}/></span><div><h2>Accepted focus tasks</h2><p>Track this week's adaptive work separately from your existing rolling plan.</p></div></div>
 {tasks.length?tasks.map(t=><div className="pc-session-row" key={t.id}><div style={{flex:1}}><b>{t.topic_label}</b><small>{t.exam_id} · {t.task_date||"Unscheduled"} · {t.task_type.replaceAll("_"," ")} · {t.estimated_minutes} min · {t.rationale}</small></div><select className="pc-input" style={{maxWidth:170}} value={t.status} disabled={busy} onChange={e=>act(()=>updateLearningFocusTask(t.id,e.target.value as "planned"|"in_progress"|"completed"|"skipped"),"Focus task updated")}><option value="planned">Planned</option><option value="in_progress">In progress</option><option value="completed">Completed</option><option value="skipped">Skipped</option></select></div>):<div className="pc-empty">No accepted adaptive focus tasks yet.</div>}
 </section>
 <p className="pc-stat-note" style={{marginTop:14}}>Study minutes and planner completion are supporting context only. Mastery requires scored question evidence. Review and weekly recommendations remain under your control.</p>
 </AppShell>
}
