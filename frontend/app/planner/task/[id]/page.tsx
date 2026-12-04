"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import AppShell from "@/components/AppShell";
import { ArrowLeft, BookOpen, CheckCircle2, ExternalLink, Loader2, Send } from "lucide-react";
import { getCurrentUser, getPlannerTaskStudyPack, submitPlannerTaskPracticeTest, StudyPack } from "@/lib/api";

export default function PlannerTaskStudyPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const taskId = Number(params.id);
  const [userName,setUserName] = useState("Your account");
  const [pack,setPack] = useState<StudyPack|null>(null);
  const [answers,setAnswers] = useState<Record<string,number>>({});
  const [result,setResult] = useState<any>(null);
  const [loading,setLoading] = useState(true);
  const [saving,setSaving] = useState(false);
  const [error,setError] = useState("");

  useEffect(()=> {
    if (!Number.isInteger(taskId) || taskId <= 0) { router.replace("/planner/daily"); return; }
    Promise.all([getCurrentUser(),getPlannerTaskStudyPack(taskId)]).then(([user,data])=>{
      setUserName(user.display_name); setPack(data);
    }).catch(e=>{
      if(e instanceof Error && e.message==="Authentication required") router.replace("/login");
      else setError(e instanceof Error?e.message:"Could not load this study pack");
    }).finally(()=>setLoading(false));
  },[taskId,router]);

  const answered = useMemo(()=>Object.keys(answers).length,[answers]);
  async function submit() {
    if(!pack) return;
    setSaving(true);setError("");
    try { setResult(await submitPlannerTaskPracticeTest(taskId,answers)); }
    catch(e){setError(e instanceof Error?e.message:"Could not submit practice test");}
    finally{setSaving(false);}
  }

  if(loading) return <main className="planner-loading"><Loader2 className="spin" size={22}/> Loading study pack…</main>;
  return <AppShell userName={userName} title="Study resources and practice">
    <main className="daily-plan-content">
      <Link href="/planner/daily" className="daily-back"><ArrowLeft size={16}/> Back to daily plan</Link>
      {error && <div className="planner-error" role="alert">{error}</div>}
      {pack && <>
        <div className="daily-plan-intro"><div><div className="planner-kicker"><BookOpen size={13}/> TASK STUDY PACK</div><h1>{pack.topic}</h1><p>{pack.subject} · {pack.exam_context.join(" · ")}</p></div></div>
        <section className="pc-panel" style={{marginBottom:18}}>
          <h2>Study resources</h2><p>{pack.study_guidance}</p>
          <div style={{display:"grid",gap:12,marginTop:12}}>
            {pack.study_resources.map((r,i)=><article key={i} style={{borderTop:"1px solid var(--pc-line)",paddingTop:10}}>
              <b>{r.title}</b><p className="pc-stat-note">{r.kind.replaceAll("_"," ")} · {r.free?"Free access":"Access terms vary"}</p>
              <a className="pc-inline-link" href={r.url} target="_blank" rel="noreferrer">Open resource <ExternalLink size={13}/></a>
            </article>)}
          </div>
          <p className="pc-stat-note" style={{marginTop:12}}>{pack.resource_notice}</p>
        </section>
        <section className="pc-panel">
          <div className="pc-settings-heading"><span className="pc-action-icon"><CheckCircle2 size={18}/></span><div><h2>{pack.practice_test.title}</h2><p>{pack.practice_test.question_count} questions · {pack.practice_test.time_limit_minutes} minutes · {pack.practice_test.question_origin}</p></div></div>
          {pack.practice_test.questions.map((q,i)=><article key={q.id} style={{borderTop:"1px solid var(--pc-line)",padding:"14px 0"}}>
            <b>{i+1}. {q.prompt}</b>
            <div style={{display:"grid",gap:8,marginTop:10}}>
              {q.options.map((option,j)=><label key={j} style={{display:"flex",gap:9,alignItems:"center",cursor:result?"default":"pointer"}}>
                <input type="radio" name={q.id} checked={answers[q.id]===j} disabled={!!result} onChange={()=>setAnswers(prev=>({...prev,[q.id]:j}))}/>{option}
              </label>)}
            </div>
            {result && <div className="daily-plan-notice" style={{marginTop:10}}>{result.results.find((x:any)=>x.question_id===q.id)?.correct?"Correct":"Review"} — {result.results.find((x:any)=>x.question_id===q.id)?.explanation}</div>}
          </article>)}
          {!result ? <button className="planner-primary" disabled={saving||answered===0} onClick={submit}>{saving?<Loader2 className="spin" size={15}/>:<Send size={15}/>} Submit answers ({answered}/{pack.practice_test.question_count})</button> :
            <div className="daily-plan-notice"><CheckCircle2 size={16}/> Score: {result.correct}/{result.total} ({result.percentage}%). Your attempt has been saved.</div>}
        </section>
      </>}
    </main>
  </AppShell>;
}
