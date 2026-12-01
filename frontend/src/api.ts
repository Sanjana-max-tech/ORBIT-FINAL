// ─── Types ────────────────────────────────────────────────────────────────────

export type WorkspaceEntry = { path: string; name: string; type: "file" | "folder" };

export type Project = {
  id: number;
  name: string;
  description: string;
  status: string;
  project_type?: string;
  created_at?: string;
  intake_revision?: number | null;
};

export type IntakeMode = "quick" | "professional";

export const intakeFieldLabels = {
  name: "Project name",
  project_type: "Project type",
  secondary_types: "Additional project types",
  domain: "Business domain",
  business_problem: "Business problem",
  challenges: "Current challenges",
  objectives: "Objectives",
  outcomes: "Desired outcomes",
  users: "Target users",
  stakeholders: "Stakeholders",
  features: "Initial features",
  processes: "Business processes",
  scope: "Scope boundaries",
  success_metrics: "Success metrics",
  technology_preferences: "Selected technologies",
  technology_restrictions: "Technology restrictions",
  technology_recommendations: "Technology options",
  integrations: "Integrations",
  deployment: "Deployment constraints",
  security: "Security expectations",
  compliance: "Compliance obligations",
  budget: "Budget",
  timeline: "Timeline",
  operations: "Operational expectations",
  data_entities: "Key data records",
  assumptions: "Assumptions",
} as const;

export type IntakeField = keyof typeof intakeFieldLabels;
export type IntakeFields = Partial<Record<IntakeField, string[]>>;
export type IntakeValue = {
  text: string;
  evidence: string | null;
  origin: "user_explicit" | "ai_inferred" | "system_default" | "user_confirmed";
};
export type IntakeQuestion = {
  id: string;
  field: IntakeField;
  question: string;
  priority: "critical" | "important" | "optional";
  status: "open" | "answered" | "deferred" | "resolved";
  answer: string | null;
};
export type IntakeSnapshot = {
  project_id: number;
  version: number;
  mode: IntakeMode;
  state: "DRAFT" | "REVIEW" | "CONFIRMED";
  original_description: string;
  fields: Partial<Record<IntakeField, IntakeValue[]>>;
  questions: IntakeQuestion[];
  readiness: "READY" | "READY_WITH_ASSUMPTIONS" | "BLOCKED";
  reasons: string[];
  missing_information: string[];
  deferred_assumptions: string[];
  complexity: string;
  complexity_factors: string[];
  risks: string[];
  advisory_issues: string[];
  analysis_status: "pending" | "completed" | "unavailable" | "timeout" | "invalid";
  confirmed_version: number | null;
};
export type IntakeSubmission = {
  submission_id: string;
  description: string;
  name?: string;
  mode: IntakeMode;
  details?: IntakeFields;
};

export type Requirement = {
  id: number;
  title: string;
  description: string;
  priority: string;
  category: string;
  status: string;
  requirement_code?: string;
  requirement_kind?: string;
  acceptance_criteria?: Array<{ description: string; basis?: string }>;
  confidence?: number;
};

export type RequirementCreate = {
  title: string;
  description: string;
  category?: string;
  priority?: string;
  requirement_kind?: string;
  confidence?: number;
  source_text?: string;
};

export type RequirementReference = { id: string; kind: string; text: string; reference: string };
export type RequirementTrace = {
  id: number; code: string; revision: string; version: number; origin: string; source_text: string | null;
  references: RequirementReference[]; linked_ids: string[]; priority_rationale: string;
  constraints: string[]; assumptions: string[]; dependencies: string[];
  history?: Array<{ version: number; date: string; actor: string | null; changes: Record<string, unknown> }>;
  specifications?: Array<{ id: number; version: number; status: string }>;
  architecture?: Array<{ id: number; version: number; component: string }>;
};
export type EngineeringValidation = {
  status: "READY" | "READY_WITH_WARNINGS" | "BLOCKED";
  blockers: string[]; warnings: string[];
  conflicts: Array<{ codes: string[]; message: string }>;
  missing_dependencies: Array<{ requirement: string; edge_id?: number; prerequisite?: string }>;
  duplicate_candidates: Array<{ left_id: number; right_id: number; codes: string[] }>;
};
export type RequirementsEngineering = {
  project_id: number;
  intake_version?: number;
  intelligence_report_version?: number;
  source_error?: string | null;
  catalog: RequirementReference[];
  traceability: RequirementTrace[];
  dependencies: Array<{ id: number; source: string; target: string | null }>;
  validation: EngineeringValidation;
  assumptions: string[]; constraints: string[];
  latest_specification?: { id: number; version: number; status: string; outdated: boolean } | null;
  approved_specification?: { id: number; version: number } | null;
  impact?: { source_changed: boolean; added: string[]; changed: string[]; removed: string[]; review_criteria_for: string[] };
};
export type RequirementRevision = Partial<RequirementCreate> & {
  expected_revision: string;
  acceptance_criteria?: Array<{ description: string; basis: string }>;
  links?: string[];
  retire?: boolean;
};

export type AcceptanceCriteriaDraft = {
  requirement_id: number;
  requirement_code: string;
  criteria: Array<{ description: string; basis: string; validation_feedback: string }>;
  clarification_questions: string[];
};

export type Clarification = {
  id: number;
  question: string;
  answer?: string | null;
  status: string;
  category?: string;
  priority?: "critical" | "important" | "optional";
  requirement_id?: number | null;
};

export function isOpenClarification(clarification: Clarification) {
  return clarification.status === "unanswered" || clarification.status === "open";
}

export type ClarificationCreate = {
  question: string;
  category?: string;
  requirement_id?: number | null;
};

export type ProjectChatTurn = { role: "user" | "assistant"; text: string };

export type ProjectChatResponse = {
  reply: string;
  requirements: Array<Required<Pick<RequirementCreate, "title" | "description" | "category" | "priority">>>;
  answers: Array<{ clarification_id: number; answer: string }>;
};

export type SpecificationStatus =
  | "draft"
  | "updated_draft"
  | "submitted_for_review"
  | "approved"
  | "rejected"
  | "superseded"
  | "completed"
  | "pending_review";

export type SpecificationSuggestionDecision = {
  suggestion_id: string;
  decision: "accepted" | "rejected";
};

