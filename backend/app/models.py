from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Literal
from pydantic import BaseModel, Field, StringConstraints


class PersonaId(str, Enum):
    SCREEN_READER = "screen_reader"
    LOW_VISION = "low_vision"
    COLOR_BLIND = "color_blind"
    TUNNEL_VISION = "tunnel_vision"
    DEAF_HARD_OF_HEARING = "deaf_hard_of_hearing"
    MOTOR_TREMOR = "motor_tremor"
    SWITCH_ACCESS = "switch_access"
    VOICE_CONTROL = "voice_control"
    PHOTOSENSITIVE_EPILEPSY = "photosensitive_epilepsy"
    COGNITIVE_DYSLEXIA = "cognitive_dyslexia"
    VESTIBULAR_MOTION = "vestibular_motion"
    MAGNIFIER_REFLOW = "magnifier_reflow"


class PhaseId(str, Enum):
    IDLE = "idle"
    EXPERIENCE = "experience"
    HEAL = "heal"
    VERIFY = "verify"
    COMPLETE = "complete"


class DemoPreset(BaseModel):
    id: str
    title: str
    url: str
    default_goal: str
    recommended_persona: PersonaId
    tagline: str
    known_barriers_hint: list[str] = Field(default_factory=list)
    demo_file: str | None = None


ColorVisionMode = Literal["deuteranopia", "protanopia", "tritanopia"]
VisionField = Literal["tunnel", "central"]  # tunnel: only the center is visible; central: the center is lost

DeviceProfile = Literal["desktop", "mobile"]

# A request can hold any text, and each character of it costs memory, and often Gemini tokens
MAX_SOURCE_CHARS = 60_000
WebAddress = Annotated[str, StringConstraints(max_length=4_000)]
ShortText = Annotated[str, StringConstraints(max_length=1_000)]
ModelText = Annotated[str, StringConstraints(max_length=10_000)]
CodeText = Annotated[str, StringConstraints(max_length=70_000)]
SourceText = Annotated[str, StringConstraints(max_length=MAX_SOURCE_CHARS)]
FileText = Annotated[str, StringConstraints(max_length=500_000)]
PictureText = Annotated[str, StringConstraints(max_length=7_000_000)]


class AuthConfig(BaseModel):
    """Ephemeral session-only authentication & {{SECRET}} vault config (never persisted)."""
    headers: dict[str, str] = Field(default_factory=dict)
    basic_username: str = ""
    basic_password: str = ""
    cookie_header: str = ""
    local_storage: dict[str, str] = Field(default_factory=dict)
    session_storage: dict[str, str] = Field(default_factory=dict)
    secrets: dict[str, str] = Field(default_factory=dict)


class StartRunPayload(BaseModel):
    target_url: WebAddress
    goal: ShortText
    persona: PersonaId = PersonaId.SCREEN_READER
    severity: float = Field(default=0.7, ge=0.2, le=1.0)
    color_mode: ColorVisionMode = "deuteranopia"
    vision_field: VisionField = "tunnel"
    device: DeviceProfile = "desktop"
    auth: AuthConfig | None = None
    enable_tts: bool = False  # a Gemini voice costs money, so the person must select it
    max_steps: int = Field(default=6, ge=2, le=12)
    auto_heal: bool = True


class PreviewRequestPayload(BaseModel):
    target_url: WebAddress
    persona: PersonaId = PersonaId.SCREEN_READER
    severity: float = Field(default=0.7, ge=0.2, le=1.0)
    color_mode: ColorVisionMode = "deuteranopia"
    device: DeviceProfile = "desktop"
    auth: AuthConfig | None = None


class Rect(BaseModel):
    x: float
    y: float
    width: float
    height: float


class Point(BaseModel):
    x: float
    y: float


