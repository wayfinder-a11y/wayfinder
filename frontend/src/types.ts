export type PersonaId =
  | "screen_reader"
  | "low_vision"
  | "color_blind"
  | "tunnel_vision"
  | "deaf_hard_of_hearing"
  | "motor_tremor"
  | "switch_access"
  | "voice_control"
  | "photosensitive_epilepsy"
  | "cognitive_dyslexia"
  | "vestibular_motion"
  | "magnifier_reflow";

export type PersonaCategory = "vision" | "hearing" | "motor" | "cognitive";

export type VisionField = "tunnel" | "central";
export type ColorVisionMode = "deuteranopia" | "protanopia" | "tritanopia";

export type DeviceProfile = "desktop" | "mobile";

export interface AuthConfig {
  headers: Record<string, string>;
  basic_username: string;
  basic_password: string;
  cookie_header: string;
  local_storage: Record<string, string>;
  session_storage: Record<string, string>;
  secrets: Record<string, string>;
}

export type PhaseId = "idle" | "experience" | "heal" | "verify" | "complete";

export type StudioMode = "feel" | "audit";

export interface DemoPreset {
  id: string;
  title: string;
  url: string;
  default_goal: string;
  recommended_persona: PersonaId;
  tagline: string;
  known_barriers_hint: string[];
  demo_file?: string | null;
}

export interface PersonaOption {
  id: PersonaId;
  category: PersonaCategory;
  label: string;
  short_label: string;
  description: string;
  who_it_helps: string;
  try_it_prompt: string;
  wcag_focus: string[];
  simulation_badge: string;
}

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface Point {
  x: number;
  y: number;
}

export interface SurgeryPin {
  id: string;
  selector: string;
  label: string;
  wcag?: string;
  rect: Rect;
  tone?: "finding" | "note"; // a barrier that is still open, or a note of the lens; without a tone, the pin shows a repair
}

export interface OverlayTelemetry {
  persona: PersonaId;
  phase: PhaseId;
  focused_rect?: Rect | null;
  a11y_announcement?: string;
  /** A problem of the focused element. It is shown, and the voice does not say it. */
  a11y_note?: string;
  focus_trail?: Point[];
  cursor_pos?: Point | null;
  intended_pos?: Point | null;
  undersized_rect?: Rect | null;
  surgery_pins?: SurgeryPin[];
  flash_areas?: { rect: Rect; rate: number }[];
}

export interface DecisionMetrics {
  is_focus_trapped: number;
  missing_accessible_name: number;
  target_unusable: number;
  goal_completed: number;
  barrier_severity: number;
  primary_barrier_type: string;
  confidence: number;
  latency_ms: number;
  model: string;
}

export interface BarrierItem {
  id: string;
  title: string;
  wcag_criterion: string;
  severity: "critical" | "serious" | "moderate";
  selector: string;
  explanation: string;
  fix_label: string;
}

export interface PatchProposal {
  summary: string;
  expected_impact: string;
  barriers: BarrierItem[];
  css_patch: string;
  js_patch: string;
  unified_diff: string;
  pr_title: string;
  pr_body: string;
  self_check_passed: boolean;
  self_check_notes: string;
}

/** What happened in one try of the task. */
export interface PassResult {
  status: "blocked" | "completed" | "error";
  steps: number;
  reason: string;
}

export interface RunSummary {
  before_stops?: string[];
  after_stops?: string[];
  before_status: "blocked" | "completed" | "error";
  after_status: "completed" | "blocked" | "skipped" | "error";
  before_steps: number;
  after_steps: number;
  before_note?: string;
  after_note?: string;
  barriers_fixed: number;
  wcag_criteria_fixed: string[];
  before_goal_confidence: number;
  after_goal_confidence: number;
  before_issues_count?: number;
  after_issues_count?: number;
  resolved_issues_count?: number;
  before_issues_by_kind?: Record<string, number>;
  after_issues_by_kind?: Record<string, number>;
  /** Elements that fail a WCAG A or AA rule of axe-core. Empty when axe-core gave no answer, and in old recordings. */
  before_axe_count?: number | null;
  after_axe_count?: number | null;
  remaining_findings?: string[];
  repair_attempts?: number;
  total_duration_s: number;
}

export interface A2UIComponent {
  id: string;
  component: string;
  props: Record<string, any>;
}

export interface ModelActivityState {
  helium: { active: boolean; latencyMs: number | null };
  decision_2: { active: boolean; latencyMs: number | null };
  neon_4: { active: boolean; latencyMs: number | null };
  tts_38: { active: boolean; latencyMs: number | null };
}

export interface CaptionState {
  stepId: string;
  phase: string;
  text: string;
  actionSummary: string;
  targetSlip?: string | null;
}

export interface ProgressUpdate {
  stage: string;
  substep: string;
  percent: number;
  elapsed_ms: number;
  before_issues?: number | null;
  after_issues?: number | null;
  repair_attempt?: number;
}

export interface SourceDiffResponse {
  file_check?: { before: number; after: number; open_findings: string[] } | null;
  file_path: string;
  unified_diff: string;
  patched_content: string;
  commit_message: string;
  pr_title: string;
  pr_body: string;
}

export interface CreatePRResponse {
  pr_url: string;
  pr_number: number;
  branch: string;
  title: string;
}

export type VCSProviderType = "github" | "gitlab" | "bitbucket";

export interface SavedSiteDTO {
  id: string;
  name: string;
  url: string;
  default_goal: string;
  default_device: DeviceProfile;
  default_persona: PersonaId;
  has_auth: boolean;
  auth_summary: string;
  secret_names: string[];
  vcs_connection_id: string | null;
  repo_full_name: string;
  repo_branch: string;
  repo_file_path: string;
  last_run_at: number | null;
  last_before_issues: number | null;
  last_after_issues: number | null;
  last_status: string;
  created_at: number;
  updated_at: number;
}

export interface SavedRunDTO {
  id: string;
  site_id: string;
  kind: "audit" | "quick_scan";
  persona: string;
  device: DeviceProfile;
  before_status: string;
  after_status: string;
  before_issues_count: number;
  after_issues_count: number;
  barriers_fixed: number;
  wcag_criteria_fixed: string[];
  pr_url: string;
  total_duration_s: number;
  created_at: number;
}

export interface SavedAuditDTO {
  id: string;
  target_url: string;
  goal: string;
  persona: string;
  device: DeviceProfile;
  demo_id: string | null;
  status: "running" | "complete" | "stopped" | "failed";
  before_status: string;
  after_status: string;
  before_issues_count: number | null;
  after_issues_count: number | null;
  has_pictures: boolean;
  created_at: number;
  updated_at: number;
}

export interface VCSConnectionDTO {
  id: string;
  provider: VCSProviderType;
  label: string;
  account_handle: string;
  base_url: string;
  username: string;
  auth_mode?: "pat" | "github_app" | "oauth";
  installation_id?: number | null;
  repo_selection?: string;
  manage_url?: string;
  last_verified_at: number | null;
  created_at: number;
}

export interface VCSOAuthProvidersStatus {
  github_app: {
    enabled: boolean;
    slug: string;
    callback_url: string;
  };
  gitlab_oauth: {
    enabled: boolean;
    callback_url: string;
  };
}

export interface VCSRepoItem {
  full_name: string;
  default_branch: string;
  private: boolean;
  url: string;
}
