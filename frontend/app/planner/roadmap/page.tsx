"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { CalendarDays, CheckCircle2, Clock3, ExternalLink, Loader2, Target } from "lucide-react";
import AppShell from "@/components/AppShell";
import { getCurrentUser, getPlannerRoadmap, type PlannerRoadmapExam, type User } from "@/lib/api";

export default function PlannerRoadmapPage() {
  const router=useRouter();
  const [user,setUser]=useState<User|null>(null);
  const [roadmaps,setRoadmaps]=useState<PlannerRoadmapExam[]>([]);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  useEffect(()=>{getCurrentUser().then(setUser).catch(()=>router.replace("/login"));},[router]);
  useEffect(()=>{
    if(!user)return;
    getPlannerRoadmap().then(r=>setRoadmaps(r.roadmaps)).catch(e=>setError(e instanceof Error?e.message:"Could not load roadmap")).finally(()=>setLoading(false));
  },[user]);
  if(!user)return <main className="auth-loading">Loading your roadmap…</main>;
  return <AppShell userName={user.display_name} title="Five-year roadmap">
    <div className="pc-page-heading"><div><div className="pc-kicker">LONG-RANGE PREPARATION</div><h1>Your examination roadmap</h1>
      <p>Year-by-year priorities for each target attempt, with near-term work refined as official notices and your performance data change.</p></div>
      <Link className="pc-secondary" href="/planner"><Target size={16}/> Edit exam targets</Link>
    </div>
    {error&&<div className="pc-alert">{error}</div>}
    {loading?<div className="auth-loading"><Loader2 className="spin"/> Building your roadmap…</div>
    :roadmaps.length===0?<section className="pc-panel pc-empty-state"><CalendarDays size={26}/><b>No target examination selected</b><p>Choose an examination and attempt year to create your five-year roadmap.</p><Link href="/planner" className="pc-primary">Set up exam planner</Link></section>
    :<div style={{display:"grid",gap:18}}>
      {roadmaps.map(roadmap=><section className="pc-panel" key={roadmap.exam_id}>
        <div className="pc-settings-heading"><span className="pc-action-icon"><Target size={19}/></span>
          <div><h2>{roadmap.short_name} · {roadmap.target_attempt_year}</h2><p>{roadmap.exam_name}</p></div>
          <span style={{marginLeft:"auto",fontSize:12,whiteSpace:"nowrap"}}>Target cycle</span>
        </div>
        <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(230px,1fr))",gap:12}}>
          {roadmap.years.map(year=><article key={year.year} style={{border:"1px solid var(--pc-border)",borderRadius:12,padding:14}}>
            <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",gap:8}}>
              <b style={{fontSize:20}}>{year.year}</b>
              <span style={{fontSize:11,padding:"4px 7px",borderRadius:20,background:"var(--pc-surface-muted)"}}>{year.label}</span>
            </div>
            <div style={{fontSize:11,opacity:.7,margin:"7px 0 12px"}}>{year.date_confidence==="official_dates_pending"?"Official dates pending":"Planning estimate"}</div>
            <div style={{display:"grid",gap:10}}>
              {year.quarter_goals.map(goal=><div key={goal.quarter} style={{display:"grid",gridTemplateColumns:"34px 1fr",gap:8,fontSize:13}}>
                <b>{goal.quarter}</b><span>{goal.goal}</span>
              </div>)}
            </div>
          </article>)}
        </div>
        <div style={{marginTop:14,fontSize:12,opacity:.75}}>{roadmap.notice}</div>
        {roadmap.official_events.length>0&&<div style={{marginTop:16}}>
          <b style={{fontSize:13}}>Approved official events</b>
          {roadmap.official_events.map((event,i)=><div key={i} style={{display:"flex",justifyContent:"space-between",gap:8,flexWrap:"wrap",fontSize:13,marginTop:8}}>
            <span>{event.title} · {event.application_deadline||event.exam_date||"Date not specified"}</span>
            <a href={event.notice_url} target="_blank" rel="noreferrer">Official source <ExternalLink size={12}/></a>
          </div>)}
        </div>}
      </section>)}
    </div>}
    <section className="pc-panel" style={{marginTop:18}}>
      <div className="pc-settings-heading"><span className="pc-action-icon"><Clock3 size={19}/></span>
        <div><h2>How the roadmap adapts</h2><p>The annual roadmap is the strategic layer; your daily planner is the execution layer.</p></div>
      </div>
      <ul style={{fontSize:13,lineHeight:1.8,margin:0,paddingLeft:20}}>
        <li>Official notification and calendar dates replace tentative timing once confirmed.</li>
        <li>Approved syllabus and PYQ changes update the grounded knowledge base; uncertain records remain in review.</li>
        <li>Study tasks adapt to your completed work, diagnostic results and mock performance.</li>
        <li>Application deadlines generate checklist and reminder events; the candidate remains responsible for final submission.</li>
      </ul>
    </section>
  </AppShell>;
}
