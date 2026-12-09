const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export type User = { id: number; email: string; display_name: string };
export type StudySession = {
  id: number; subject: string; topic: string; duration_minutes: number; studied_on: string; notes: string;
};
export type DashboardData = {
  today: { date: string; studied_minutes: number; goal_minutes: number };
  this_week: { studied_minutes: number; goal_minutes: number };
  total_sessions: number;
  recent_sessions: StudySession[];
};

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const response = await fetch(`${API_BASE}${path}`, {
    ...init, headers, credentials: "include", cache: "no-store",
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail || "Request failed");
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}

export const getCurrentUser = () => request<User>("/api/auth/me");
export const registerAccount = (payload: { email: string; display_name: string; password: string }) =>
  request<User>("/api/auth/register", { method: "POST", body: JSON.stringify(payload) });
export const loginAccount = (payload: { email: string; password: string }) =>
  request<User>("/api/auth/login", { method: "POST", body: JSON.stringify(payload) });
export const logoutAccount = () => request<{ status: string }>("/api/auth/logout", { method: "POST" });
export const googleSignInUrl = `${API_BASE}/api/auth/google/start`;
export const getGoogleOAuthConfig = () => request<{ enabled: boolean }>("/api/auth/google/config");

export const getDashboard = () => request<DashboardData>("/api/dashboard");
export const saveStudySession = (payload: {
  subject: string; topic: string; duration_minutes: number; studied_on: string; notes: string;
}) => request<StudySession>("/api/study-sessions", { method: "POST", body: JSON.stringify(payload) });

 
export type ExamOption = {
  exam_id: string; name: string; short_name: string; conducting_body: string;
  description: string; syllabus_status: string;
};
export type PlannerTarget = { exam_id: string; attempt_year: number; priority: number };
export type PlannerProfile = {
  preparation_start_date: string; medium: string; daily_hours: number;
  current_level: "beginner" | "intermediate" | "advanced";
  selected_days: number[]; rest_day: string;
};
export type PlannerOverview = {
  configured: boolean; profile: (PlannerProfile & { selected_days: number[] }) | null;
  exam_targets: (PlannerTarget & { name: string; short_name: string; syllabus_status: string })[];
};
export const getExamCatalog = () => request<ExamOption[]>("/api/planner/catalog");
export const getPlannerSetup = () => request<{ profile: PlannerProfile | null; exam_targets: PlannerTarget[] }>("/api/planner/setup");
export const savePlannerSetup = (payload: PlannerProfile & { exam_targets: PlannerTarget[] }) =>
  request<{ status: string; exam_count: number; message: string }>("/api/planner/setup", { method: "POST", body: JSON.stringify(payload) });
export const getPlannerOverview = () => request<PlannerOverview>("/api/planner/overview");

export type GeneratedPlanTask = {
  id: number; task_date: string; sequence: number; subject: string; topic_id: string;
  topic: string; task_type: string; instruction: string; estimated_minutes: number;
  exam_ids: string[]; syllabus_status: string; status: string; actual_minutes: number; notes: string;
};
export type GeneratedPlan = {
  id: number; version: number; start_date: string; end_date: string; status: string;
  assumptions: { notice: string; syllabus_status: string; [key: string]: unknown };
};
export type GeneratedPlanResponse = {
  configured: boolean; has_setup: boolean; plan: GeneratedPlan | null; tasks: GeneratedPlanTask[];
};
export const generateStudyPlan = (horizon_days = 28) =>
  request<{ plan_id: number; version: number; start_date: string; end_date: string;
    scheduled_days: number; task_count: number; planned_minutes: number;
    assumptions: GeneratedPlan["assumptions"] }>(
      "/api/planner/generate", { method: "POST", body: JSON.stringify({ horizon_days }) }
    );
export const getGeneratedPlan = () => request<GeneratedPlanResponse>("/api/planner/plan");

export type StudyPack = {
  topic:string; subject:string; exam_context:string[];
  study_resources:{title:string;url:string;kind:string;free:boolean}[];
  practice_test:{title:string;question_count:number;time_limit_minutes:number;question_origin:string;
    questions:{id:string;prompt:string;options:string[]}[]};
  study_guidance:string;resource_notice:string;
};
export const getPlannerTaskStudyPack = (taskId:number) =>
  request<StudyPack>(`/api/planner/tasks/${taskId}/study-pack`);
export const submitPlannerTaskPracticeTest = (taskId:number,answers:Record<string,number>) =>
  request<{attempt_id:number;total:number;correct:number;incorrect:number;percentage:number;
    results:{question_id:string;correct:boolean;correct_option:number;explanation:string}[]}>(
      `/api/planner/tasks/${taskId}/practice-test`,{method:"POST",body:JSON.stringify({answers})}
    );

export const updatePlanTask = (taskId: number, payload: {
  status: "planned" | "in_progress" | "completed" | "partial" | "skipped";
  actual_minutes: number; notes: string;
}) => request<{ id: number; status: string; actual_minutes: number }>(
  `/api/planner/tasks/${taskId}`, { method: "PATCH", body: JSON.stringify(payload) }
);