class DOMProbeIssue(BaseModel):
    wf_id: str
    selector: str
    tag: str
    kind: str  # "tiny_target" | "unlabeled_control" | "non_semantic_clickable" | "low_contrast" | "focus_outline_hidden" | "hover_only"
    detail: str
    rect: Rect | None = None
    text: str = ""
    html: str = ""  # the start tag, only when the element is not in compact_html
    flash_rate: float = 0  # flash_hazard only: flashes in one second
    heading_level: int = 0  # heading_hierarchy only: the level that closes the gap
    readable_color: str = ""  # low_contrast only: the nearest text color that passes WCAG 1.4.3


class KeyboardAuditSummary(BaseModel):
    tab_stops_visited: int = 0
    tab_order_selectors: list[str] = Field(default_factory=list)
    focus_trap_detected: bool = False
    trap_selectors: list[str] = Field(default_factory=list)
    invisible_focus_selectors: list[str] = Field(default_factory=list)
    skipped_clickable_selectors: list[str] = Field(default_factory=list)
    spoken_stops: list[str] = Field(default_factory=list)  # role and name of the first Tab stops, as the browser gives them to a screen reader
    duration_ms: int = 0


class DOMProbeFacts(BaseModel):
    url: str = ""
    title: str = ""
    active_tag: str = ""
    active_wf_id: str = ""
    active_selector: str = ""
    active_many_stops: bool = False  # one element with several Tab stops, for example a video
    active_role: str = ""
    active_name: str = ""
    active_name_is_placeholder: bool = False
    active_rect: Rect | None = None
    focus_outline_visible: bool = True
    aria_snapshot: str = ""
    compact_html: str = ""
    visible_text_excerpt: str = ""
    issues: list[DOMProbeIssue] = Field(default_factory=list)
    unlisted: list[DOMProbeIssue] = Field(default_factory=list)  # not in the short list, for the measured repairs only
    kind_totals: dict[str, int] = Field(default_factory=dict)  # all findings of each kind, also the ones that are not in the list
    keyboard_audit: KeyboardAuditSummary | None = None
    is_bot_challenge: bool = False
    bot_challenge_reason: str = ""

    def flash_areas(self) -> list[dict[str, Any]]:
        """The areas with more than three flashes in one second (WCAG 2.3.1)."""
        return [{"rect": i.rect.model_dump(), "rate": i.flash_rate} for i in self.issues if i.kind == "flash_hazard" and i.rect]


class DecisionMetrics(BaseModel):
    is_focus_trapped: float = 0.0
    missing_accessible_name: float = 0.0
    target_unusable: float = 0.0
    goal_completed: float = 0.0
    barrier_severity: float = 0.0  # 0..3 rubric expected score
    primary_barrier_type: str = "none"
    confidence: float = 0.0
    latency_ms: int = 0
    model: str = "gemini-decision-2"


class AgentAction(BaseModel):
    kind: Literal["computer_use", "keyboard", "voice", "complete", "blocked"]
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    call_id: str | None = None
    monologue: str = ""
    summary: str = ""
    interaction_id: str | None = None
    raw_status: str = ""


class OverlayTelemetry(BaseModel):
    persona: PersonaId
    phase: PhaseId
    focused_rect: Rect | None = None
    a11y_announcement: str = ""
    a11y_note: str = ""  # for the eyes only: a screen reader does not say this
    focus_trail: list[Point] = Field(default_factory=list)
    cursor_pos: Point | None = None
    intended_pos: Point | None = None
    undersized_rect: Rect | None = None
    highlighted_rects: list[dict[str, Any]] = Field(default_factory=list)
    surgery_pins: list[dict[str, Any]] = Field(default_factory=list)
    flash_areas: list[dict[str, Any]] = Field(default_factory=list)  # {"rect", "rate"}: areas that the studio covers


class StepRecord(BaseModel):
    step_id: str
    phase: Literal["before", "after"]
    step_number: int
    action_summary: str
    monologue: str
    decision: DecisionMetrics | None = None
    overlay: OverlayTelemetry | None = None
    target_slip: str | None = None
    audio_b64: str | None = None


