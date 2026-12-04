"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight, BookOpen, BrainCircuit, CalendarDays, ClipboardCheck, FileText,
  GraduationCap, Newspaper, Sparkles, Target, Timer, TrendingUp
} from "lucide-react";
import AppShell from "@/components/AppShell";
import { getCurrentUser, getDashboard, DashboardData, User } from "@/lib/api";

const mins=(n:number)=>{const h=Math.floor(n/60),m=n%60;return h?(m?h+"h "+m+"m":h+"h"):m+"m"};

const modules=[
  {icon:CalendarDays,title:"Exam planner",description:"Set exam targets, attempt years and study availability",href:"/planner",group:"PLAN"},
  {icon:Target,title:"Daily study plan",description:"Generate and complete your rolling study schedule",href:"/planner/daily",group:"PLAN"},
  {icon:BookOpen,title:"Syllabus library",description:"Explore source-linked stage and paper outlines",href:"/syllabus",group:"LEARN"},
  {icon:BookOpen,title:"Study materials",description:"148 topic-wise learning paths linked to official resources",href:"/study-materials",group:"LEARN"},
  {icon:FileText,title:"Official PYQ library",description:"Discover papers and automatically classify metadata",href:"/pyq-library",group:"PRACTISE"},
  {icon:ClipboardCheck,title:"Question review",description:"Review extracted questions and their suggested topics",href:"/pyq-review",group:"PRACTISE"},
  {icon:GraduationCap,title:"Mock assessments",description:"Build and attempt tests from approved question records",href:"/assessments",group:"PRACTISE"},
  {icon:Newspaper,title:"Current affairs",description:"Review official-source updates and GS editions",href:"/current-affairs",group:"INSIGHTS"},
  {icon:BrainCircuit,title:"Adaptive learning",description:"Review revision priorities and learning focus",href:"/learning",group:"INSIGHTS"},
  {icon:TrendingUp,title:"PYQ intelligence",description:"Explore question trends and performance patterns",href:"/intelligence",group:"INSIGHTS"},
  {icon:Sparkles,title:"AI diagnostics",description:"Analyse recorded study patterns and next steps",href:"/diagnostics",group:"INSIGHTS"},
];

export default function Home(){
  const router=useRouter();
  const[user,setUser]=useState<User|null>(null);
  const[data,setData]=useState<DashboardData|null>(null);
  const[error,setError]=useState("");
  const[loading,setLoading]=useState(true);
  useEffect(()=>{getCurrentUser().then(setUser).catch(()=>router.replace("/login"))},[router]);
  useEffect(()=>{if(user)getDashboard().then(setData).catch(e=>setError(e.message)).finally(()=>setLoading(false))},[user]);
  if(!user)return <main className="auth-loading">Loading your workspace…</main>;
  return <AppShell userName={user.display_name} title="Overview">
    <div className="pc-page-heading">
      <div><div className="pc-kicker">YOUR PREPARATION, IN FOCUS</div><h1>Welcome back, {user.display_name.split(" ")[0]}.</h1><p>Your study record, syllabus, PYQs and practice tools in one workspace.</p></div>
      <Link className="pc-primary" href="/study-log"><Timer size={16}/> Log study session</Link>
    </div>
    {error&&<div className="pc-alert">{error}</div>}
    <div className="pc-grid">
      {[
        ["STUDY TIME TODAY",loading?"—":mins(data?.today.studied_minutes||0),"Recorded sessions for today"],
        ["THIS WEEK",loading?"—":mins(data?.this_week.studied_minutes||0),"Time recorded in the current week"],
        ["SESSIONS RECORDED",loading?"—":String(data?.total_sessions||0),"Your private study history"]
      ].map(([label,value,note])=><article className="pc-panel" key={label}><div className="pc-stat-label">{label}</div><div className="pc-stat-value">{value}</div><div className="pc-stat-note">{note}</div></article>)}
    </div>

    <div className="pc-section-head" style={{marginTop:24}}><div><div className="pc-kicker">YOUR STUDY WORKSPACE</div><h2 className="pc-section-title">Preparation modules</h2></div><span className="pc-count">{modules.length} modules</span></div>
    <div className="pc-grid">
      {modules.map(item=>{const Icon=item.icon;return <Link href={item.href} className="pc-action-card" key={item.href}>
        <span className="pc-action-icon"><Icon size={19}/></span>
        <span><small style={{display:"block",fontSize:10,letterSpacing:".08em",fontWeight:700,marginBottom:4}}>{item.group}</small><b>{item.title}</b><small>{item.description}</small></span>
        <ArrowRight size={16}/>
      </Link>})}
    </div>

    <div className="pc-section-head" style={{marginTop:24}}><div><div className="pc-kicker">RECENT ACTIVITY</div><h2 className="pc-section-title">Your study record</h2></div><Link href="/study-log" className="pc-secondary">Open study log <ArrowRight size={14}/></Link></div>
    <section className="pc-panel">
      {loading?<div className="pc-empty">Loading your recorded activity…</div>:
        data?.recent_sessions.length?data.recent_sessions.map(s=><div className="pc-session-row" key={s.id}><span className="pc-action-icon"><BookOpen size={17}/></span><div><b>{s.topic}</b><small>{s.subject} · {s.studied_on}</small></div><strong>{mins(s.duration_minutes)}</strong></div>):
        <div className="pc-empty"><BookOpen size={24}/><h3>No study sessions recorded yet</h3><p>Your dashboard will build a study history as you log sessions. Add your first session to start tracking time and unlock evidence-based diagnostics.</p><Link className="pc-primary" href="/study-log"><Timer size={15}/> Record first session</Link></div>}
    </section>
  </AppShell>;
}