export type SyllabusNode = {
  node_id: string; exam_id: string; exam_name: string; parent_node_id: string | null;
  stage: "preliminary" | "mains" | "interview"; paper_code: string; title: string;
  description: string; sort_order: number; node_type: string; source_locator: string; taxonomy_topic_id: string;
  source_id: string; cycle_year: number; source_title: string; issuing_body: string;
  document_url: string; landing_url: string; publication_date: string;
  verification_status: string; source_notes: string;
  resources: { node_id: string; topic_id: string; relevance: "low" | "medium" | "high";
    rationale: string; source_id: string; title: string; source_type: string;
    canonical_url: string; landing_url: string; authority_level: string }[];
};
export type SyllabusCatalogResponse = {
  items: SyllabusNode[];
  crosswalks: { source_node_id: string; target_node_id: string; relation: string; rationale: string }[];
  catalogue_status: string; notice: string;
};
export const getSyllabusCatalog = (params: { exam_id?: string; cycle_year?: number; stage?: string } = {}) => {
  const query = new URLSearchParams();
  if (params.exam_id) query.set("exam_id", params.exam_id);
  if (params.cycle_year) query.set("cycle_year", String(params.cycle_year));
  if (params.stage) query.set("stage", params.stage);
  return request<SyllabusCatalogResponse>(`/api/syllabus/catalog?${query.toString()}`);
};
export type SyllabusCoverageResponse = {
  target_year: number; overall_status: string; notice: string;
  exams: Record<string, {
    exam_name: string; target_year: number; target_cycle_source_available: boolean;
    target_cycle_status: string; catalogue_status: string; source_count: number;
    node_count: number; paper_count: number; topic_node_count: number; subtopic_node_count: number; taxonomy_linked_node_count: number;
    cycles: { cycle_year: number; source_id: string; source_title: string; source_kind: string;
      verification_status: string; document_url: string; landing_url: string;
      node_count: number; paper_count: number; topic_node_count: number; subtopic_node_count: number; taxonomy_linked_node_count: number;
      optional_node_count: number; notes: string }[];
    papers: { source_id: string; cycle_year: number; stage: string; paper_code: string;
      source_verification_status: string; node_count: number; topic_node_count: number; subtopic_node_count: number; titles: string[] }[];
    limitations: string[];
  }>;
};
export const getSyllabusCoverage = (targetYear = 2028) =>
  request<SyllabusCoverageResponse>(`/api/syllabus/coverage?target_year=${targetYear}`);

export type SyllabusContentCoverageResponse = {
  target_year:number; total_nodes:number; returned_nodes:number; truncated:boolean;
  cross_exam_crosswalk_count:number; notice:string;
  classification_queue:{unmapped_or_low_confidence_source_documents:number};
  exam_summaries:Record<string,{
    exam_name:string;syllabus_nodes:number;learning_units:number;taxonomy_mapped_units:number;
    units_with_source_mappings:number;units_with_discovered_documents:number;
    units_with_extracted_documents:number;units_with_indexed_evidence:number;
    units_with_generated_material:number;units_with_mapped_pyqs:number;gaps:Record<string,number>;
  }>;
  items:{node_id:string;title:string;stage:string;paper_code:string;coverage_status:string;
    acquisition_priority:number;mapped_source_count:number;discovered_source_documents:number;
    extracted_source_documents:number;rights_eligible_documents:number;indexed_evidence_chunks:number;
    generated_learning_material:boolean;mapped_pyq_question_count:number}[];
  semantics:{link_is_not_content:boolean;rights_restricted_text_counts_as_reference_only:boolean;
    historical_cycle_is_not_promoted_to_target_year:boolean;coverage_percentages_are_not_claimed:boolean};
};
export const getSyllabusContentCoverage = (targetYear=2028,examId?:string,limit=2000) => {
  const query=new URLSearchParams({target_year:String(targetYear),limit:String(limit)});
  if(examId)query.set("exam_id",examId);
  return request<SyllabusContentCoverageResponse>(`/api/syllabus/content-coverage?${query.toString()}`);
};
export type SyllabusSourceUpdate = {
  id:number;source_id:string;exam_id:string;cycle_year:number;source_title:string;
  document_url:string;verification_status:string;checked_at:string;check_status:string;
  http_status:number|null;change_detected:boolean;current_fingerprint:string|null;
  etag:string|null;last_modified:string|null;
  content_length:string|null;error:string;
};
export const getSyllabusSourceUpdates = (limit=100) =>
  request<{items:SyllabusSourceUpdate[]}>(`/api/syllabus/source-updates?limit=${limit}`);

export type OptionalSubjectResponse = {
  exam_id: string; required_count: number; options: { subject_code: string; subject_name: string }[];
  selected: string[]; prohibited_combinations: { subject_a: string; subject_b: string; reason: string }[];
};
export const getOptionalSubjects = (examId: string) =>
  request<OptionalSubjectResponse>(`/api/syllabus/optional-subjects?exam_id=${encodeURIComponent(examId)}`);
export type ExamPaperCoverageReport = {
  paper_coverage: {
    exam_id:string;exam_name:string;cycle_expectation:string;start_year:number;end_year:number;
    registered_cycles:number;registered_papers:number;verified_papers:number;answer_keys_available:number;not_registered_cycles:number;
    cycles:{cycle_year:number;expected_cycle:boolean;registered_papers:number;verified_papers:number;answer_keys_available:number;status:string;
      papers:{stage:string;paper_code:string;title:string;verification_status:string;answer_key_status:string;answer_key_available:boolean}[]}[];
  }[];
  notice:string;
};
export const getExamReferenceCatalog = (startYear= new Date().getFullYear()-4, endYear=new Date().getFullYear()) =>
  request<ExamPaperCoverageReport>(`/api/exams/references?start_year=${startYear}&end_year=${endYear}`);

export const saveOptionalSubjects = (examId: string, subjects: string[]) =>
  request<{ status: string; exam_id: string; subjects: string[] }>("/api/syllabus/optional-subjects", {
    method: "PUT", body: JSON.stringify({ exam_id: examId, subjects }),
  });

