"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { BellRing, CalendarDays, CheckCircle2, ExternalLink, Loader2, RefreshCw, ShieldAlert, XCircle } from "lucide-react";
import AppShell from "@/components/AppShell";
import {
  getCurrentUser, getExamIntelligenceNotices, getExamIntelligenceSources, getExamIntelligenceAlerts,
  reviewExamIntelligenceNotice, type ExamIntelligenceNotice, type ExamDeadlineAlert,
  type ExamIntelligenceSource, type User,
} from "@/lib/api";

const examNames: Record<string,string> = {
  upsc_cse:"UPSC CSE", upsc_ifos:"UPSC IFoS",
  uppsc_pcs:"UPPSC PCS", uppsc_acf_rfo:"UPPSC ACF/RFO",
};

export default function ExamIntelligencePage() {
  const router = useRouter();
  const [user,setUser] = useState<User|null>(null);
  const [sources,setSources] = useState<ExamIntelligenceSource[]>([]);
  const [notices,setNotices] = useState<ExamIntelligenceNotice[]>([]);
  const [alerts,setAlerts] = useState<ExamDeadlineAlert[]>([]);
  const [exam,setExam] = useState("");
  const [loading,setLoading] = useState(true);
  const [busy,setBusy] = useState<number|null>(null);
  const [error,setError] = useState("");
  const [message,setMessage] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const [sourceResult,noticeResult,alertResult] = await Promise.all([
        getExamIntelligenceSources(),getExamIntelligenceNotices("pending_review",exam || undefined),
        getExamIntelligenceAlerts(),
      ]);
      setSources(sourceResult.items); setNotices(noticeResult.items);
      setAlerts(exam ? alertResult.items.filter(item=>item.exam_id===exam) : alertResult.items);
    } catch(e) { setError(e instanceof Error ? e.message : "Could not load official exam notices"); }
    finally { setLoading(false); }
  },[exam]);

  useEffect(() => { getCurrentUser().then(setUser).catch(() => router.replace("/login")); },[router]);
  useEffect(() => { if(user) void refresh(); },[user,refresh]);

  async function decide(item:ExamIntelligenceNotice,decision:"approved"|"rejected") {
    setBusy(item.id); setError(""); setMessage("");
    try {
      await reviewExamIntelligenceNotice(item.id,decision);
      setMessage(decision==="approved"
        ? "Notice approved. Its official dates and evidence have been added to the shared RAG index."
        : "Notice rejected. It will not be used by the study assistant.");
      await refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "Could not review this notice"); }
    finally { setBusy(null); }
  }

  if(!user) return <main className="auth-loading">Loading official exam intelligence…</main>;
  const dateLine = (label:string,value:string|null) => value ? <span key={label}><b>{label}:</b> {value}</span> : null;

  return <AppShell userName={user.display_name} title="Exam intelligence">
    <div className="pc-page-heading">
      <div><div className="pc-kicker">OFFICIAL NOTIFICATION MONITOR</div><h1>Exam intelligence</h1>
      <p>Monitor government calendars, notifications, application windows and syllabus changes for your target examinations.</p></div>
      <button className="pc-secondary" onClick={() => void refresh()} disabled={loading}><RefreshCw size={16}/> Refresh status</button>
    </div>

    <section className="pc-panel" style={{marginBottom:20}}>
      <div className="pc-settings-heading"><span className="pc-action-icon"><BellRing size={19}/></span>
        <div><h2>Official source monitoring</h2><p>UPSC and UPPSC official pages are checked by the background worker every 12 hours.</p></div>
      </div>
      <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(230px,1fr))",gap:10}}>
        {sources.map(source=><div key={source.source_key} style={{border:"1px solid var(--pc-border)",borderRadius:12,padding:13}}>
          <b>{source.name}</b>
          <div style={{fontSize:12,marginTop:6,opacity:.75}}>Status: {source.last_status.replace(/_/g," ")}</div>
          <div style={{fontSize:12,opacity:.75}}>Last checked: {source.last_checked_at ? new Date(source.last_checked_at).toLocaleString() : "Not checked yet"}</div>
          {source.last_change_at && <div style={{fontSize:12,opacity:.75}}>Last change: {new Date(source.last_change_at).toLocaleString()}</div>}
          {source.last_error && <div style={{fontSize:12,color:"var(--pc-danger)"}}>{source.last_error}</div>}
          <a href={source.source_url} target="_blank" rel="noreferrer" style={{display:"inline-flex",gap:5,alignItems:"center",fontSize:12,marginTop:8}}>Official page <ExternalLink size={12}/></a>
        </div>)}
      </div>
    </section>

    <section className="pc-panel" style={{marginBottom:20}}>
      <div className="pc-settings-heading"><span className="pc-action-icon"><CalendarDays size={19}/></span>
        <div><h2>Upcoming verified dates</h2><p>Only human-approved dates from official notices appear here. Deadline reminders are shown in-app; application submission remains your responsibility.</p></div>
      </div>
      {alerts.length===0 ? <p style={{fontSize:13,opacity:.7}}>No approved dates within the next 180 days for the selected exams.</p>
      : <div style={{display:"grid",gap:8}}>
        {alerts.map((alert,index)=><div key={alert.notice_id+"-"+alert.event_type+"-"+index} style={{display:"flex",justifyContent:"space-between",gap:12,alignItems:"center",flexWrap:"wrap",padding:"10px 0",borderBottom:"1px solid var(--pc-border)"}}>
          <div><b>{examNames[alert.exam_id] || alert.exam_id}</b><div style={{fontSize:13}}>{alert.title} · {alert.event_type.replace(/_/g," ")}</div>
            <a href={alert.notice_url} target="_blank" rel="noreferrer" style={{fontSize:12}}>Official notice <ExternalLink size={11}/></a>
          </div>
          <div style={{textAlign:"right"}}><b>{alert.event_date}</b><div style={{fontSize:12,color:alert.urgency==="urgent"?"var(--pc-danger)":"inherit"}}>{alert.days_remaining===0?"Today":alert.days_remaining+" days remaining"}</div></div>
        </div>)}
      </div>}
    </section>

    <section className="pc-panel">
      <div className="pc-settings-heading"><span className="pc-action-icon"><CalendarDays size={19}/></span>
        <div><h2>Detected examination events</h2><p>AI extracts dates and event details only from changed official pages. Every proposal requires review before it changes your roadmap or RAG knowledge.</p></div>
      </div>
      <div style={{display:"flex",gap:10,alignItems:"center",flexWrap:"wrap",marginBottom:16}}>
        <label htmlFor="exam-filter">Filter examination</label>
        <select id="exam-filter" value={exam} onChange={e=>setExam(e.target.value)} style={{minWidth:210,padding:9,borderRadius:8}}>
          <option value="">All target examinations</option>
          {Object.entries(examNames).map(([id,name])=><option key={id} value={id}>{name}</option>)}
        </select>
        <span style={{fontSize:13,opacity:.7}}>{notices.length} pending proposals</span>
      </div>
      {error && <div className="pc-alert">{error}</div>}
      {message && <div className="pc-alert">{message}</div>}
      {loading ? <div className="auth-loading"><Loader2 className="spin"/> Checking notice records…</div>
      : notices.length===0 ? <div className="pc-empty-state"><CheckCircle2 size={24}/><b>No pending notices</b><p>New dates and notices will appear here after the official-source monitor detects and parses a page change.</p></div>
      : <div style={{display:"grid",gap:12}}>
        {notices.map(item=>{
          let proposedTopics:{action:string;topic:string;description:string;evidence_excerpt:string}[]=[];
          try { proposedTopics=JSON.parse(item.proposed_topic_changes_json||"[]"); } catch { proposedTopics=[]; }
          return <article key={item.id} style={{border:"1px solid var(--pc-border)",borderRadius:12,padding:16}}>
          <div style={{display:"flex",justifyContent:"space-between",gap:12,flexWrap:"wrap"}}>
            <div><div className="pc-kicker">{examNames[item.exam_id] || item.exam_id} · {item.event_type.replace(/_/g," ")}</div>
              <h3 style={{margin:"6px 0"}}>{item.title}</h3>
            </div><span style={{fontSize:12,opacity:.75}}>AI confidence {(item.confidence*100).toFixed(0)}%</span>
          </div>
          <div style={{display:"flex",gap:12,flexWrap:"wrap",fontSize:13,margin:"10px 0"}}>
            {dateLine("Notification",item.notification_date)}
            {dateLine("Applications open",item.application_start_date)}
            {dateLine("Application deadline",item.application_deadline)}
            {dateLine("Fee deadline",item.fee_deadline)}
            {dateLine("Exam date",item.exam_date)}
          </div>
          <blockquote style={{margin:"10px 0",padding:"8px 12px",borderLeft:"3px solid var(--pc-border)",fontSize:13,opacity:.85}}>{item.evidence_excerpt}</blockquote>
          {item.syllabus_change===1 && <div style={{border:"1px solid var(--pc-border)",borderRadius:10,padding:12,marginBottom:12}}>
            <div style={{display:"flex",gap:6,alignItems:"center",fontSize:12,marginBottom:6}}><ShieldAlert size={14}/> Possible syllabus change — editorial confirmation required</div>
            {item.syllabus_change_summary && <p style={{fontSize:13,margin:"4px 0 8px"}}>{item.syllabus_change_summary}</p>}
            {proposedTopics.length>0 && <ul style={{fontSize:13,margin:"6px 0",paddingLeft:20}}>
              {proposedTopics.map((change,index)=><li key={index}><b>{change.action.toUpperCase()}:</b> {change.topic}{change.description ? " — "+change.description : ""}<div style={{fontSize:11,opacity:.7}}>Evidence: {change.evidence_excerpt}</div></li>)}
            </ul>}
            <div style={{fontSize:11,opacity:.7}}>These are AI-generated change proposals, not yet edits to the official syllabus catalogue.</div>
          </div>}
          <div style={{display:"flex",gap:8,flexWrap:"wrap",alignItems:"center"}}>
            <a href={item.notice_url} target="_blank" rel="noreferrer" style={{display:"inline-flex",gap:5,alignItems:"center",fontSize:13,marginRight:"auto"}}>Open official notice <ExternalLink size={13}/></a>
            <button className="pc-primary" disabled={busy===item.id} onClick={()=>void decide(item,"approved")}><CheckCircle2 size={15}/> Approve</button>
            <button className="pc-secondary" disabled={busy===item.id} onClick={()=>void decide(item,"rejected")}><XCircle size={15}/> Reject</button>
          </div>
        </article>})}
      </div>}
    </section>
  </AppShell>;
}