export type SpecificationVersion = {
  intake_version?: number | null;
  intelligence_report_version?: number | null;
  engineering?: RequirementsEngineering | null;
  workflow?: { submitted_at?: string; approved_at?: string; reviewer?: string; review_note?: string; submission_note?: string };
  specification_id: number;
  analysis_id: number;
  version: number;
  status: SpecificationStatus;
  analysis_status?: SpecificationStatus;
  created_at?: string;
  approved_at?: string | null;
  readiness?: { status: string; score?: number; rationale?: string[] };
  specification?: Record<string, unknown>;
  analysis?: Record<string, unknown>;
};

export type Architecture = {
  id: number;
  project_id: number;
  version: number;
  status: "draft" | "in_review" | "approved" | "rejected";
  source_specification_id?: number;
  source_current?: boolean;
  change_impact?: { added?: string[]; removed?: string[]; changed?: string[]; source_changed?: boolean; affected?: Record<string, string[]> };
  diagrams?: Array<{ diagram_type: string; source: string; title?: string | null }>;
  validation?: ArchitectureValidation;
  decisions?: ArchitectureDecision[];
  review_note?: string | null;
  reviewer_id?: string | null;
  revision_summary?: string | null;
  architecture?: ArchitectureDocument;
};

type DesignItem = { id: string; name: string; description: string; related_requirement_ids: string[] };

export type ArchitectureDocument = Record<string, unknown> & {
  drivers?: Array<DesignItem & { priority: string; constraints: string[]; implications: string }>;
  design_assumptions?: string[];
  modules?: Array<DesignItem & { dependencies: string[]; interfaces: string[]; data_ownership: string[]; security_considerations: string[] }>;
  interfaces?: Array<DesignItem & { owner_component_id: string; contract: string }>;
  system?: { overview: string; architectural_style: string; components: Array<{
    component_id: string; name: string; description: string; responsibilities: string[]; dependencies: string[];
    module_id: string | null; component_type: string; related_requirement_ids: string[]; technology_choices: string[];
    provided_interfaces: string[]; required_interfaces: string[]; runtime_boundary: string;
  }> };
  apis?: Array<{
    api_id: string; method: string; endpoint: string; purpose: string; owner_component_id: string; authentication_required: boolean;
    authorization_requirements: string; authorization_control_id: string | null; related_requirement_ids: string[];
    entity_ids: string[]; request_schema: object; response_schema: object; path_parameters: object; error_responses: object; validation_rules: string[];
  }>;
  database?: { selection: string; justification: string; constraints: string[];
    entities: Array<{ entity_id: string; name: string; description: string; data_owner: string | null; sensitivity: string;
      attributes: Array<{ name: string; data_type: string; nullable: boolean }>; primary_keys: string[];
      foreign_keys: Array<Record<string, string>>; constraints: string[]; index_recommendations: string[]; related_requirement_ids: string[] }>;
    relationships: Array<{ from_entity: string; to_entity: string; relationship: string }>;
  };
  security?: { authentication: string[]; authorization: string[]; trust_boundaries: string[]; data_protection: string[];
    role_permissions: string[]; input_validation: string[]; api_security: string[]; secret_management: string[]; threat_considerations: string[];
  };
  security_controls?: Array<DesignItem & { policy: string; risk_references: string[] }>;
  integrations?: Array<DesignItem & { external_system: string; status: string; evidence_reference: string | null;
    data_exchanged: string[]; authentication: string; failure_behavior: string; retry: string; timeout: string; security_constraints: string[] }>;
  deployment?: { topology: string; infrastructure_dependencies: string[]; database_deployment: string;
    environment_configuration: string[]; runtime_requirements: string[]; scaling_considerations: string[]; monitoring_recommendations: string[] };
  runtime_services?: Array<DesignItem & {
    kind: string; component_ids: string[]; dependencies: string[]; environments: string[]; network_boundary: string;
    environment_variables: string[]; secret_references: string[]; storage: string; health_check: string; failure_behavior: string;
  }>;
  operational_controls?: Array<DesignItem & { kind: string; service_ids: string[]; responsibility: string }>;
};

export type ArchitectureSource = {
  specification_id?: number;
  specification_version?: number;
  intake_version?: number | null;
  intelligence_report_version?: number | null;
  requirement_fingerprint?: string;
  architecture_assurance?: { status?: string; mode?: string; findings?: Array<{ code: string; message: string; severity?: string }> };
  architecture_v2_advisory?: Record<string, unknown>;
};

export type ArchitectureHandoff = {
  architecture_id: number;
  architecture_version: number;
  source_specification_id: number;
  source: ArchitectureSource;
  traceability: Record<string, Record<string, string[]>>;
  design?: ArchitectureDocument;
};

export type ArchitectureIssue = {
  code: string;
  message: string;
  path?: string | null;
  requirement_ids: string[];
  severity?: "BLOCKER" | "WARNING" | "INFORMATION";
};

export type ArchitectureValidation = {
  ready_for_review: boolean;
  errors: ArchitectureIssue[];
  warnings: ArchitectureIssue[];
  recommendations: ArchitectureIssue[];
  uncovered_requirement_ids: string[];
  source?: ArchitectureSource;
  traceability?: Record<string, Record<string, string[]>>;
  api_contract?: object | null;
};

export type ArchitectureVisualizationNode = {
  id: string;
  position: { x: number; y: number };
  width?: number;
  height?: number;
  data: {
    label: string;
    source_element_id: string;
    description?: string;
    element_type: string;
    category: string;
    layer: string;
    technologies?: string[];
    responsibilities?: string[];
    related_requirement_ids?: string[];
    boundary_ids?: string[];
    [key: string]: unknown;
  };
};

export type ArchitectureVisualizationEdge = {
  id: string;
  source: string;
  target: string;
  label: string;
  data?: { description?: string; relationship_type?: string; related_requirement_ids?: string[]; [key: string]: unknown };
};

export type ArchitectureVisualizationGraph = {
  view_id: string;
  view_type: string;
  title: string;
  description: string;
  direction: string;
  status: string;
  nodes: ArchitectureVisualizationNode[];
  edges: ArchitectureVisualizationEdge[];
  boundaries: Array<{ boundary_id: string; label: string; boundary_type: string; node_ids: string[]; bounds?: { x: number; y: number; width: number; height: number } }>;
  findings: Array<{ code: string; message: string; recommendation?: string; related_element_ids: string[] }>;
  layout: { canvas: { width: number; height: number }; strategy?: string; direction?: string; status?: string; findings?: Array<{ code: string; message: string; recommendation?: string }> };
  canonical_fingerprint: string;
};