export type ResourceSource = { source_id: string; title: string; source_type: string; canonical_url: string; landing_url: string; authority_level: string; description: string };
export type ResourceDocument = { id:number;source_id:string;source_title?:string;exam_id:string;cycle_year:number;stage:string;paper_code:string;title:string;language:string;document_url:string;publisher:string;rights_status:string;verification_status:string;extraction_status?:string;page_count?:number|null;file_size?:number|null };
export type PyqQuestion = { id:number;document_id:number;question_number:string;question_text:string;options:string[];question_type:string;marks?:number|null;negative_marks?:number|null;difficulty_level?:string;answer_status:string;topic_ids:string[];tagging_status:string;review_status:string;reviewer_note:string;record_origin:string;page_number?:number|null;extraction_confidence?:number|null;subject?:string;classification_confidence?:number|null;classification_status?:string;classification_context?:{exam_id?:string|null;cycle_year?:number|null;stage?:string|null;paper_code?:string|null;mapping_status?:string;context_dimensions?:string[];review_required?:boolean} };
export const getResourceSources = () => request<{items:ResourceSource[]}>("/api/resources/sources");
export const getResourceDocuments = (examId?:string) => request<{items:ResourceDocument[];count:number}>("/api/resources/documents"+(examId?"?exam_id="+encodeURIComponent(examId):""));
export const registerResourceDocument = (payload:{source_id:string;exam_id:string;cycle_year:number;stage:string;paper_code:string;title:string;language:string;document_url:string;publisher:string;rights_status:string}) => request<{id:number;verification_status:string;rights_status:string;notice:string}>("/api/resources/documents",{method:"POST",body:JSON.stringify(payload)});
export const uploadResourcePdf = async (documentId:number,file:File) => { const data=new FormData();data.append("file",file);const response=await fetch(API_BASE+"/api/resources/documents/"+documentId+"/upload",{method:"POST",body:data,credentials:"include",cache:"no-store"});if(!response.ok){const body=await response.json().catch(()=>null);throw new Error(body?.detail||"PDF upload failed")}return response.json() as Promise<{document_id:number;page_count:number;questions_extracted:number;extraction_status:string;ocr_available:boolean;notice:string}>; };
export const getDocumentQuestions = (documentId:number,status="pending_review") => request<{items:PyqQuestion[];count:number}>("/api/resources/documents/"+documentId+"/questions?review_status="+status);
export const editPyqQuestion = (questionId:number,payload:Pick<PyqQuestion,"question_text"|"options"|"question_type"|"topic_ids"|"page_number"|"marks"|"negative_marks"|"difficulty_level">) => request<{id:number;status:string;review_status:string}>("/api/resources/questions/"+questionId,{method:"PATCH",body:JSON.stringify(payload)});
export const reviewPyqQuestion = (questionId:number,decision:"approve"|"reject"|"needs_changes",reviewer_note:string) => request<{id:number;review_status:string}>("/api/resources/questions/"+questionId+"/review",{method:"PATCH",body:JSON.stringify({decision,reviewer_note})});
export const getResourceCoverage = () => request<any>("/api/resources/coverage");
export type DiscoveredPyqLink={
  source_id:string;document_url:string;first_seen_at:string;last_seen_at:string;
  discovery_count:number;review_status:string;inferred_exam_ids_json?:string;
  inferred_cycle_year?:number|null;inferred_stage?:string|null;inferred_paper_code?:string|null;
  inferred_title?:string|null;inferred_language?:string|null;inference_confidence?:number;
  metadata_status?:string;last_inferred_at?:string|null;
};
export type PyqLinkMapping={source_id:string;document_url:string;document_id:number;user_id:number;exam_id:string;cycle_year:number;stage:string;paper_code:string;title:string;language:string;rights_status:string;review_status:string;created_at:string};
export type PyqCoverageMatrix={papers:{id:number;exam_id:string;cycle_year:number;stage:string;paper_code:string;title:string;verification_status:string;extraction_status:string;rights_status:string;page_count:number|null;file_size:number|null;extracted_questions:number;approved_questions:number}[];discovery_candidates:{source_id:string;review_status:string;count:number}[];notice:string};
export const discoverOfficialPyqPdfs=(sourceId:string)=>request<{source_id:string;discovered_this_check:number;total_candidates:number;auto_mapped:number;needs_metadata_review:number;items:DiscoveredPyqLink[];notice:string}>("/api/resources/sources/"+encodeURIComponent(sourceId)+"/discover-pdfs",{method:"POST"});
export const getDiscoveredPyqPdfs=(sourceId?:string)=>request<{items:DiscoveredPyqLink[];count:number}>("/api/resources/discovered-pdfs"+(sourceId?"?source_id="+encodeURIComponent(sourceId):""));
export const mapDiscoveredPyq=(payload:{source_id:string;document_url:string;exam_id:string;cycle_year:number;stage:string;paper_code:string;title:string;language:string;publisher:string;rights_status:string})=>request<{document_id:number;mapping_status:string;rights_status:string;notice:string}>("/api/resources/discovered-pdfs/map",{method:"POST",body:JSON.stringify(payload)});
export const getDiscoveredPyqMappings=(review_status?:string)=>request<{items:PyqLinkMapping[];count:number}>("/api/resources/discovered-pdfs/mappings"+(review_status?"?review_status="+encodeURIComponent(review_status):""));
export const reviewDiscoveredPyqMapping=(documentId:number,decision:"approve"|"reject"|"needs_changes",reviewer_note:string)=>request<{document_id:number;mapping_status:string}>("/api/resources/documents/"+documentId+"/mapping-review",{method:"PATCH",body:JSON.stringify({decision,reviewer_note})});
export const updatePyqRights=(documentId:number,payload:{rights_status:"link_only"|"licensed"|"public_domain"|"user_provided"|"permission_pending";rights_confirmed:boolean;reviewer_note:string})=>request<{document_id:number;rights_status:string;notice:string}>("/api/resources/documents/"+documentId+"/rights",{method:"PATCH",body:JSON.stringify(payload)});
export const acquireMappedOfficialPyq=(documentId:number)=>request<{document_id:number;page_count:number;questions_extracted:number;extraction_status:string;verification_status:string;notice:string}>("/api/resources/documents/"+documentId+"/acquire-official",{method:"POST"});
export const autoClassifyPendingPyqs=()=>request<{documents_processed:number;questions_processed:number;questions_classified:number;questions_needing_review:number;provider_failures:number;notice:string}>("/api/resources/auto-classify-pending?limit=5000",{method:"POST"});
export const getPyqCoverageMatrix=()=>request<PyqCoverageMatrix>("/api/resources/pyq-coverage-matrix");
export const verifyPyqDocument=(documentId:number,payload:{identity_confirmed:boolean;page_count_confirmed:boolean;completeness_confirmed:boolean;source_authority_confirmed:boolean;rights_confirmed:boolean;reviewer_note:string})=>request<{document_id:number;verification_status:string;notice:string}>("/api/resources/documents/"+documentId+"/verify",{method:"POST",body:JSON.stringify(payload)});