class BarrierItem(BaseModel):
    id: str
    title: str
    wcag_criterion: str  # e.g. "2.1.1 Keyboard (Level A)"
    severity: Literal["critical", "serious", "moderate"] = "critical"
    selector: str
    explanation: str
    fix_label: str  # Short label for Live Surgery overlay e.g. "+ role=dialog & Escape"


class PatchAnswer(BaseModel):
    """What Gemini writes for a live repair. The source diff and the PR text are made later, from measured facts.

    The patch fields have no default: Gemini can leave out a field that is not required.
    """

    summary: str
    expected_impact: str
    barriers: list[BarrierItem]
    css_patch: str
    js_patch: str
    pr_title: str = ""


class PatchProposal(PatchAnswer):
    barriers: list[BarrierItem] = Field(default_factory=list, max_length=300, fail_fast=True)
    css_patch: CodeText = ""
    js_patch: CodeText = ""
    unified_diff: FileText = ""
    pr_body: CodeText = ""
    self_check_passed: bool = False
    self_check_notes: ModelText = ""

    def followed_by(self, repair: PatchProposal) -> PatchProposal:
        """Return one patch that applies this patch first and the repair after it."""

        def join(first: str, second: str) -> str:
            return "\n\n".join(part for part in (first.strip(), second.strip()) if part)

        scripts = [f"(() => {{\n{js}\n}})();" for js in (self.js_patch.strip(), repair.js_patch.strip()) if js]
        seen = {(b.selector, b.wcag_criterion) for b in self.barriers}
        return repair.model_copy(
            update={
                "summary": join(self.summary, repair.summary),
                "barriers": [*self.barriers, *(b for b in repair.barriers if (b.selector, b.wcag_criterion) not in seen)],
                "css_patch": join(self.css_patch, repair.css_patch),
                "js_patch": "\n".join(scripts),
                "unified_diff": join(self.unified_diff, repair.unified_diff),
                "pr_title": self.pr_title or repair.pr_title,
                "pr_body": join(self.pr_body, repair.pr_body),
            }
        )


class RunSummary(BaseModel):
    before_status: Literal["blocked", "completed", "error"]
    after_status: Literal["completed", "blocked", "skipped", "error"]
    before_steps: int
    after_steps: int
    before_note: str = ""
    after_note: str = ""
    barriers_fixed: int
    wcag_criteria_fixed: list[str] = Field(default_factory=list, max_length=300, fail_fast=True)
    before_goal_confidence: float = 0.0
    after_goal_confidence: float = 0.0
    before_issues_count: int = 0
    after_issues_count: int = 0
    resolved_issues_count: int = 0
    before_issues_by_kind: dict[str, int] = Field(default_factory=dict)
    after_issues_by_kind: dict[str, int] = Field(default_factory=dict)
    # Elements that fail a WCAG A or AA rule of axe-core, which is not our code. None: not measured.
    before_axe_count: int | None = None
    after_axe_count: int | None = None
    remaining_findings: list[str] = Field(default_factory=list, max_length=300, fail_fast=True)
    repair_attempts: int = 0
    total_duration_s: float = 0.0
    before_stops: list[str] = Field(default_factory=list, max_length=300, fail_fast=True)
    after_stops: list[str] = Field(default_factory=list, max_length=300, fail_fast=True)


class SourceDiffRequest(BaseModel):
    demo_id: ShortText | None = None
    repo: ShortText | None = None  # owner/repo
    file_path: ShortText | None = None
    source_code: SourceText | None = None
    vcs_connection_id: ShortText | None = None
    base_branch: ShortText = ""
    patch: PatchProposal
    summary: RunSummary | None = None


class FileCheck(BaseModel):
    """The checks on the source file itself, before and after the change, in a browser without a network."""

    before: int
    after: int
    open_findings: list[str] = Field(default_factory=list)