export type ArchitectureVisualizationResponse = {
  model: { canonical_fingerprint: string; [key: string]: unknown };
  views: Array<{
    view_id: string;
    title: string;
    validation: { status: string; blocker_count?: number; warning_count?: number; information_count?: number; eligible_for_frontend_preview?: boolean;
      findings?: Array<{ code: string; message: string; severity?: string; recommendation?: string }>; metrics?: Record<string, unknown>; [key: string]: unknown };
    graph: ArchitectureVisualizationGraph | null;
  }>;
  human_review_required: true;
  source_current: boolean;
  architecture_status: Architecture["status"];
};

export type ArchitectureDecision = {
  decision_id: string;
  title: string;
  context: string;
  decision: string;
  rationale?: string;
  alternatives_considered?: string[];
  advantages?: string[];
  disadvantages?: string[];
  consequences?: string[];
  status: "proposed" | "accepted" | "rejected";
  decision_source: "ai_proposal" | "user_decision";
  related_requirement_ids: string[];
};

export type ImplementationTask = {
  task_id: string;
  task_record_id?: number;
  name: string;
  description: string;
  requirement_ids: number[];
  category: string;
  required_skills?: string[];
  estimated_effort?: { minimum_hours: number; maximum_hours: number } | null;
  acceptance_criteria: Array<{ description: string; basis: string }>;
  dependencies: string[];
  priority: string;
  complexity: string;
  task_status: string;
  approval_status: string;
  recommendation?: { resource_type: string; resource: string } | null;
};

export type WorkforceEmployee = {
  id: number;
  name: string;
  email?: string | null;
  actor_id?: string | null;
  role?: string | null;
  skills: string[];
  skill_proficiency: Record<string, number>;
  relevant_experience_years?: number | null;
  weekly_capacity: number;
  active: boolean;
  identity_linked?: boolean;
};

export type WorkforceAssignment = {
  assignment_id: number;
  task_id: number;
  task_code: string;
  task_title: string;
  employee_id: number;
  employee_name: string;
  priority?: string;
  status: string;
  progress_percent: number;
  progress_note?: string | null;
  blocker_description?: string | null;
  start_date: string;
  end_date: string;
  estimated_hours: number;
  actual_hours?: number;
  completion_evidence?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  review_note?: string | null;
  capacity_override_reason?: string | null;
  dependency_readiness: { state: string; ready: boolean; blockers?: string[] };
};

export type WorkforceRecommendation = {
  employee_id: number;
  employee_name: string;
  role?: string | null;
  score: number;
  skill_score: number;
  availability_score: number;
  experience_score: number;
  workload_score: number;
  task_familiarity_score: number;
  available_hours: number;
  reason: string;
  eligible: boolean;
  eligibility_status: "eligible" | "requires_capacity_exception" | "ineligible";
  required_skills: string[];
  matching_skills: string[];
  missing_skills: string[];
  proficiency_gaps: string[];
  validation_findings: Array<{ severity: "BLOCKER" | "WARNING" | "INFORMATION"; code: string; message: string }>;
  dependency_readiness?: WorkforceAssignment["dependency_readiness"];
};

export type WorkforceSummary = {
  total_employees: number;
  active_employees: number;
  available_employees: number;
  assigned_tasks: number;
  pending_assignments: number;
  active_work: number;
  blocked_tasks: number;
  pending_reviews: number;
  completed_tasks: number;
  overdue_tasks: number;
  unassigned_task_count: number;
  overloaded_employees: number;
  allocation_conflicts: number;
  pending_proposals: number;
  available_capacity_hours: number;
  capacity_estimate_period: { start_date: string; end_date: string; weekdays_only: boolean };
  unassigned_tasks: Array<{ task_id: number; task_code: string; title: string; priority: string }>;
  team_workload: Array<{
    employee_id: number; employee_name: string; role?: string | null;
    capacity_hours: number; allocated_hours: number; available_hours: number;
    resource_status: "AVAILABLE" | "PARTIALLY_ALLOCATED" | "FULLY_ALLOCATED" | "UNAVAILABLE";
    utilization_percent: number; estimate: boolean;
  }>;
};

export type WorkforceLeave = {
  id: number;
  start_date: string;
  end_date: string;
  status: string;
  reason?: string | null;
  created_by?: string | null;
};

export type WorkforceEvent = {
  id?: number;
  event_type: string;
  actor_id?: string | null;
  from_status?: string | null;
  to_status?: string | null;
  created_at: string;
  reason?: string | null;
  note?: string | null;
  progress_percent?: number | null;
};

export type ImplementationPlan = {
  plan_id: string;
  revision: number;
  analysis_id: number;
  architecture?: ArchitectureHandoff | null;
  project_name: string;
  status: string;
  complexity?: { level: string; score?: number };
  execution_order: string[];
  tasks: ImplementationTask[];
  planning?: {
    title: string; edit_revision: number; source_current: boolean;
    validation: { ready: boolean; findings: Array<{ severity: string; code: string; message: string }> };
    scheduling_assumptions: string[]; work_packages: Array<{ id: string; name: string; task_ids: string[] }>;
    milestones: Array<{ id: string; name: string; task_ids: string[]; effort: { minimum_hours: number; maximum_hours: number } }>;
    dependencies: Array<{ id: string; name: string; type: string; source: string; impact: string; confirmation_status: string; task_ids: string[] }>;
    critical_path: { task_ids?: string[]; duration_hours?: number; bottlenecks?: Array<{ task_id: string; direct_dependents: number }> };
    risks: Array<{ id: string; description: string; category: string; likelihood: string; impact: string; severity: string; status: string; evidence: string; mitigation: string; owner?: string | null }>;
    review_note?: string | null; reviewer_id?: string | null; previous_plan_id?: string | null;
    change_impact?: Record<string, unknown>;
  };
};

export type AllocationDecision = {
  decision: "approved" | "rejected" | "modified";
  modified_resource_type?: string;
  modified_resource?: string;
  reason?: string;
};

export type OllamaModel = {
  name: string;
  size?: number;
  modified_at?: string;
  details?: Record<string, unknown>;
};

export type AgentExecution = {
  id: number;
  project_id: number;
  definition_id?: number;
  status: string;
  result?: unknown;
  failure_message?: string;
  failure_code?: string;
  cancellation_reason?: string;
  created_at?: string;
};

export type DeliveryStatus = {
  project_status?: string;
  configured: boolean;
  checks_current: boolean;
  source_revision?: string;
  checks: { passed: boolean; count: number; output: string; created_at: string; duration_seconds: number } | null;
  preview: { url: string; running: boolean; current: boolean } | null;
};

