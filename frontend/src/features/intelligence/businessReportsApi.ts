import { api, post } from "../../api";

export const businessLabels = {
  business_problem: "Business problem",
  challenges: "Current challenges",
  objectives: "Business objectives",
  outcomes: "Expected outcomes",
  stakeholders: "Stakeholders",
  users: "Target users",
  processes: "Business processes",
  scope: "Scope boundaries",
  success_metrics: "Success metrics",
} as const;

export type BusinessField = keyof typeof businessLabels;
export type Dimension = "technical" | "operational" | "financial" | "schedule";
export type ReportStatus = "DRAFT" | "IN_REVIEW" | "APPROVED" | "REJECTED";
export const assessmentStatuses = ["FEASIBLE", "FEASIBLE_WITH_CONDITIONS", "AT_RISK", "INSUFFICIENT_INFORMATION"] as const;
export type Assessment = (typeof assessmentStatuses)[number];
export type Finding = {
  text: string;
  origin: "confirmed_intake" | "user_evidence" | "ai_inference" | "system_recommendation" | "unknown";
  reference: string;
};
type Feasibility = {
  status: Assessment;
  explanation: string;
  evidence: Finding[];
  risks: string[];
  assumptions: Finding[];
  recommendations: Finding[];
  missing_information: Finding[];
};
export const riskStatuses = ["open", "monitoring", "mitigated", "accepted"] as const;
type RiskStatus = (typeof riskStatuses)[number];
export type ReportRiskEdit = { owner: string | null; status: RiskStatus };
type Risk = ReportRiskEdit & {
  id: string;
  description: string;
  category: string;
  likelihood: string;
  impact: string;
  severity: string;
  rationale: string;
  evidence: Finding[];
  mitigation: Finding;
  related: string[];
};
type Dependency = { id: string; name: string; kind: string; evidence: Finding; impact: string; confirmed: boolean };
type ReportSummary = {
  version: number;
  intake_version: number;
  status: ReportStatus;
  created_at: string;
  updated_at: string;
};
export type IntelligenceReport = ReportSummary & {
  project_id: number;
  project_name: string;
  executive_summary: Finding;
  business: Record<BusinessField, Finding[]>;
  feasibility: Record<Dimension, Feasibility>;
  risks: Risk[];
  dependencies: Dependency[];
  constraints: Finding[];
  assumptions: Finding[];
  missing_information: Finding[];
  recommendations: Finding[];
  context_evidence: Finding[];
  overall: Assessment;
  overall_reason: string;
  ai_status: "not_requested" | "completed" | "timeout" | "invalid" | "unavailable";
  reviewer: string | null;
  review_note: string | null;
  outdated: boolean;
  change_impact: { field: string; added: string[]; removed: string[]; affects: string[] }[];
};
export type ReportHistory = {
  confirmed_intake_version: number | null;
  approved_report_version: number | null;
  reports: ReportSummary[];
};
export type ReportEdits = {
  executive_summary?: string;
  evidence?: Partial<Record<BusinessField, string[]>>;
  feasibility?: Partial<Record<Dimension, { status: Assessment; explanation: string; evidence: string[] }>>;
  risks?: Record<string, ReportRiskEdit>;
};
const base = (id: number) => `/projects/${id}/intelligence/reports`;

export const businessReportsApi = {
  history: (id: number, offset = 0) => api<ReportHistory>(`${base(id)}?offset=${offset}`),
  read: (id: number, version: number) => api<IntelligenceReport>(`${base(id)}/${version}`),
  generate: (id: number, version: number, aiAssistance: boolean) => post<IntelligenceReport>(`${base(id)}/generate`, {
    expected_version: version, ai_assistance: aiAssistance,
  }),
  edit: (id: number, version: number, edits: ReportEdits) =>
    api<IntelligenceReport>(`${base(id)}/current`, {
      method: "PUT", body: JSON.stringify({ expected_version: version, ...edits }),
    }),
  review: (id: number, version: number, action: "submit" | "approve" | "reject", note: string) =>
    post<IntelligenceReport>(`${base(id)}/${action}`, { expected_version: version, note: note.trim() || null }),
};