export const addAnswerKeyVersion = (documentId:number,payload:{status:string;source_url:string;publisher:string;answers:Record<string,unknown>;notes:string}) => request<{id:number;version_number:number;status:string}>("/api/resources/documents/"+documentId+"/answer-keys",{method:"POST",body:JSON.stringify(payload)});

export type Assessment = {id:number;title:string;exam_id:string;stage:string;mode:string;status:string;duration_minutes:number;question_count:number;created_at:string};
export type AssessmentAttempt = {id:number;test_id:number;status:string;started_at:string;deadline_at:string|null;submitted_at?:string|null;score?:number|null;correct_count?:number|null;incorrect_count?:number|null;unanswered_count?:number|null};
export type AssessmentQuestion = {id:number;question_number:string;question_text:string;options:string[];question_type:string;marks:number|null;negative_marks:number|null;difficulty_level?:string;time_spent_seconds?:number|null;response:Record<string,unknown>|null};
export type PyqTrendTopic={exam_id:string;topic_id:string;topic_label:string;question_count:number;years:{year:number;count:number}[]};
export type PyqTrendData={filters:{exam_id:string|null;stage:string|null};approved_question_count:number;years:{year:number;question_count:number}[];topics:PyqTrendTopic[];question_types:Record<string,number>;difficulty_distribution:Record<string,number>;notice:string};
export type PerformanceData={exam_id:string|null;submitted_attempts:number;scored_responses:number;topics:{exam_id:string;topic_id:string;topic_label:string;attempts:number;correct:number;accuracy_percent:number;average_seconds:number|null;timed_responses:number}[];difficulty:{key:string;attempts:number;correct:number;accuracy_percent:number;average_seconds:number|null;timed_responses:number}[];question_types:{key:string;attempts:number;correct:number;accuracy_percent:number;average_seconds:number|null;timed_responses:number}[];attempt_history:{id:number;exam_id:string;stage:string;score:number|null;correct_count:number|null;incorrect_count:number|null;unanswered_count:number|null;completion_seconds:number|null;submitted_at:string|null}[];notice:string};
export type MainsQuestion={id:number;question_number:string;question_text:string;marks:number|null;topic_ids:string[];cycle_year:number;paper_code:string;exam_id:string};
export type MainsEvaluation={id:number;question_id:number;exam_id:string;status:string;overall_score:number|null;max_score:number;word_count:number;rubric:Record<string,number>;feedback:{strengths:string[];improvements:string[];missing_dimensions:string[];suggested_outline:string[];summary:string};citations:KnowledgeCitation[];provider:string|null;model:string|null;notice:string};
export const getPyqTrends=(exam_id?:string,stage?:string)=>request<PyqTrendData>("/api/intelligence/pyq-trends?"+new URLSearchParams({...(exam_id?{exam_id}:{}),...(stage?{stage}:{})}).toString());
export const getPerformanceAnalytics=(exam_id?:string)=>request<PerformanceData>("/api/intelligence/performance"+(exam_id?"?exam_id="+encodeURIComponent(exam_id):""));
export const getMainsQuestions=(exam_id:string)=>request<{items:MainsQuestion[]}>("/api/intelligence/mains-questions?exam_id="+encodeURIComponent(exam_id));
export const evaluateMainsAnswer=(question_id:number,answer_text:string)=>request<MainsEvaluation>("/api/intelligence/mains-evaluations",{method:"POST",body:JSON.stringify({question_id,answer_text})});
export const getMainsEvaluations=(exam_id?:string)=>request<{items:{id:number;question_id:number;exam_id:string;word_count:number;status:string;overall_score:number|null;max_score:number;created_at:string}[]}>("/api/intelligence/mains-evaluations"+(exam_id?"?exam_id="+encodeURIComponent(exam_id):""));

export const getAssessments = () => request<{items:Assessment[];count:number}>("/api/assessments");
export const createAssessment = (payload:{title:string;exam_id:string;stage:string;duration_minutes:number;question_limit:number;minimum_questions:number;paper_code?:string}) => request<{id:number;status:string;mode:string}>("/api/assessments",{method:"POST",body:JSON.stringify(payload)});
export const getAssessment = (id:number) => request<{assessment:Assessment;attempts:AssessmentAttempt[]}>("/api/assessments/"+id);
export const startAssessment = (id:number) => request<{id:number;test_id:number;status:string}>("/api/assessments/"+id+"/attempts",{method:"POST"});
export const getAssessmentAttempt = (testId:number,attemptId:number) => request<{attempt:AssessmentAttempt;questions:AssessmentQuestion[]}>("/api/assessments/"+testId+"/attempts/"+attemptId);
export const saveAssessmentResponse = (attemptId:number,questionId:number,response:Record<string,unknown>|null,time_spent_seconds?:number) => request<{status:string}>("/api/assessments/attempts/"+attemptId+"/responses/"+questionId,{method:"PUT",body:JSON.stringify({response,time_spent_seconds})});
export const submitAssessment = (attemptId:number) => request<{id:number;status:string;score:number;correct_count:number;incorrect_count:number;unanswered_count:number;notice:string}>("/api/assessments/attempts/"+attemptId+"/submit",{method:"POST"});
export const getAssessmentResult = (attemptId:number) => request<{attempt:AssessmentAttempt;questions:(AssessmentQuestion & {answer:Record<string,unknown>|null;answer_status:string;is_correct:number|null;marks_awarded:number|null})[];scoring_notice:string}>("/api/assessments/attempts/"+attemptId+"/result");

