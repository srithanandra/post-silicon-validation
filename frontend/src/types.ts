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
