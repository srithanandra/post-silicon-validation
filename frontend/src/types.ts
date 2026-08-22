export interface TargetInfo {
  name: string;
  family: string;
  reference: string;
  core: string;
  max_clock: string;
  flash: string;
  ram: string;
  package: string;
  peripheral_count: number;
}

export interface Document {
  id?: string;
  name: string;
  size: string;
  uploaded_at?: string;
}

export interface IdentifiedPeripheral {
  name: string;
  description: string;
  base: string;
}

export interface RegisterEntry {
  name: string;
  description: string;
  address: string;
}

export interface ProjectGroup {
  id: string;
  name: string;
  check_count: number;
}

export interface Project {
  id: string;
  name: string;
  target: TargetInfo;
  summary: string;
  memory: {
    flash_base: string;
    flash_size: string;
    sram_base: string;
    sram_size: string;
  };
  documents: Document[];
  identified_peripherals: IdentifiedPeripheral[];
  register_map: RegisterEntry[];
  groups: ProjectGroup[];
  category_tags?: { label: string; count: number }[];
  planned_cases?: number;
  has_draft?: boolean;
  draft_checks?: number;
}

export interface DeviceStatus {
  probe_found: boolean;
  connected: boolean;
  probe_label: string;
  unique_id: string | null;
  board: string | null;
  serial: string | null;
  target_type: string | null;
  message: string;
  device_count: number;
}

export interface DraftModelInfo {
  exists: boolean;
  target?: string;
  groups?: number;
  checks?: number;
}

export interface PeripheralStats {
  has_report: boolean;
  total: number;
  passed: number;
  failed: number;
  skipped: number;
  not_run: number;
  coverage: number;
  success_rate: number;
  overall: string | null;
  results?: CheckResult[];
}

export interface PeripheralItem {
  id: string;
  name: string;
  bus: string;
  check_count: number;
  group_id: string | null;
}

export interface PeripheralCategory {
  category: string;
  color: string;
  items: PeripheralItem[];
}

export interface PinConfig {
  signal: string;
  pin: string;
  mode: string;
}

export interface FeatureCard {
  title: string;
  description: string;
}

export interface CoverageItem {
  label: string;
  percent: number;
}

export interface PeripheralDetail extends PeripheralItem {
  category: string;
  color: string;
  instance: string;
  base_address: string;
  clock: string;
  modes: string;
  roles: string;
  pins: PinConfig[];
  features: FeatureCard[];
  coverage_items: CoverageItem[];
  stats?: PeripheralStats;
}

export interface CheckResult {
  check_id: string;
  name: string;
  group: string;
  status: "PASS" | "FAIL" | "INDETERMINATE";
  expected: string;
  actual: number | null;
  actual_hex: string | null;
  citation: string;
  detail: string | null;
}

export interface ValidationReport {
  schema: string;
  generated_utc: string;
  probe: string | null;
  target: { name: string; family: string; reference: string };
  summary: {
    total: number;
    PASS: number;
    FAIL: number;
    INDETERMINATE: number;
    overall: string;
  };
  results: CheckResult[];
  report_files?: { json: string; markdown: string };
}

export interface ReportSummary {
  filename: string;
  generated_utc: string;
  target: string;
  overall: string;
  total: number;
  pass: number;
  fail: number;
}

export type RunStatus =
  | "PENDING"
  | "PLANNING"
  | "RUNNING"
  | "WAITING_APPROVAL"
  | "DONE"
  | "FAILED"
  | "CANCELLED";

export type StepStatus =
  | "QUEUED"
  | "RUNNING"
  | "WAITING_APPROVAL"
  | "SUCCEEDED"
  | "FAILED"
  | "SKIPPED"
  | "ROLLED_BACK";

export interface StepSpec {
  seq: number;
  id: string;
  agent_name: string;
  params: Record<string, unknown>;
  depends_on: string[];
  needs_approval: boolean;
}

export interface Plan {
  run_id: string;
  intent: string;
  category: string;
  steps: StepSpec[];
}

export interface StepRecord {
  id: string;
  run_id: string;
  seq: number;
  agent_name: string;
  status: StepStatus;
  params: Record<string, unknown>;
  depends_on: string[];
  input_refs: string[];
  output_refs: string[];
  summary: string | null;
  error: string | null;
  needs_approval: boolean;
  approved_by: string | null;
  approved_utc: string | null;
  started_utc: string | null;
  finished_utc: string | null;
}

export interface RunRecord {
  id: string;
  project_id: string;
  intent: string;
  status: RunStatus;
  plan_json?: string | Plan | null;
  current_step_id: string | null;
  error: string | null;
  created_utc: string;
  updated_utc: string;
  steps?: StepRecord[];
}

export interface RunEvent {
  id: number;
  run_id: string;
  kind: string;
  payload: Record<string, unknown>;
}

export interface LessonEvidence {
  check_id?: string;
  citation?: string;
}

export interface Lesson {
  schema?: string;
  id: string;
  status: "draft" | "approved" | string;
  created_utc?: string;
  approved_utc?: string;
  title: string;
  symptom: string;
  root_cause_hypothesis: string;
  evidence: LessonEvidence[];
  recommendation: string;
  scope: string;
  confidence: number;
  tags: string[];
  run_id?: string | null;
}

export interface MemoryEntry {
  run_id: string;
  generated_utc?: string;
  overall?: string;
  failures?: number;
}

export interface KnowledgeHit {
  source: string;
  namespace?: string;
  text: string;
  citation?: string;
  score?: number;
}

export interface KnowledgeSearchResult {
  results: KnowledgeHit[];
  context: string;
}

export interface FixProposalSummary {
  id: string;
  status: string;
  target: string;
  created_utc?: string;
  rationale?: string;
  targeted_check_ids?: string[];
}

export interface FixProposal extends FixProposalSummary {
  schema?: string;
  citations?: string[];
  previously_passing_ids?: string[];
  diff?: string;
  proposed_yaml?: string;
  apply_result?: Record<string, unknown> | null;
}

export interface ApplyResult {
  status?: string;
  rolled_back?: boolean;
  reason?: string;
  [key: string]: unknown;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  intent?: string;
  args?: Record<string, unknown>;
  needs_confirmation?: boolean;
  ts?: string;
}

export interface ChatTurn {
  session_id: string;
  reply: string;
  intent: string;
  args: Record<string, unknown>;
  needs_confirmation: boolean;
  messages: ChatMessage[];
}

export interface ChatSession {
  id: string;
  created_utc?: string;
  updated_utc?: string;
  messages: ChatMessage[];
}

export interface StartRunResult {
  run_id: string;
  status: RunStatus;
  plan: Plan;
}

export interface AgentInfo {
  name: string;
  kind?: string;
  description?: string;
  [key: string]: unknown;
}