export const suggestPyqTopics = (question_text:string) => request<{items:{topic_id:string;label:string;matched_terms:string[];confidence:number}[];method:string;notice:string}>("/api/resources/questions/suggest-topics",{method:"POST",body:JSON.stringify({question_text})});

export type DocumentPage = {page_number:number;text_content:string;text_hash:string;extraction_method:string;char_count:number};
export const getDocumentPages = (documentId:number) => request<{items:DocumentPage[]}>("/api/resources/documents/"+documentId+"/pages");
export const resourceDocumentFileUrl = (documentId:number) => API_BASE+"/api/resources/documents/"+documentId+"/file";

export type KnowledgeStatus = {indexed:boolean;indexed_at:string|null;chunk_count:number;source_counts:Record<string,number>};
export type KnowledgeCitation = {chunk_id:number;source_type:string;title:string;source:string;url:string;exam_id:string|null;stage:string|null;paper_code:string|null;cycle_year:number|null;page_number:number|null;locator:string;excerpt:string;relevance:number};
export type KnowledgeAskResult = {status:string;answer:string;answer_mode:string;citations:KnowledgeCitation[];provider:string|null;model:string|null;retrieval?:string;notice?:string};
export const getKnowledgeStatus = () => request<KnowledgeStatus>("/api/knowledge/status");
export type KnowledgeSemanticStatus = {enabled:boolean;semantic_embedded_chunks:number;accessible_chunks:number;coverage_percent:number;model:string};
export const getKnowledgeSemanticStatus = () => request<KnowledgeSemanticStatus>("/api/knowledge/semantic-status");
export const buildKnowledgeSemanticIndex = (batch_size=32) => request<{embedded_now:number;semantic_embedded_chunks:number;accessible_chunks:number;remaining:number;model:string}>("/api/knowledge/semantic-index",{method:"POST",body:JSON.stringify({batch_size})});

export const rebuildKnowledgeIndex = () => request<{indexed_at:string;chunk_count:number;source_counts:Record<string,number>}>("/api/knowledge/index",{method:"POST"});
export const askKnowledge = (payload:{question:string;exam_id?:string;stage?:string;limit?:number}) => request<KnowledgeAskResult>("/api/knowledge/ask",{method:"POST",body:JSON.stringify(payload)});
export const searchKnowledge = (payload:{question:string;exam_id?:string;stage?:string;limit?:number}) => request<{items:KnowledgeCitation[];count:number;notice:string}>("/api/knowledge/search",{method:"POST",body:JSON.stringify(payload)});

export type CurrentAffairsSource={id:number;source_key:string;name:string;publisher:string;source_type:string;base_url:string;archive_url?:string|null;has_archive?:boolean;trust_tier:string;exam_ids:string[];enabled:boolean;has_feed:boolean;last_checked_at:string|null;last_success_at:string|null;last_error:string|null};
export type CurrentAffairsEvidenceTopic={topic_id:string;label:string;score:number;matched_terms:string[];pyq_support_count:number;pyq_year_counts:Record<string,number>;syllabus_nodes:Array<{node_id:string;title:string;stage:string;paper_code:string;source_id:string;source_locator:string;source_title?:string;source_document_url?:string;source_verification_status?:string;source_cycle_year?:number}>};
export type CurrentAffairsExamMapping={exam_id:string;mapping_status:string;confidence:number;relevance_level:string;exam_note:string;topic_ids:string[];relevance_score?:number;evidence?:{topics?:CurrentAffairsEvidenceTopic[];pyq_support_count?:number;method?:string;limitations?:string[]};syllabus_node_ids?:string[];pyq_support_count?:number;stage_relevance?:Array<[string,string]>;classifier_version?:string};
export type CurrentAffairsRelevanceStatus={classifier_version:string;method:string;exams:Record<string,{syllabus_node_count:number;registered_pyq_paper_count:number;indexed_pyq_cycle_count:number;approved_pyq_question_count:number;approved_topic_tagged_pyq_question_count:number;pyq_evidence_available:boolean}>;safeguards:string[]};
export type CurrentAffairsItem={id:number;title:string;summary:string;canonical_url:string;published_at:string|null;discovered_at:string;review_status:string;review_note:string;source_name:string;publisher:string;trust_tier:string;exam_ids:string[];topic_ids?:string[];mapping_status?:string;mapping_confidence?:number;exam_mappings?:CurrentAffairsExamMapping[];exam_relevance?:string;relevance_score?:number;relevance_evidence?:CurrentAffairsExamMapping["evidence"];syllabus_node_ids?:string[];pyq_support_count?:number;stage_relevance?:Array<[string,string]>;classifier_version?:string};
export const getCurrentAffairsRelevanceStatus=()=>request<CurrentAffairsRelevanceStatus>("/api/current-affairs/relevance/status");
export const getCurrentAffairsSources=()=>request<{items:CurrentAffairsSource[]}>("/api/current-affairs/sources");
export const discoverCurrentAffairsSource=(id:number)=>request<{status:string;new_items:number;discovered:number}>("/api/current-affairs/sources/"+id+"/discover",{method:"POST"});
export const getCurrentAffairsItems=(status="pending_review",limit=100,filters:{start_date?:string;end_date?:string;exam_id?:string}={})=>{const params=new URLSearchParams({status,limit:String(limit)});if(filters.start_date)params.set("start_date",filters.start_date);if(filters.end_date)params.set("end_date",filters.end_date);if(filters.exam_id)params.set("exam_id",filters.exam_id);return request<{items:CurrentAffairsItem[]}>("/api/current-affairs/items?"+params.toString())};
export const reviewCurrentAffairsItem=(id:number,decision:"approved"|"rejected",note="")=>request<{id:number;title:string;review_status:string}>("/api/current-affairs/items/"+id+"/review",{method:"POST",body:JSON.stringify({decision,note})});