export type MCPServer = {
  id: number;
  name: string;
  transport: "stdio" | "streamable_http";
  enabled: boolean;
  command?: string | null;
  arguments?: string[];
  endpoint?: string | null;
  credential_reference?: string | null;
};

export type MCPTool = {
  name: string;
  description?: string;
  input_schema?: Record<string, unknown>;
};

export type BackgroundJob = {
  job_id: string;
  project_id: number;
  job_type: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  attempt_count: number;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  cancellation_requested: boolean;
  error?: string | null;
  generation?: {
    current_stage: string | null;
    sections: Record<string, { status: string; category?: string | null; issues?: string[]; reused: boolean; blocked_by: string[] }>;
    validation_status: "ready_for_review" | "needs_revision" | "checking" | "incomplete" | null;
    architecture_id: number | null;
  } | null;
};

export type AuditEvent = {
  id: number;
  project_id?: number | null;
  actor_type: string;
  actor_id?: string | null;
  category: string;
  action: string;
  entity_type?: string;
  entity_id?: string;
  changes?: unknown;
  correlation_id?: string;
  metadata?: Record<string, unknown>;
  occurred_at: string;
};

export type AIExecutionTrace = {
  metadata?: {
    selected_mode?: string;
    review_status?: string;
    fallback_reason?: string | null;
    processing_status?: string;
    human_review_required?: boolean;
  };
  execution_id: string;
  operation: string;
  provider: string;
  model_name: string;
  prompt_template?: string;
  prompt_version?: string;
  started_at: string;
  ended_at?: string;
  duration_ms?: number;
  input_tokens?: number;
  output_tokens?: number;
  response_status?: string;
  validation_status?: string;
  retry_count?: number;
  error_category?: string;
  error_message?: string;
};

export type EvaluationRun = {
  id: number;
  model_name: string;
  mode: string;
  total_cases: number;
  passed_cases: number;
  summary?: string | Record<string, unknown>;
  created_at: string;
};

export type EvaluationDetail = {
  id: number;
  model_name: string;
  mode: string;
  total_cases: number;
  passed_cases: number;
  summary?: string | Record<string, unknown>;
  results: Array<{
    case_id: string;
    status: string;
    checks: Record<string, boolean>;
    failure_category?: string;
  }>;
};

export type GovernancePermissions = {
  authenticated: boolean;
  authorization_enabled: boolean;
  actor_id?: string;
  projects?: Record<string, string[]>;
};

export type AIMode = "local" | "gemini" | "hybrid";

export type AISettings = {
  supported_modes: AIMode[];
  mode: AIMode;
  cloud_enabled: boolean;
  allow_cloud_fallback: boolean;
  allow_degraded: boolean;
  revision: number;
  can_manage: boolean;
  models: { ollama: string; gemini: string };
  human_review_required: boolean;
};

export type AISettingsUpdate = Pick<AISettings,
  "mode" | "cloud_enabled" | "allow_cloud_fallback" | "allow_degraded" | "revision"
> & { cloud_consent: boolean };

export type AIProviderStatus = {
  status: "available" | "unavailable" | "not_configured" | "disabled_by_policy";
  model: string;
  error_category?: string;
};

export type ProjectDecision = {
  id: number;
  project_id: number;
  analysis_id?: number | null;
  decision_type: string;
  description: string;
  reason?: string | null;
  decision_source: string;
  approval_status: string;
  impact?: string | null;
  related_requirement_codes: string[];
  change_payload?: Record<string, unknown> | null;
  reviewed_by?: string | null;
  review_note?: string | null;
  reviewed_at?: string | null;
  created_at: string;
};

export type RequirementChange = {
  change_type: string;
  description: string;
  significance: string;
  requires_approval: boolean;
  requirement_code?: string;
  related_requirement_codes?: string[];
};

export type RequirementChangeReport = {
  introduced: RequirementChange[];
  modified: RequirementChange[];
  removed: RequirementChange[];
  duplicates: RequirementChange[];
  conflicts: RequirementChange[];
  affected_dependencies: RequirementChange[];
};

export type KnowledgeEvidence = {
  finding_id: string;
  project_id: number;
  analysis_id?: number | null;
  requirement_id?: number | null;
  decision_id?: number | null;
  category: string;
  description: string;
  source_type: string;
  source_reference?: string;
  evidence?: string;
  confidence?: number;
  model_name?: string;
  created_at: string;
};

// ─── Structured API Error ─────────────────────────────────────────────────────

export class ApiError extends Error {
  status: number;
  /** Raw detail value from the response body */
  detail: unknown;
  /** Flat list of blocker/validation strings extracted from detail */
  blockers: string[];
  kind: "http" | "network" | "timeout";

  constructor(status: number, detail: unknown, kind: "http" | "network" | "timeout" = "http") {
    const blockers = extractBlockers(detail);
    const message =
      blockers.length > 0
        ? blockers[0]
        : typeof detail === "string"
        ? detail
        : `Request failed (${status})`;
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.blockers = blockers;
    this.kind = kind;
  }
}

function extractBlockers(detail: unknown): string[] {
  const messages: string[] = [];
  const visit = (value: unknown): void => {
    if (typeof value === "string") {
      if (value.trim()) messages.push(value);
      return;
    }
    if (Array.isArray(value)) {
      value.forEach(visit);
      return;
    }
    if (!value || typeof value !== "object") return;

    const item = value as Record<string, unknown>;
    if (typeof item.msg === "string") {
      const location = Array.isArray(item.loc) ? item.loc.map(String).join(" → ") : "";
      messages.push(location ? `${location}: ${item.msg}` : item.msg);
      return;
    }
    if (typeof item.message === "string" && (item.code || item.path || item.requirement_ids)) {
      const path = typeof item.path === "string" ? `${item.path}: ` : "";
      const code = typeof item.code === "string" ? `[${item.code}] ` : "";
      messages.push(`${path}${code}${item.message}`);
      return;
    }

    for (const key of ["submission_blockers", "approval_blockers", "blockers", "errors", "warnings", "validation"]) {
      if (item[key] !== undefined) visit(item[key]);
    }
    if (messages.length === 0 && typeof item.message === "string") messages.push(item.message);
    if (messages.length === 0 && typeof item.detail === "string") messages.push(item.detail);
  };
  visit(detail);
  return [...new Set(messages)];
}

// ─── Core fetch wrapper ───────────────────────────────────────────────────────

export const API_TIMEOUT_MS = 300_000;
const ARCHITECTURE_GENERATION_TIMEOUT_MS = 330_000;