class SourceDiffResponse(BaseModel):
    file_check: FileCheck | None = None
    file_path: str
    unified_diff: str
    patched_content: str
    commit_message: str
    pr_title: str
    pr_body: str


class CreatePRRequest(BaseModel):
    repo: ShortText  # owner/repo
    github_token: ShortText = ""
    vcs_connection_id: ShortText | None = None
    base_branch: ShortText = "main"
    file_path: ShortText
    patched_content: FileText
    commit_message: ModelText
    pr_title: ModelText
    pr_body: CodeText


class CreatePRResponse(BaseModel):
    pr_url: str
    pr_number: int
    branch: str
    title: str


# --- A2UI Declarative Surface Envelopes ---
class A2UIComponent(BaseModel):
    id: str
    component: str  # Strictly matched against frontend's WCAG-compliant Component Catalog
    props: dict[str, Any] = Field(default_factory=dict)


class A2UISurfaceUpdate(BaseModel):
    type: Literal["a2ui.surfaceUpdate"] = "a2ui.surfaceUpdate"
    surface_id: str
    components: list[A2UIComponent] = Field(default_factory=list)


class A2UIDataModelUpdate(BaseModel):
    type: Literal["a2ui.dataModelUpdate"] = "a2ui.dataModelUpdate"
    surface_id: str
    path: str
    value: Any


class A2UIUserAction(BaseModel):
    action_name: str
    surface_id: str = "inspector"
    context: dict[str, Any] = Field(default_factory=dict)


# --- Companion Chrome Extension (CSP-safe declarative live tab patching) ---
class TabDomFix(BaseModel):
    action: Literal[
        "set_attr",
        "remove_positive_tabindex",
        "make_button_keyboard",
        "make_toggle_switch",
        "add_escape_close",
        "enhance_hover_menu",
        "add_aria_label",
    ]
    selector: str
    attr: str = ""
    value: str = ""
    label: str = ""


class TabHealRequest(BaseModel):
    url: WebAddress
    title: ModelText = ""
    issues: list[dict[str, Any]] = Field(default_factory=list, max_length=200, fail_fast=True)
    html_excerpt: FileText = ""
    profiles: list[ShortText] = Field(default_factory=list, max_length=20, fail_fast=True)
    color_vision_mode: ColorVisionMode = "deuteranopia"


class TabHealResponse(BaseModel):
    summary: str
    css_patch: str = ""
    dom_fixes: list[TabDomFix] = Field(default_factory=list)
    barriers: list[BarrierItem] = Field(default_factory=list)
    latency_ms: int = 0


# --- Extension v2.0 Assistive Aid Endpoints (for people with disabilities) ---
class AssistDescribeItem(BaseModel):
    selector: ModelText
    tag: ShortText = ""
    src: CodeText = ""  # can be a picture inside the address
    nearby_text: ModelText = ""
    role: ShortText = ""
    current_label: ModelText = ""


class AssistDescribeRequest(BaseModel):
    url: WebAddress
    title: ModelText = ""
    items: list[AssistDescribeItem] = Field(default_factory=list, max_length=100, fail_fast=True)
    screenshot_b64: PictureText | None = None
    profiles: list[ShortText] = Field(default_factory=list, max_length=20, fail_fast=True)


class AssistDescribedElement(BaseModel):
    selector: str
    label: str
    detail: str = ""
    kind: Literal["alt", "aria_label"] = "aria_label"


class AssistDescribeResponse(BaseModel):
    summary: str
    descriptions: list[AssistDescribedElement] = Field(default_factory=list)
    latency_ms: int = 0


class AssistSimplifyRequest(BaseModel):
    url: WebAddress
    title: ModelText = ""
    selected_text: FileText = ""
    form_fields: list[dict[str, Any]] = Field(default_factory=list, max_length=200, fail_fast=True)
    page_excerpt: FileText = ""
    reading_level: Literal["simple", "standard"] = "simple"