export type CurrentAffairsEdition={id:number;edition_type:string;exam_id:string;period_start:string;period_end:string;version:number;title:string;created_at:string;provider:string|null;model:string|null;source_count:number;content?:any};
export const suggestCurrentAffairsMapping=(id:number)=>request<any>("/api/current-affairs/items/"+id+"/suggest-mapping",{method:"POST"});
export const confirmCurrentAffairsMapping=(id:number,exam_ids:string[],topic_ids:string[])=>request<any>("/api/current-affairs/items/"+id+"/confirm-mapping",{method:"POST",body:JSON.stringify({exam_ids,topic_ids})});
export const generateCurrentAffairsEdition=(payload:{edition_type:string;exam_id:string;period_start:string;period_end:string})=>request<CurrentAffairsEdition>("/api/current-affairs/editions/generate",{method:"POST",body:JSON.stringify(payload)});
export const getCurrentAffairsEditions=()=>request<{items:CurrentAffairsEdition[]}>("/api/current-affairs/editions");
export const getCurrentAffairsEdition=(id:number)=>request<CurrentAffairsEdition>("/api/current-affairs/editions/"+id);
export const updateCurrentAffairsState=(id:number,payload:{saved?:boolean;read?:boolean;revision_status?:string})=>request<any>("/api/current-affairs/items/"+id+"/state",{method:"POST",body:JSON.stringify(payload)});
export const getCurrentAffairsJobs=()=>request<{items:any[]}>("/api/current-affairs/jobs");
export const getCurrentAffairsArchiveCoverage=()=>request<{period_start:string;period_end:string;sources:{source_key:string;name:string;months_checked:number;months_expected:number;records_found_months:number;failed_months:number;months:{month_key:string;status:string;discovered_count:number;inserted_count:number;checked_at:string|null;error:string}[]}[];notice:string}>("/api/current-affairs/archive-coverage");

export const getCurrentAffairsRevision=()=>request<{items:{id:number;title:string;summary:string;canonical_url:string;source_name:string;is_saved:boolean;is_read:boolean;revision_status:string}[]}>("/api/current-affairs/revision");

export type LearningTopicMastery={exam_id:string;topic_id:string;topic_label:string;attempts:number;correct_count:number;incorrect_count:number;accuracy_percent:number;confidence:number;mastery_score:number;mastery_level:string;last_attempt_at:string};
export type LearningRevision={exam_id:string;topic_id:string;topic_label:string;due_date:string;interval_days:number;repetitions:number;mastery_score:number|null;mastery_level:string|null};
export type LearningProposalItem={exam_id:string;topic_id:string;topic_label:string;task_type:string;estimated_minutes:number;rationale:string;instruction:string};
export type LearningFocusTask={id:number;exam_id:string;topic_id:string;task_date:string|null;topic_label:string;task_type:string;instruction:string;estimated_minutes:number;rationale:string;status:string};
export type LearningOverview={current_affairs_coverage:{exam_id:string;topic_id:string;topic_label:string;approved_items:number;read_items:number;unread_items:number}[];mastery:LearningTopicMastery[];revision_schedule:LearningRevision[];due_revisions:LearningRevision[];evidence:{scored_topic_count:number;scored_responses:number;notice:string};proposal:null|{id:number;week_start:string;week_end:string;status:string;summary:string;items:LearningProposalItem[]};focus_tasks:LearningFocusTask[];planner_execution:{tasks_due:number;completed:number;completion_percent:number|null}};
export const getLearningOverview=()=>request<LearningOverview>("/api/learning/overview");
export const recordLearningRevision=(exam_id:string,topic_id:string,quality:number)=>request<{exam_id:string;topic_id:string;quality:number;interval_days:number;repetitions:number;ease_factor:number;due_date:string}>("/api/learning/revisions",{method:"POST",body:JSON.stringify({exam_id,topic_id,quality})});
export const createLearningWeeklyProposal=()=>request<{id:number;week_start:string;week_end:string;status:string;summary:string;items:LearningProposalItem[]}>("/api/learning/weekly-proposals",{method:"POST"});
export const decideLearningWeeklyProposal=(id:number,decision:"accept"|"reject")=>request<{id:number;status:string;created_tasks:number}>("/api/learning/weekly-proposals/"+id+"/decision",{method:"POST",body:JSON.stringify({decision})});
export const updateLearningFocusTask=(id:number,status:"planned"|"in_progress"|"completed"|"skipped")=>request<LearningFocusTask>("/api/learning/focus-tasks/"+id,{method:"PATCH",body:JSON.stringify({status})});


export type SyllabusPyqCoverageTopic = {
  node_id:string; exam_id:string; stage:string; paper_code:string; title:string; node_type:string;
  taxonomy_topic_id:string; cycle_year:number; verification_status:string; document_url:string;
  mapped_questions:number; approved_questions:number; has_pyq:boolean; mapping_coverage:"covered"|"no_mapped_pyq";
};
export type SyllabusPyqCoverageReport = {
  filters:{exam_id:string|null;cycle_year:number|null;stage:string|null};
  summary:{
    syllabus_nodes:number;taxonomy_linked_nodes:number;nodes_without_taxonomy_link:number;
    nodes_with_pyq:number;nodes_without_pyq:number;topic_coverage_percent:number;
    documents:number;questions:number;questions_with_taxonomy_mapping:number;unmapped_questions:number;
    documents_with_answer_keys:number;documents_missing_answer_keys:number;
  };
  topics:SyllabusPyqCoverageTopic[];
  nodes_without_taxonomy_link:{node_id:string;exam_id:string;stage:string;paper_code:string;title:string;node_type:string;cycle_year:number}[];
  notice:string;
};
export const getSyllabusPyqCoverage = (examId?:string,cycleYear?:number,stage?:string) => {
  const params = new URLSearchParams();
  if(examId) params.set("exam_id",examId);
  if(cycleYear) params.set("cycle_year",String(cycleYear));
  if(stage) params.set("stage",stage);
  const query = params.toString();
  return request<SyllabusPyqCoverageReport>("/api/syllabus/pyq-coverage"+(query?"?"+query:""));
};