export async function api<T>(path: string, init: RequestInit = {}, timeoutMs = API_TIMEOUT_MS): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const controller = new AbortController();
  let timedOut = false;
  const timeout = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const abortFromCaller = () => controller.abort(init.signal?.reason);
  if (init.signal?.aborted) abortFromCaller();
  else init.signal?.addEventListener("abort", abortFromCaller, { once: true });

  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      ...init,
      headers,
      credentials: "same-origin",
      signal: controller.signal,
    });
  } catch (error) {
    const message = timedOut
      ? "The request timed out. Check the latest workflow status before retrying."
      : error instanceof Error && error.message
        ? error.message
        : "The API could not be reached. Check the connection and try again.";
    throw new ApiError(0, message, timedOut ? "timeout" : "network");
  } finally {
    clearTimeout(timeout);
    init.signal?.removeEventListener("abort", abortFromCaller);
  }

  if (!response.ok) {
    const body = await response.clone().json().catch(async () => await response.text().catch(() => ""));
    const detail = body && typeof body === "object" && "detail" in body
      ? (body as { detail: unknown }).detail
      : body || `Request failed with HTTP ${response.status}`;
    throw new ApiError(response.status, detail);
  }

  return response.status === 204 ? (undefined as T) : (response.json() as Promise<T>);
}

export const post = <T>(path: string, body?: unknown, timeoutMs?: number): Promise<T> =>
  api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) }, timeoutMs);

// ─── Workspace API ────────────────────────────────────────────────────────────

export const workspaceApi = {
  list: (id: number) =>
    api<{ project_id: number; files: WorkspaceEntry[] }>(`/projects/${id}/workspace/files`),
  read: (id: number, path: string) =>
    api<{ path: string; content: string; size: number }>(
      `/projects/${id}/workspace/file?path=${encodeURIComponent(path)}`
    ),
  save: (id: number, path: string, content: string) =>
    api<unknown>(`/projects/${id}/workspace/file?path=${encodeURIComponent(path)}`, {
      method: "PUT",
      body: JSON.stringify({ content }),
    }),
  createFile: (id: number, path: string, content = "") =>
    post<unknown>(`/projects/${id}/workspace/file`, { path, content }),
  createFolder: (id: number, path: string) =>
    post<unknown>(`/projects/${id}/workspace/folder`, { path }),
  deleteFile: (id: number, path: string) =>
    api<void>(`/projects/${id}/workspace/file?path=${encodeURIComponent(path)}`, {
      method: "DELETE",
    }),
};

// ─── ORBIT API ────────────────────────────────────────────────────────────────