class AssistFormFieldGuide(BaseModel):
    field: str
    explanation: str
    example: str = ""


class AssistSimplifyResponse(BaseModel):
    headline: str
    plain_summary: str
    bullet_points: list[str] = Field(default_factory=list)
    form_guide: list[AssistFormFieldGuide] = Field(default_factory=list)
    latency_ms: int = 0


# --- Private Cabinet: Saved Sites, Encrypted Auth & Multi-Provider VCS ---
VCSProviderType = Literal["github", "gitlab", "bitbucket"]


class SavedSiteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=1, max_length=500)
    default_goal: ShortText = ""
    default_device: DeviceProfile = "desktop"
    default_persona: PersonaId = PersonaId.COLOR_BLIND
    vcs_connection_id: str | None = None
    repo_full_name: str = ""
    repo_branch: str = "main"
    repo_file_path: str = ""


class SavedSiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    url: str | None = Field(default=None, min_length=1, max_length=500)
    default_goal: str | None = None
    default_device: DeviceProfile | None = None
    default_persona: PersonaId | None = None
    vcs_connection_id: str | None = None
    repo_full_name: str | None = None
    repo_branch: str | None = None
    repo_file_path: str | None = None


class SavedSiteDTO(BaseModel):
    id: str
    name: str
    url: str
    default_goal: str = ""
    default_device: DeviceProfile = "desktop"
    default_persona: PersonaId = PersonaId.COLOR_BLIND
    has_auth: bool = False
    auth_summary: str = ""
    secret_names: list[str] = Field(default_factory=list)
    vcs_connection_id: str | None = None
    repo_full_name: str = ""
    repo_branch: str = "main"
    repo_file_path: str = ""
    last_run_at: int | None = None
    last_before_issues: int | None = None
    last_after_issues: int | None = None
    last_status: str = ""
    created_at: int = 0
    updated_at: int = 0


class SavedRunDTO(BaseModel):
    id: str
    site_id: str
    kind: Literal["audit", "quick_scan"] = "audit"
    persona: str = ""
    device: DeviceProfile = "desktop"
    before_status: str = ""
    after_status: str = ""
    before_issues_count: int = 0
    after_issues_count: int = 0
    barriers_fixed: int = 0
    wcag_criteria_fixed: list[str] = Field(default_factory=list)
    pr_url: str = ""
    total_duration_s: float = 0.0
    created_at: int = 0


class SavedAuditDTO(BaseModel):
    """One audit in the history of a person. The messages come from a different address."""

    id: str
    target_url: str
    goal: str = ""
    persona: str = ""
    device: DeviceProfile = "desktop"
    demo_id: str | None = None
    status: Literal["running", "complete", "stopped", "failed"] = "stopped"
    before_status: str = ""
    after_status: str = ""
    before_issues_count: int | None = None
    after_issues_count: int | None = None
    has_pictures: bool = True
    created_at: int = 0
    updated_at: int = 0


VCSAuthMode = Literal["pat", "github_app", "oauth"]


class VCSConnectionCreate(BaseModel):
    provider: VCSProviderType
    label: str = Field(min_length=1, max_length=80)
    token: str = Field(min_length=1, max_length=500)
    base_url: str = Field(default="", max_length=300)
    username: str = Field(default="", max_length=200)


class VCSConnectionDTO(BaseModel):
    id: str
    provider: VCSProviderType
    label: str
    account_handle: str = ""
    base_url: str = ""
    username: str = ""
    auth_mode: VCSAuthMode = "pat"
    installation_id: int | None = None
    repo_selection: str = ""
    manage_url: str = ""
    last_verified_at: int | None = None
    created_at: int = 0


class VCSRepoItem(BaseModel):
    full_name: str
    default_branch: str = "main"
    private: bool = False
    url: str = ""


class VCSFileItem(BaseModel):
    path: str
    type: Literal["file", "dir"] = "file"