export const reclassifyPendingPyqQuestions = (examId?:string,documentId?:number,limit=200) => {
  const params = new URLSearchParams();
  if(examId) params.set("exam_id",examId);
  if(documentId) params.set("document_id",String(documentId));
  params.set("limit",String(limit));
  return request<{processed:number;mapped:number;unmapped:number;exam_id:string|null;document_id:number|null;limit:number;notice:string}>(
    "/api/resources/questions/reclassify?"+params.toString(),{method:"POST"}
  );
};


export type ExamIntelligenceSource = {
  source_key:string; name:string; source_url:string; last_checked_at:string|null;
  last_status:string; last_http_status:number|null; last_change_at:string|null; last_error:string;
};
export type ExamIntelligenceNotice = {
  id:number; exam_id:string; event_type:string; title:string; notice_url:string;
  notification_date:string|null; application_start_date:string|null;
  application_deadline:string|null; fee_deadline:string|null; exam_date:string|null;
  syllabus_change:number; syllabus_change_summary:string; proposed_topic_changes_json:string;
  confidence:number; evidence_excerpt:string; status:string;
};
export type ExamDeadlineAlert = {
  notice_id:number; exam_id:string; title:string; event_type:string; event_date:string;
  days_remaining:number; notice_url:string; source_key:string; evidence_excerpt:string;
  urgency:"urgent"|"soon"|"upcoming";
};
export const getExamIntelligenceAlerts = () =>
  request<{items:ExamDeadlineAlert[]}>("/api/exam-intelligence/alerts");
export const getExamIntelligenceSources = () =>
  request<{items:ExamIntelligenceSource[]}>("/api/exam-intelligence/sources");
export const getExamIntelligenceNotices = (status="pending_review",examId?:string) => {
  const params = new URLSearchParams({status});
  if(examId) params.set("exam_id",examId);
  return request<{items:ExamIntelligenceNotice[]}>("/api/exam-intelligence/notices?"+params.toString());
};
export const reviewExamIntelligenceNotice = (id:number,decision:"approved"|"rejected",note="") =>
  request<ExamIntelligenceNotice>(`/api/exam-intelligence/notices/${id}/review`,{
    method:"POST",body:JSON.stringify({decision,note})
  });


export type PlannerRoadmapYear = {
  year:number; phase:string; label:string;
  quarter_goals:{quarter:string;goal:string}[];
  monthly_milestones:{month:number;quarter:string;milestone:string;checkpoint:string;suggested_assessment:string}[];
  annual_milestone:{outcome:string;completion_gate:string;preserve_history:boolean};
  date_confidence:string;
};
export type PlannerRoadmapExam = {
  exam_id:string; exam_name:string; short_name:string; target_attempt_year:number;
  start_year:number; years:PlannerRoadmapYear[];
  official_events:{event_type:string;title:string;notice_url:string;application_deadline:string|null;exam_date:string|null}[];
  notice:string;
};
export const getPlannerRoadmap = () =>
  request<{configured:boolean;current_year?:number;roadmaps:PlannerRoadmapExam[]}>("/api/planner/roadmap");

export type AdditionalExamAttempt = {id:number;exam_id:string;attempt_year:number;priority:number;status:string;label:string};
export const getAdditionalExamAttempts = () => request<{items:AdditionalExamAttempt[]}>("/api/planner/attempts");
export const addAdditionalExamAttempt = (payload:{exam_id:string;attempt_year:number;priority:number;label:string}) =>
  request<AdditionalExamAttempt>("/api/planner/attempts",{method:"POST",body:JSON.stringify(payload)});
export const updateAdditionalExamAttempt = (id:number,status:"planned"|"completed"|"withdrawn") =>
  request<AdditionalExamAttempt>(`/api/planner/attempts/${id}`,{method:"PATCH",body:JSON.stringify({status})});


export type NotificationContact = {
  phone_e164:string; phone_verified_at:string|null; consent_sms:boolean; consent_whatsapp:boolean;
};
export const getNotificationContact = () => request<NotificationContact>("/api/notifications/contact");
export const getNotificationPushPublicKey = () => request<{public_key:string}>("/api/notifications/push/public-key");
export const saveNotificationPushSubscription = (subscription:{endpoint:string;keys:{p256dh:string;auth:string}}) =>
  request<{status:string}>("/api/notifications/push/subscribe",{method:"POST",body:JSON.stringify(subscription)});
export const removeNotificationPushSubscription = (endpoint:string) =>
  request<{status:string}>("/api/notifications/push/unsubscribe",{method:"POST",body:JSON.stringify({endpoint})});

export const saveNotificationContactConsent = (payload:{consent_sms:boolean;consent_whatsapp:boolean}) =>
  request<NotificationContact>("/api/notifications/contact/consent",{method:"PUT",body:JSON.stringify(payload)});
export const requestNotificationPhoneVerification = (payload:{phone_e164:string;consent_sms:boolean;consent_whatsapp:boolean}) =>
  request<{status:string;expires_in_seconds:number;resend_after_seconds:number}>("/api/notifications/contact/request-verification",{
    method:"POST",body:JSON.stringify(payload)
  });
export const verifyNotificationPhone = (code:string) =>
  request<NotificationContact>("/api/notifications/contact/verify",{
    method:"POST",body:JSON.stringify({code})
  });
