export type AnswerStatus = "draft" | "in_review" | "approved" | "rejected" | "needs_changes";
export type DocType = "policy" | "soc2_report" | "iso27001" | "other";

export interface Me {
  subject: string;
  role: "viewer" | "editor" | "reviewer" | "admin";
}

export interface EngineInfo {
  provider: string;
  llm_enabled: boolean;
  model: string | null;
  company_name: string;
}

export interface DocumentInfo {
  id: string;
  title: string;
  filename: string;
  doc_type: DocType;
  size_bytes: number;
  page_count: number | null;
  chunk_count: number;
  uploaded_by: string;
  created_at: string;
}

export interface Evidence {
  id: string;
  label: string;
  rank: number;
  document_id: string;
  document_title: string;
  document_type: DocType;
  section: string | null;
  page: number | null;
  score: number;
  excerpt: string;
}

export interface ControlRef {
  id: string;
  name: string;
  soc2: string[];
  iso27001: string[];
  matched_keywords: string[];
}

export interface ConfidenceBreakdown {
  score?: number;
  band?: string;
  components?: Record<string, number>;
  weights?: Record<string, number>;
  explanation?: string[];
  engine_notes?: string[];
  controls?: ControlRef[];
  human_edited?: boolean;
}

export interface Answer {
  id: string;
  question_id: string;
  answer_text: string;
  status: AnswerStatus;
  confidence: number;
  confidence_band: "low" | "medium" | "high";
  confidence_breakdown: ConfidenceBreakdown;
  controls: string[];
  engine: string;
  insufficient_evidence: boolean;
  reviewer_notes: string | null;
  last_edited_by: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  version: number;
  updated_at: string;
  evidence: Evidence[];
}

export interface Question {
  id: string;
  position: number;
  external_ref: string | null;
  section: string | null;
  text: string;
  answer: Answer | null;
}

export interface QuestionnaireSummary {
  id: string;
  name: string;
  customer: string | null;
  source_filename: string;
  status: string;
  uploaded_by: string;
  created_at: string;
  question_count: number;
  answered_count: number;
  approved_count: number;
}

export interface QuestionnaireDetail extends QuestionnaireSummary {
  questions: Question[];
}

export interface AuditEvent {
  id: string;
  action: string;
  from_status: string | null;
  to_status: string | null;
  actor: string;
  note: string | null;
  created_at: string;
}

export interface Dashboard {
  totals: {
    questionnaires: number;
    questions: number;
    answered: number;
    unanswered: number;
    insufficient_evidence: number;
    approved: number;
    average_confidence: number | null;
    documents: number;
  };
  answers_by_status: Record<AnswerStatus, number>;
  confidence_distribution: { bucket: string; count: number }[];
  needs_attention: {
    answer_id: string;
    questionnaire_id: string;
    questionnaire: string;
    ref: string;
    question: string;
    confidence: number;
    insufficient_evidence: boolean;
    status: AnswerStatus;
  }[];
  framework_coverage: {
    framework: string;
    requirements_in_scope: number;
    requirements_evidenced: number;
    coverage: number;
    gaps: string[];
  }[];
  documents_by_type: Record<DocType, number>;
  questionnaires: {
    id: string;
    name: string;
    customer: string | null;
    status: string;
    questions: number;
    answered: number;
    approved: number;
    avg_confidence: number | null;
  }[];
}
