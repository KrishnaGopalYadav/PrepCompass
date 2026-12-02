"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { BookOpen, BrainCircuit, FileSearch, RefreshCw, Send, ShieldCheck, Sparkles } from "lucide-react";
import AppShell from "@/components/AppShell";
import {
  askKnowledge, getCurrentUser, getKnowledgeStatus, rebuildKnowledgeIndex,
  getKnowledgeSemanticStatus, buildKnowledgeSemanticIndex,
  type KnowledgeAskResult, type KnowledgeStatus, type KnowledgeSemanticStatus, type User,
} from "@/lib/api";

const exams = [
  { value: "", label: "All exam sources" },
  { value: "upsc_cse", label: "UPSC Civil Services" },
  { value: "upsc_ifos", label: "UPSC Forest Service" },
  { value: "uppsc_pcs", label: "UPPSC PCS" },
  { value: "uppsc_acf_rfo", label: "UPPSC ACF / RFO" },
];
const stages = [
  { value: "", label: "All stages" },
  { value: "preliminary", label: "Preliminary" },
  { value: "mains", label: "Mains" },
  { value: "interview", label: "Interview" },
];

export default function StudyAssistantPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [index, setIndex] = useState<KnowledgeStatus | null>(null);
  const [semantic, setSemantic] = useState<KnowledgeSemanticStatus | null>(null);
  const [question, setQuestion] = useState("");
  const [exam, setExam] = useState("");
  const [stage, setStage] = useState("");
  const [result, setResult] = useState<KnowledgeAskResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [indexing, setIndexing] = useState(false);
  const [semanticIndexing, setSemanticIndexing] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  async function refreshStatus() {
    const [status, semanticStatus] = await Promise.all([getKnowledgeStatus(), getKnowledgeSemanticStatus()]);
    setIndex(status);
    setSemantic(semanticStatus);
  }

  useEffect(() => {
    getCurrentUser().then(async account => {
      setUser(account);
      try { await refreshStatus(); } catch (e) { setError(e instanceof Error ? e.message : "Could not load knowledge index status."); }
    }).catch(() => router.replace("/login"));
  }, [router]);

  async function buildIndex() {
    setIndexing(true); setError("");
    try {
      await rebuildKnowledgeIndex();
      await refreshStatus();
      setResult(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Knowledge indexing failed.");
    } finally { setIndexing(false); }
  }

  async function buildSemanticIndex() {
    setSemanticIndexing(true); setError(""); setNotice("");
    try {
      const result = await buildKnowledgeSemanticIndex(32);
      await refreshStatus();
      setNotice(result.remaining > 0
        ? `Indexed ${result.embedded_now} chunks. ${result.remaining} remain; run again to continue.`
        : `Semantic index complete: ${result.semantic_embedded_chunks} chunks using ${result.model}.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Local semantic indexing failed. Check Ollama and the embedding model.");
    } finally { setSemanticIndexing(false); }
  }

  async function ask() {
    if (question.trim().length < 5) { setError("Enter a question of at least five characters."); return; }
    setBusy(true); setError(""); setResult(null);
    try {
      const response = await askKnowledge({ question: question.trim(), exam_id: exam || undefined, stage: stage || undefined, limit: 6 });
      setResult(response);
    } catch (e) {
      setError(e instanceof Error ? e.message : "The study assistant could not answer this question.");
    } finally { setBusy(false); }
  }

  if (!user) return <main className="auth-loading">Loading your study assistant…</main>;

  const indexedAt = index?.indexed_at ? new Date(index.indexed_at).toLocaleString() : "Not indexed yet";

  return (
    <AppShell userName={user.display_name} title="Study assistant">
      <div className="pc-page-heading">
        <div>
          <div className="pc-kicker">STAGE 3 · GROUNDED KNOWLEDGE</div>
          <h1>Study assistant</h1>
          <p>Ask exam-focused questions against your indexed syllabus, approved PYQs and permitted study documents.</p>
        </div>
      </div>

      <div className="pc-grid" style={{ gridTemplateColumns: "minmax(0,1.4fr) minmax(260px,.8fr)", alignItems: "start" }}>
        <section className="pc-panel">
          <div className="pc-settings-heading">
            <span className="pc-action-icon"><BrainCircuit size={19} /></span>
            <div><h2>Ask your study sources</h2><p>Answers are constrained to retrieved PrepCompass evidence.</p></div>
          </div>
          <label className="pc-field-label" htmlFor="rag-question">Your question</label>
          <textarea id="rag-question" value={question} onChange={e => setQuestion(e.target.value)}
            placeholder="e.g. Explain the constitutional safeguards for fundamental rights and their limitations…"
            rows={5} maxLength={3000} style={{ width: "100%", resize: "vertical", padding: 13, border: "1px solid var(--pc-line)", borderRadius: 10, background: "var(--pc-surface)", color: "var(--pc-ink)", font: "inherit", lineHeight: 1.6 }} />
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginTop: 12 }}>
            <label className="pc-field-label">Exam scope
              <select value={exam} onChange={e => setExam(e.target.value)} style={{ display: "block", width: "100%", marginTop: 6, padding: 10, borderRadius: 8, border: "1px solid var(--pc-line)", background: "var(--pc-surface)", color: "var(--pc-text)" }}>
                {exams.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </label>
            <label className="pc-field-label">Stage
              <select value={stage} onChange={e => setStage(e.target.value)} style={{ display: "block", width: "100%", marginTop: 6, padding: 10, borderRadius: 8, border: "1px solid var(--pc-line)", background: "var(--pc-surface)", color: "var(--pc-text)" }}>
                {stages.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </label>
          </div>
          <div style={{ display: "flex", gap: 9, marginTop: 16, flexWrap: "wrap" }}>
            <button type="button" className="pc-primary" disabled={busy || !index?.indexed || question.trim().length < 5} onClick={ask}>
              {busy ? <RefreshCw size={15} className="pc-spin" /> : <Send size={15} />} {busy ? "Searching sources…" : "Ask with citations"}
            </button>
            <span className="pc-stat-note" style={{ alignSelf: "center" }}>{question.length}/3000</span>
          </div>
          {!index?.indexed && <div className="pc-alert" style={{ marginTop: 14 }}>Build your knowledge index first. It will include curated syllabus records and approved questions already in PrepCompass.</div>}
        </section>

        <section className="pc-panel">
          <div className="pc-settings-heading">
            <span className="pc-action-icon"><FileSearch size={19} /></span>
            <div><h2>Knowledge index</h2><p>Searchable, provenance-aware study material.</p></div>
          </div>
          <div className="pc-stat-label">INDEXED CHUNKS</div>
          <div className="pc-stat-value">{index?.indexed ? index.chunk_count.toLocaleString() : "—"}</div>
          <div className="pc-stat-note">Last built: {indexedAt}</div>
          <div style={{ display: "grid", gap: 9, margin: "16px 0" }}>
            {[
              ["Syllabus", index?.source_counts?.syllabus || 0],
              ["Approved PYQs", index?.source_counts?.approved_pyq || 0],
              ["Permitted PDF pages", index?.source_counts?.document_pages || 0],
            ].map(([label, count]) => <div key={String(label)} style={{ display: "flex", justifyContent: "space-between", borderBottom: "1px solid var(--pc-line)", paddingBottom: 8 }}><span className="pc-stat-note">{label}</span><b>{Number(count).toLocaleString()}</b></div>)}
          </div>
          <button type="button" className="pc-secondary" disabled={indexing} onClick={buildIndex} style={{ width: "100%", justifyContent: "center" }}>
            {indexing ? <RefreshCw size={15} className="pc-spin" /> : <RefreshCw size={15} />}
            {indexing ? "Building index…" : "Build / refresh index"}
          </button>
          <p className="pc-stat-note" style={{ marginTop: 10 }}>Refresh after approving PYQs or adding permitted PDFs. Private uploads remain visible only to their owner.</p>
          <div style={{ borderTop: "1px solid var(--pc-line)", marginTop: 16, paddingTop: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 10, alignItems: "center" }}>
              <b>Local semantic index</b><span className="pc-status-pill">{semantic?.coverage_percent ?? 0}%</span>
            </div>
            <div className="pc-stat-note" style={{ margin: "6px 0 10px" }}>
              {semantic?.semantic_embedded_chunks ?? 0} / {semantic?.accessible_chunks ?? index?.chunk_count ?? 0} chunks · {semantic?.model || "nomic-embed-text"}
            </div>
            <button type="button" className="pc-secondary" disabled={!index?.indexed || semanticIndexing} onClick={buildSemanticIndex} style={{ width: "100%", justifyContent: "center" }}>
              {semanticIndexing ? <RefreshCw size={15} className="pc-spin" /> : <BrainCircuit size={15} />}
              {semanticIndexing ? "Embedding locally…" : semantic?.enabled ? "Continue / refresh semantic index" : "Build local semantic index"}
            </button>
            <p className="pc-stat-note" style={{ marginTop: 8 }}>Optional. Requires local Ollama and `ollama pull nomic-embed-text`. Lexical search remains available if Ollama is offline.</p>
          </div>
        </section>
      </div>

      {error && <div className="pc-alert" style={{ marginTop: 16 }}>{error}</div>}
      {notice && <div className="pc-alert" style={{ marginTop: 16 }}>{notice}</div>}

      {result && <section className="pc-panel" style={{ marginTop: 18 }}>
        <div className="pc-settings-heading">
          <span className="pc-action-icon"><Sparkles size={19} /></span>
          <div><h2>Study response</h2><p>{result.answer_mode === "grounded_generation" ? `Grounded by ${result.provider} · ${result.model}` : result.answer_mode === "source_extracts" ? "Source extracts only · AI synthesis unavailable" : "Evidence check"}</p></div>
          <span className="pc-status-pill">{result.status.replaceAll("_", " ")}</span>
        </div>
        <div style={{ whiteSpace: "pre-wrap", lineHeight: 1.8, fontSize: 14, margin: "16px 0" }}>{result.answer}</div>
        {result.citations.length > 0 && <>
          <div className="pc-kicker" style={{ margin: "20px 0 10px" }}>RETRIEVED EVIDENCE · {result.citations.length} SOURCES</div>
          <div style={{ display: "grid", gap: 10 }}>
            {result.citations.map(citation => <article key={citation.chunk_id} style={{ border: "1px solid var(--pc-line)", borderRadius: 10, padding: 13, background: "var(--pc-surface-soft)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
                <b>{citation.title}</b><span className="pc-stat-note">Relevance {Math.round(citation.relevance * 100)}%</span>
              </div>
              <div className="pc-stat-note" style={{ marginTop: 4 }}>{citation.source} · {citation.locator || citation.source_type}{citation.cycle_year ? ` · ${citation.cycle_year}` : ""}</div>
              <p style={{ whiteSpace: "pre-wrap", lineHeight: 1.65, margin: "10px 0", color: "var(--pc-text-soft)" }}>{citation.excerpt}</p>
              {citation.url && <a href={citation.url} target="_blank" rel="noreferrer" className="pc-inline-link">Open source record ↗</a>}
            </article>)}
          </div>
        </>}
        {result.notice && <p className="pc-stat-note" style={{ marginTop: 14 }}><ShieldCheck size={14} style={{ display: "inline", verticalAlign: "middle" }} /> {result.notice}</p>}
      </section>}

      <section className="pc-panel" style={{ marginTop: 18 }}>
        <div className="pc-settings-heading"><span className="pc-action-icon"><BookOpen size={19} /></span><div><h2>What the first release can use</h2><p>Knowledge is deliberately limited to material with traceable provenance.</p></div></div>
        <div className="pc-grid" style={{ gridTemplateColumns: "repeat(auto-fit,minmax(190px,1fr))" }}>
          <div><b>Curated syllabus</b><p className="pc-stat-note">Syllabus nodes and their issuing-source metadata.</p></div>
          <div><b>Reviewed PYQs</b><p className="pc-stat-note">Only human-approved questions, never unreviewed extraction candidates.</p></div>
          <div><b>Permitted PDFs</b><p className="pc-stat-note">Private uploads for their owner; shared records only when licensed or public domain.</p></div>
        </div>
        <p className="pc-stat-note">This initial release uses SQLite full-text lexical retrieval, not vector embeddings. It does not crawl the web or automatically ingest coaching magazines. If the free AI provider is unavailable, the assistant shows source extracts rather than inventing an answer.</p>
      </section>
    </AppShell>
  );
}