export type NotificationChannelPreferences = { email:boolean; sms:boolean; whatsapp:boolean; push:boolean };
export type NotificationPreferences = {
  channels: NotificationChannelPreferences; exam_ids:string[];
  daily_digest:boolean; weekly_digest:boolean; monthly_digest:boolean;
  quiet_start:string; quiet_end:string; deadline_reminders:number[]; paused:boolean;
};
export type AppNotification = {
  id:number; category:string; title:string; body:string; priority:string;
  source_url:string; created_at:string; read_at:string|null;
  deliveries?:{channel:string;status:string;attempt_count:number;delivered_at:string|null;last_error:string}[];
};
export const getNotificationPreferences = () =>
  request<NotificationPreferences>("/api/notifications/preferences");
export const saveNotificationPreferences = (payload:NotificationPreferences) =>
  request<NotificationPreferences>("/api/notifications/preferences",{
    method:"PUT",body:JSON.stringify(payload)
  });
export const getNotifications = (limit=50,unreadOnly=false) =>
  request<{items:AppNotification[]}>("/api/notifications?"+new URLSearchParams({
    limit:String(limit),unread_only:String(unreadOnly)
  }).toString());
export const markNotificationRead = (id:number) =>
  request<{status:string;id:number}>(`/api/notifications/${id}/read`,{method:"POST"});


export type BaseMaterialSource = {
  id: string; title: string; type: string; url: string; authority: string;
  frequency: string; scope: string; notes: string;
};
export type BaseMaterialTopic = {
  topic_id: string; domain_id: string; domain: string; title: string;
  exam_ids: string[]; material_status: string; scope_note: string;
  learning_objectives: string[];
  study_sequence: {step:number;title:string;guidance:string;source_ids:string[];resources:BaseMaterialSource[]}[];
  checklist: string[];
  practice_plan: {prelims:string;mains:string;revision:string};
  resource_ids: string[]; resources: BaseMaterialSource[];
};
export type BaseMaterialCatalog = {
  status: string; counts: {domains:number;topics:number;sources:number};
  domains: {id:string;name:string;topic_count:number;exam_ids:string[]}[];
  items: BaseMaterialTopic[]; count:number; notice:string;
};
export const getBaseMaterialCatalog = (examId?:string, domainId?:string, query?:string) => {
  const params = new URLSearchParams();
  if (examId) params.set("exam_id",examId);
  if (domainId) params.set("domain_id",domainId);
  if (query) params.set("q",query);
  return request<BaseMaterialCatalog>("/api/materials/catalog?"+params.toString());
};
export const getBaseMaterialCoverage = () => request<any>("/api/materials/coverage");
export type OriginalStudyMaterial = {
  id:string; path:string; title:string; domain:string; topic_ids:string[];
  exam_ids:string[]; stage:string[]; paper_codes:string[]; source_ids:string[];
  content:string; ownership:"first_party_original"; rights_policy:string;
};
export type OriginalStudyMaterialResponse = {
  items:OriginalStudyMaterial[]; count:number;
  coverage:{ownership:string;material_count:number;exam_coverage:Record<string,number>;
    domains:string[];topic_mappings:number;rights_policy:string};
  notice:string;
};
export const getOriginalStudyMaterials = (examId?:string) => {
  const params=new URLSearchParams({limit:"200"});
  if(examId)params.set("exam_id",examId);
  return request<OriginalStudyMaterialResponse>("/api/materials/original?"+params.toString());
};

export type MaterialAcquisitionStatus = {
  documents_total:number; document_versions_preserved:number; extracted_html:number; extracted_pdf:number;
  rights_eligible_pdf:number; pdf_pages_total:number; pdf_pages_with_text:number; pdf_file_versions_preserved:number;
  rights_eligible_html:number; extracted_link_only_html:number; automatically_classified:number;
  metadata_only:number; pdf_references:number; awaiting_automatic_classification:number;
  low_confidence_queued_for_retry:number; link_only_rights_records:number;
  status_breakdown:Record<string,Record<string,number>>;
  sources:{source_id:string;title:string;authority_level:string;status:string;
    last_attempt_at:string|null;last_success_at:string|null;next_attempt_at:string|null;
    failure_count:number;last_error:string;documents_seen:number}[];
  workflow:{discovery:string;extraction:string;pdfs:string;classification:string;
    low_confidence:string;candidate_manual_tagging:boolean};
  notice:string;
};
export const getMaterialAcquisitionStatus = () =>
  request<MaterialAcquisitionStatus>("/api/materials/acquisition-status");
export type GeneratedTopicMaterial = {
  exam_id:string; topic_id:string; title:string; notes_markdown:string;
  citations:{chunk_id:number;source_type:string;title:string;publisher:string;url:string;
    exam_id:string|null;stage:string|null;paper_code:string|null;cycle_year:number|null;
    page_number:number|null;locator:string;excerpt:string}[];
  confidence:number; provider:string|null; model:string|null; generated_at:string;
};
export const getGeneratedTopicMaterials = (examId?:string, limit=500) => {
  const params=new URLSearchParams({limit:String(limit)});
  if(examId)params.set("exam_id",examId);
  return request<{items:GeneratedTopicMaterial[];count:number}>("/api/materials/generated?"+params.toString());
};


export const autoClassifyPyqQuestions = (documentId:number) =>
  request<any>(`/api/resources/questions/auto-classify?document_id=${documentId}`,{method:"POST"});

export type SyllabusChangeProposal = {
  id:number;source_id:string;exam_id:string;cycle_year:number;source_title:string;document_url:string;
  verification_status:string;status:string;summary:string;confidence:number;detected_at:string;
  proposal:{changes?:{change_type:string;official_heading:string;matched_node_ids:string[];rationale:string}[]};
};
export const getSyllabusChangeProposals = (limit=100) =>
  request<{items:SyllabusChangeProposal[]}>(`/api/syllabus/change-proposals?limit=${limit}`);