export const orbitApi = {
  projectChat: (id: number, message: string, history: ProjectChatTurn[], signal?: AbortSignal) =>
    api<ProjectChatResponse>(`/projects/${id}/chat`, {
      method: "POST", body: JSON.stringify({ message, history }), signal,
    }),
  // Projects & Intake
  projects: () => api<Project[]>("/projects/"),
  project: (id: number) => api<Project>(`/projects/${id}`),
  createProject: (d: object) => post<Project>("/projects/", d),
  createIntake: (data: IntakeSubmission) => post<IntakeSnapshot>("/projects/intakes", data),
  intake: (id: number) => api<IntakeSnapshot>(`/projects/${id}/intake`),
  intakeHistory: (id: number, before?: number) =>
    api<IntakeSnapshot[]>(`/projects/${id}/intake/history${before ? `?before=${before}` : ""}`),
  analyzeIntake: (id: number, version: number) =>
    post<IntakeSnapshot>(`/projects/${id}/intake/analyze`, { expected_version: version }),
  editIntake: (id: number, version: number, fields: IntakeFields) =>
    api<IntakeSnapshot>(`/projects/${id}/intake`, {
      method: "PUT", body: JSON.stringify({ expected_version: version, fields }),
    }),
  answerIntake: (id: number, version: number, topic: string, action: "answer" | "defer" | "reopen", answer?: string) =>
    post<IntakeSnapshot>(`/projects/${id}/intake/questions/${encodeURIComponent(topic)}`, {
      expected_version: version, action, answer,
    }),
  decideIntakeSuggestion: (id: number, version: number, field: IntakeField, text: string, action: "accept" | "reject") =>
    post<IntakeSnapshot>(`/projects/${id}/intake/suggestions`, {
      expected_version: version, field, text, action,
    }),
  reviewIntake: (id: number, version: number) =>
    post<IntakeSnapshot>(`/projects/${id}/intake/review`, { expected_version: version }),
  confirmIntake: (id: number, version: number) =>
    post<IntakeSnapshot>(`/projects/${id}/intake/confirm`, { expected_version: version }),

  // Analysis / Specification
  analyze: (id: number) => post<unknown>(`/projects/${id}/analyze`, {}),
  requirements: (id: number, includeSuperseded = false) =>
    api<Requirement[]>(`/projects/${id}/requirements${includeSuperseded ? "?include_superseded=true" : ""}`),
  createRequirement: (id: number, data: RequirementCreate) =>
    post<Requirement>(`/projects/${id}/requirements`, data),
  generateAcceptanceCriteria: (projectId: number, requirementCode: string) =>
    post<AcceptanceCriteriaDraft>(
      `/projects/${projectId}/requirements/${encodeURIComponent(requirementCode)}/acceptance-criteria/generate`,
      {},
    ),
  requirementDetail: (id: number) =>
    api<Requirement>(`/requirements/${id}`),
  requirementsEngineering: (id: number) => api<RequirementsEngineering>(`/projects/${id}/requirements/engineering`),
  reviseRequirement: (id: number, data: RequirementRevision) => api<Requirement>(`/requirements/${id}`, {
    method: "PATCH", body: JSON.stringify(data),
  }),
  mergeRequirements: (id: number, duplicateId: number, revision: string, duplicateRevision: string) =>
    post<Requirement>(`/requirements/${id}/merge`, {
      expected_revision: revision, duplicate_revision: duplicateRevision, duplicate_id: duplicateId,
    }),
  addRequirementDependency: (id: number, target: number) =>
    post<unknown>(`/requirements/${id}/dependencies?depends_on_requirement_id=${target}`),
  removeRequirementDependency: (id: number, edge: number) =>
    api<void>(`/requirements/${id}/dependencies/${edge}`, { method: "DELETE" }),

  clarifications: (id: number) => api<Clarification[]>(`/projects/${id}/clarifications`),
  createClarification: (id: number, data: ClarificationCreate) =>
    post<Clarification>(`/projects/${id}/clarifications`, data),
  answerClarification: (id: number, answer: string) =>
    post<Clarification>(`/clarifications/${id}/answer`, { answer }),
  reviseClarification: (id: number, action: "defer" | "reopen", reason: string) =>
    api<Clarification>(`/clarifications/${id}`, { method: "PATCH", body: JSON.stringify({ action, reason }) }),

  specifications: (id: number) =>
    api<SpecificationVersion[]>(`/projects/${id}/specifications/history`),
  latestSpecification: (id: number) =>
    api<SpecificationVersion>(`/projects/${id}/specifications/latest`),
  analysis: (id: number) => api<{ analysis_result: Record<string, unknown> }>(`/analyses/${id}`),
  generateSpecification: (id: number) =>
    post<SpecificationVersion>(`/projects/${id}/specifications/generate`, {}),
  updateSpecificationDraft: (
    id: number,
    specId: number,
    analysis: Record<string, unknown>,
    decisions: SpecificationSuggestionDecision[] = [],
    reviewNotes?: string,
  ) =>
    api<SpecificationVersion>(`/projects/${id}/specifications/${specId}`, {
      method: "PUT",
      body: JSON.stringify({
        analysis,
        decisions,
        review_notes: reviewNotes,
      }),
    }),
  questions: (id: number) =>
    api<{ questions: any[] }>(`/projects/${id}/questions`).then((result) => result.questions),
  classification: (id: number) =>
    api<any>(`/projects/${id}/classification`),
  submitSpecification: (projectId: number, analysisId: number, review_note?: string) =>
    post<SpecificationVersion>(`/projects/${projectId}/specifications/${analysisId}/submit`, { review_note }),
  approveSpecification: (projectId: number, analysisId: number, review_note?: string) =>
    post<SpecificationVersion>(`/projects/${projectId}/specifications/${analysisId}/approve`, { review_note }),
  rejectSpecification: (projectId: number, analysisId: number, review_note: string) =>
    post<SpecificationVersion>(`/projects/${projectId}/specifications/${analysisId}/reject`, {
      review_note,
    }),

  // Architecture
  architectures: (id: number) => api<Architecture[]>(`/projects/${id}/architectures`),
  latestArchitecture: (id: number) => api<Architecture>(`/projects/${id}/architectures/latest`),
  architectureHandoff: (id: number) =>
    api<{ required: boolean; source_specification_id: number | null; architecture: ArchitectureHandoff | null }>(
      `/projects/${id}/architectures/planning-handoff`
    ),
  architectureValidation: (architectureId: number) =>
    api<ArchitectureValidation>(`/architectures/${architectureId}/validation`),
  architectureVisualizations: (architectureId: number, viewId?: string, signal?: AbortSignal) => {
    const query = viewId ? `?view_id=${encodeURIComponent(viewId)}` : "";
    return api<ArchitectureVisualizationResponse>(`/architectures/${architectureId}/visualizations${query}`, { signal });
  },
  generateArchitecture: (id: number) =>
    // Give the provider's five-minute timeout time to reach the browser as a server error.
    post<Architecture>(`/projects/${id}/architectures/generate`, {}, ARCHITECTURE_GENERATION_TIMEOUT_MS),
  architectureGeneration: (id: number, signal?: AbortSignal) =>
    api<BackgroundJob | null>(`/projects/${id}/architectures/generation`, { signal }),
  queueArchitecture: (id: number, resumeJobId?: string) =>
    post<BackgroundJob>(`/projects/${id}/architectures/generation`, { resume_job_id: resumeJobId }),
  reviseArchitecture: (architectureId: number, data: { change_summary: string; architecture?: Record<string, unknown> }) =>
    post<Architecture>(`/architectures/${architectureId}/revise`, data),
  submitArchitecture: (id: number, note?: string) => post<Architecture>(`/architectures/${id}/submit`, { review_note: note }),
  approveArchitecture: (id: number, note?: string) => post<Architecture>(`/architectures/${id}/approve`, { review_note: note }),
  rejectArchitecture: (id: number, review_note: string) =>
    post<Architecture>(`/architectures/${id}/reject`, { review_note }),

  // Planning & Allocation
  plans: (id: number) => api<ImplementationPlan[]>(`/projects/${id}/allocation-plans`),
  createPlan: (id: number, architectureId?: number) =>
    post<ImplementationPlan>(`/projects/${id}/allocation-plan`, { architecture_id: architectureId }),
  allocationHandoff: (id: number) => api<{ required: boolean; plan: ImplementationPlan | null }>(`/projects/${id}/allocation-handoff`),
  editPlan: (id: number, planId: string, data: Record<string, unknown>) => api<ImplementationPlan>(`/projects/${id}/implementation-plans/${planId}`, { method: "PATCH", body: JSON.stringify(data) }),
  reviewPlan: (id: number, planId: string, action: "submit" | "approve" | "reject", expected_revision: number, note?: string) =>
    post<ImplementationPlan>(`/projects/${id}/implementation-plans/${planId}/${action}`, { expected_revision, note }),
  models: () => api<{ models: OllamaModel[] }>("/models").then((result) => result.models),
  decideTaskAllocation: (projectId: number, taskId: string, decision: AllocationDecision) =>
    api<any>(`/projects/${projectId}/allocation-plan/tasks/${encodeURIComponent(taskId)}/decision`, {
      method: "PATCH",
      body: JSON.stringify({
        status: decision.decision === "rejected" ? "rejected" : "approved",
        resource_type: decision.decision === "modified" ? decision.modified_resource_type : undefined,
        resource: decision.decision === "modified" ? decision.modified_resource : undefined,
        reason: decision.reason,
      }),
    }),
  taskAllocationHistory: (projectId: number, planId: string, taskCode: string) =>
    api<any[]>(`/projects/${projectId}/allocation-plans/${encodeURIComponent(planId)}/tasks/${encodeURIComponent(taskCode)}/history`),

  // Workforce scheduling and human assignment lifecycle
  workforceSummary: (projectId: number) => api<WorkforceSummary>(`/projects/${projectId}/workforce/summary`),
  workforceEmployees: (projectId: number) => api<WorkforceEmployee[]>(`/projects/${projectId}/workforce/employees`),
  createWorkforceEmployee: (projectId: number, body: Pick<WorkforceEmployee, "name" | "skills"> & Partial<WorkforceEmployee>) =>
    post<{ employee_id: number; employee: WorkforceEmployee }>(`/projects/${projectId}/workforce/employees`, body),
  workforceDirectory: () => api<WorkforceEmployee[]>("/workforce/employees"),
  createDirectoryEmployee: (body: { name: string; email?: string; actor_id?: string; role?: string; skills: string[]; skill_proficiency?: Record<string, number>; relevant_experience_years?: number | null; weekly_capacity: number; active: boolean }) =>
    post<WorkforceEmployee>("/workforce/employees", body),
  updateDirectoryEmployee: (employeeId: number, body: Partial<Pick<WorkforceEmployee, "name" | "email" | "actor_id" | "role" | "relevant_experience_years" | "weekly_capacity" | "active">>) =>
    api<WorkforceEmployee>(`/workforce/employees/${employeeId}`, { method: "PATCH", body: JSON.stringify(body) }),
  updateDirectoryEmployeeSkills: (employeeId: number, skills: string[], skill_proficiency: Record<string, number>) =>
    api<WorkforceEmployee>(`/workforce/employees/${employeeId}/skills`, { method: "PUT", body: JSON.stringify({ skills, skill_proficiency }) }),
  workforceEmployeeProjects: (employeeId: number) => api<Array<{ project_id: number }>>(`/workforce/employees/${employeeId}/projects`),
  workforceEmployeeHistory: (employeeId: number) => api<Array<{ assignment_id: number; project_id: number; task_code: string; task_title: string; status: string; progress_percent: number; start_date: string; end_date: string }>>(`/workforce/employees/${employeeId}/assignments`),
  addWorkforceMember: (projectId: number, employeeId: number) => post<unknown>(`/projects/${projectId}/workforce/employees/${employeeId}/membership`, {}),
  removeWorkforceMember: (projectId: number, employeeId: number) => api<unknown>(`/projects/${projectId}/workforce/employees/${employeeId}/membership`, { method: "DELETE" }),
  workforceLeave: (projectId: number, employeeId: number) => api<WorkforceLeave[]>(`/projects/${projectId}/workforce/employees/${employeeId}/leave`),
  createWorkforceLeave: (projectId: number, employeeId: number, body: { start_date: string; end_date: string; reason: string }) =>
    post<{ leave_id: number; status: string }>(`/projects/${projectId}/workforce/employees/${employeeId}/leave`, body),
  updateWorkforceLeave: (projectId: number, employeeId: number, leaveId: number, body: Partial<{ start_date: string; end_date: string; reason: string }>) =>
    api<WorkforceLeave>(`/projects/${projectId}/workforce/employees/${employeeId}/leave/${leaveId}`, { method: "PATCH", body: JSON.stringify(body) }),
  cancelWorkforceLeave: (projectId: number, employeeId: number, leaveId: number, reason: string) =>
    post<{ id: number; status: string }>(`/projects/${projectId}/workforce/employees/${employeeId}/leave/${leaveId}/cancel`, { reason }),
  workforceAssignments: (projectId: number) => api<WorkforceAssignment[]>(`/projects/${projectId}/workforce/assignments`),
  workforceProposals: (projectId: number) => api<WorkforceAssignment[]>(`/projects/${projectId}/workforce/proposals`),
  proposeWorkforceAssignment: (projectId: number, taskId: number, body: { employee_id: number; start_date: string; end_date: string; estimated_hours: number }) =>
    post<WorkforceAssignment>(`/projects/${projectId}/workforce/tasks/${taskId}/proposals`, body),
  reviewWorkforceProposal: (projectId: number, assignmentId: number, action: "approve" | "reject", reason: string, capacity_override_reason?: string) =>
    post<WorkforceAssignment>(`/projects/${projectId}/workforce/assignments/${assignmentId}/allocation-${action}`, { reason, capacity_override_reason }),
  workforceStage7Handoff: (projectId: number) => api<{ project_id: number; plan_id: string; plan_version: number; assignments: Array<{ assignment_id: number; task_id: number; task_code: string; resource_id: number; resource_type: "human"; approval_status: string; execution_readiness: { ready: boolean; state: string } }>; execution_started: false; autonomous_execution_enabled: false }>(`/projects/${projectId}/workforce/stage7-handoff`),
  workforceAssignmentHistoryList: (projectId: number) => api<WorkforceAssignment[]>(`/projects/${projectId}/workforce/assignments/history`),
  myWorkforceAssignments: (projectId: number) => api<WorkforceAssignment[]>(`/projects/${projectId}/workforce/my-assignments`),
  workforcePlans: (projectId: number) => api<ImplementationPlan[]>(`/projects/${projectId}/allocation-plans`),
  workforceRecommendations: (projectId: number, taskId: number, body: { start_date: string; end_date: string; estimated_hours: number }) =>
    post<WorkforceRecommendation[]>(`/projects/${projectId}/workforce/tasks/${taskId}/recommendations`, body),
  assignWorkforceTask: (projectId: number, taskId: number, body: { employee_id: number; start_date: string; end_date: string; estimated_hours: number }) =>
    post<WorkforceAssignment>(`/projects/${projectId}/workforce/tasks/${taskId}/assign`, body),
  startWorkforceAssignment: (projectId: number, assignmentId: number) =>
    post<WorkforceAssignment>(`/projects/${projectId}/workforce/assignments/${assignmentId}/start`, {}),
  updateWorkforceProgress: (projectId: number, assignmentId: number, progress_percent: number, note: string, actual_hours?: number) =>
    api<WorkforceAssignment>(`/projects/${projectId}/workforce/assignments/${assignmentId}/progress`, { method: "PATCH", body: JSON.stringify({ progress_percent, note, actual_hours }) }),
  submitWorkforceAssignment: (projectId: number, assignmentId: number) =>
    post<WorkforceAssignment>(`/projects/${projectId}/workforce/assignments/${assignmentId}/submit`, {}),
  reviewWorkforceAssignment: (projectId: number, assignmentId: number, action: "approve" | "request-changes", reason: string) =>
    post<WorkforceAssignment>(`/projects/${projectId}/workforce/assignments/${assignmentId}/${action}`, { reason }),
  workforceHistory: (projectId: number, assignmentId: number) =>
    api<WorkforceEvent[]>(`/projects/${projectId}/workforce/assignments/${assignmentId}/history`),
  reportWorkforceBlocker: (projectId: number, assignmentId: number, description: string) =>
    post<WorkforceAssignment>(`/projects/${projectId}/workforce/assignments/${assignmentId}/blocker`, { description }),
  resolveWorkforceBlocker: (projectId: number, assignmentId: number, reason: string) =>
    post<WorkforceAssignment>(`/projects/${projectId}/workforce/assignments/${assignmentId}/resolve-blocker`, { reason }),
  cancelWorkforceAssignment: (projectId: number, assignmentId: number, reason: string) =>
    post<unknown>(`/projects/${projectId}/workforce/assignments/${assignmentId}/cancel`, { reason }),
  reassignWorkforceAssignment: (projectId: number, assignmentId: number, body: { employee_id: number; start_date: string; end_date: string; estimated_hours: number; reason: string }) =>
    post<WorkforceAssignment>(`/projects/${projectId}/workforce/assignments/${assignmentId}/reassign`, body),
  // Agents
  deliveryStatus: (id: number) => api<DeliveryStatus>(`/projects/${id}/development/delivery`),
  finishProject: (id: number) => post<DeliveryStatus>(`/projects/${id}/development/complete`, {}),
  runProjectChecks: (id: number) => post<DeliveryStatus>(`/projects/${id}/development/checks`, {}),
  startProjectPreview: (id: number) => post<DeliveryStatus>(`/projects/${id}/development/preview/start`, {}),
  stopProjectPreview: (id: number) => post<DeliveryStatus>(`/projects/${id}/development/preview/stop`, {}),
  createArchitectureDraft: (id: number, architecture: Record<string, unknown>, revision_summary: string) =>
    post<Architecture>(`/projects/${id}/architectures/drafts`, { architecture, revision_summary }),
  codingRuns: (id: number) => api<AgentExecution[]>(`/projects/${id}/development/coding-runs`),
  startCoding: (id: number, task: string, files: string[], model?: string) =>
    post<AgentExecution>(`/projects/${id}/development/coding-runs`, { task, files, model }),
  applyCoding: (id: number, executionId: number) =>
    post<AgentExecution>(`/projects/${id}/development/coding-runs/${executionId}/apply`, {}),
  agentExecutions: (id: number) =>
    api<AgentExecution[]>(`/projects/${id}/agents/executions`),
  startAgent: (id: number, options: { mode?: "deterministic" | "llm"; input?: Record<string, unknown> } = {}) =>
    post<AgentExecution>(`/projects/${id}/agents/project-planner/executions`, {
      mode: options.mode ?? "deterministic",
      input: options.input ?? {},
    }),
  approveAgent: (projectId: number, executionId: number) =>
    post<AgentExecution>(`/projects/${projectId}/agents/executions/${executionId}/approve`, {}),
  cancelAgent: (projectId: number, executionId: number, reason?: string) =>
    post<AgentExecution>(`/projects/${projectId}/agents/executions/${executionId}/cancel`, {
      reason,
    }),

  // MCP
  mcpServers: (id: number) => api<MCPServer[]>(`/projects/${id}/mcp-servers`),
  createMcpServer: (id: number, d: object) => post<MCPServer>(`/projects/${id}/mcp-servers`, d),
  mcpHealth: (projectId: number, serverId: number) =>
    api<{ status: string; detail?: string }>(`/projects/${projectId}/mcp-servers/${serverId}/health`),
  toggleMcpServer: (projectId: number, serverId: number, enabled: boolean) =>
    api<MCPServer>(`/projects/${projectId}/mcp-servers/${serverId}`, {
      method: "PATCH",
      body: JSON.stringify({ enabled }),
    }),
  mcpTools: (projectId: number, serverId: number) =>
    api<MCPTool[]>(`/projects/${projectId}/mcp-servers/${serverId}/tools`),
  invokeMcpTool: (projectId: number, serverId: number, toolName: string, args: Record<string, unknown> = {}) =>
    post<any>(`/projects/${projectId}/mcp-servers/${serverId}/tools/${encodeURIComponent(toolName)}`, {
      arguments: args,
    }),

  // Background Jobs
  jobs: (projectId: number) => api<BackgroundJob[]>(`/projects/${projectId}/jobs`),
  job: (projectId: number, jobId: string) => api<BackgroundJob>(`/projects/${projectId}/jobs/${jobId}`),
  createJob: (projectId: number, input: { context?: string; audience?: "beginner" | "professional" } = {}) =>
    post<BackgroundJob>(`/projects/${projectId}/jobs`, {
      job_type: "project_analysis",
      input,
    }),
  cancelJob: (projectId: number, jobId: string) =>
    post<BackgroundJob>(`/projects/${projectId}/jobs/${jobId}/cancel`, {}),
  jobResult: (projectId: number, jobId: string) =>
    api<any>(`/projects/${projectId}/jobs/${jobId}/result`),

  // Reliability & Observability
  activity: (projectId: number, category?: string) =>
    api<AuditEvent[]>(`/projects/${projectId}/activity${category ? `?category=${encodeURIComponent(category)}` : ""}`),
  aiExecutions: (projectId: number) =>
    api<AIExecutionTrace[]>(`/projects/${projectId}/ai-executions`),
  knowledgeEvidence: (projectId: number) =>
    api<KnowledgeEvidence[]>(`/projects/${projectId}/knowledge/evidence`),

  // Governance
  permissions: () => api<GovernancePermissions>("/governance/permissions"),
  aiSettings: () => api<AISettings>("/ai/settings"),
  aiProviders: () => api<Record<"ollama" | "gemini", AIProviderStatus>>("/ai/providers"),
  updateAISettings: (data: AISettingsUpdate) => api<AISettings>("/ai/settings", {
    method: "PUT", body: JSON.stringify(data),
  }),

  // Evaluations
  evaluations: () => api<EvaluationRun[]>("/evaluations/runs"),
  evaluationDetail: (runId: number) => api<EvaluationDetail>(`/evaluations/runs/${runId}`),
  runEvaluation: () => post<EvaluationRun>("/evaluations/runs", {}),

  // Project Intelligence
  intelligenceContext: (projectId: number) =>
    api<any>(`/projects/${projectId}/intelligence/context`),
  intelligenceDecisions: (projectId: number) =>
    api<ProjectDecision[]>(`/projects/${projectId}/intelligence/decisions`),
  createDecision: (projectId: number, data: object) =>
    post<ProjectDecision>(`/projects/${projectId}/intelligence/decisions`, data),
  reviewDecision: (projectId: number, decisionId: number, data: { approval_status: "approved" | "rejected"; review_note?: string }) =>
    api<ProjectDecision>(`/projects/${projectId}/intelligence/decisions/${decisionId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  intelligenceChanges: (projectId: number) =>
    api<RequirementChangeReport>(`/projects/${projectId}/intelligence/changes`),
  refreshIntelligence: (projectId: number, data?: object) =>
    post<any>(`/projects/${projectId}/intelligence/refresh`, data || {}),
};
