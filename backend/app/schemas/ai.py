from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class AiChatMessage(BaseModel):
    """Single historical turn sent with an AI assistant request."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1200)


class AiChatRequest(BaseModel):
    """Natural-language question against the family's live cabinet and health profiles."""

    question: str = Field(min_length=1, max_length=600)
    patient_profile_id: int | None = Field(default=None, gt=0)
    history: list[AiChatMessage] = Field(default_factory=list, max_length=8)

    @field_validator("question", mode="before")
    @classmethod
    def strip_question(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value


class AiReferencedMedicine(BaseModel):
    """Verified non-expired family medicine matched inside AI chat output."""

    id: int
    name: str
    category: str
    location: str
    target_group: str
    available_qty: float
    unit: str | None = None
    nearest_expire_date: str | None = None
    status: str


class AiChatResponse(BaseModel):
    """Grounded AI assistant response with clickable cabinet medicine cards and disclaimer."""

    answer: str
    referenced_medicines: list[AiReferencedMedicine]
    safety_alerts: list[str]
    need_doctor: bool
    mode: str
    disclaimer: str


class AiSafetyCheckRequest(BaseModel):
    """Medication combination and allergy safety check request."""

    medicine_ids: list[int] = Field(min_length=1, max_length=6)
    patient_profile_id: int | None = Field(default=None, gt=0)


class AiSafetyFinding(BaseModel):
    """Individual clinical or inventory safety finding."""

    severity: Literal["danger", "warning", "info"]
    title: str
    detail: str


class AiSafetyCheckResponse(BaseModel):
    """Result of deterministic + AI medication compatibility and profile allergy check."""

    risk_level: Literal["safe", "caution", "danger"]
    summary: str
    findings: list[AiSafetyFinding]
    checked_medicines: list[str]
    patient_name: str | None = None
    mode: str
    disclaimer: str


class AiReadLeafletRequest(BaseModel):
    """Request to distill a drug leaflet image or OTC reference into 4 plain-Chinese cards."""

    image_base64: str | None = None
    medicine_id: int | None = Field(default=None, gt=0)
    medicine_name: str | None = Field(default=None, max_length=120)
    save_to_medicine: bool = False
    mock_sample: str | None = Field(default=None, max_length=40)

    @field_validator("medicine_name", "mock_sample", mode="before")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value


class AiLeafletStructured(BaseModel):
    """Plain-language 4-section leaflet summary."""

    indications: str
    dosage: str
    contraindications: str
    storage: str
    updated_at: str


class AiReadLeafletResponse(BaseModel):
    """Structured leaflet reading result with optional persistence status."""

    medicine_name: str
    raw_ocr_text: str
    summary: AiLeafletStructured
    saved_to_medicine: bool
    mode: str
    disclaimer: str


class AiCabinetReportResponse(BaseModel):
    """Periodic family cabinet health briefing and actionable recommendations."""

    health_score: int
    headline: str
    highlights: list[str]
    action_items: list[str]
    restock_suggestions: list[str]
    mode: str
    disclaimer: str
    generated_at: str


AiAgentActionType = Literal[
    "add_medicine_or_batch",
    "take_medicine_fefo",
    "move_medicine_location",
    "mark_batch_opened",
]


class AiAgentToolTrace(BaseModel):
    """Transparent summary of a tool executed by the AI agent in this turn."""

    tool_name: str
    label: str
    summary: str
    kind: Literal["read", "action", "vision"] = "read"


class AiAgentNavLink(BaseModel):
    """Safe in-app navigation shortcut surfaced by the AI agent."""

    title: str
    subtitle: str
    url: str
    nav_type: Literal["navigateTo", "reLaunch"] = "navigateTo"


class AiAgentPendingAction(BaseModel):
    """Editable human-in-the-loop action card drafted by the AI agent."""

    action_id: str
    action_type: AiAgentActionType
    title: str
    summary: str
    payload: dict[str, Any]
    missing_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    risk_level: Literal["normal", "caution", "danger"] = "normal"


class AiAgentTurnRequest(BaseModel):
    """Conversational turn sent to the live DeepSeek tool-calling cabinet agent."""

    message: str = Field(default="", max_length=1000)
    image_base64: str | None = None
    images_base64: list[str] | None = Field(default=None, max_length=6)
    patient_profile_id: int | None = Field(default=None, gt=0)
    history: list[AiChatMessage] = Field(default_factory=list, max_length=10)

    @field_validator("message", mode="before")
    @classmethod
    def strip_message(cls, value: str | None) -> str:
        if isinstance(value, str):
            return value.strip()
        return ""

    @field_validator("image_base64", mode="before")
    @classmethod
    def strip_image(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @property
    def resolved_images(self) -> list[str]:
        items: list[str] = []
        seen: set[str] = set()
        if self.images_base64:
            for raw in self.images_base64:
                cleaned = (raw or "").strip()
                if cleaned and cleaned not in seen:
                    seen.add(cleaned)
                    items.append(cleaned)
        if self.image_base64:
            cleaned = self.image_base64.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                items.append(cleaned)
        return items[:6]

    @model_validator(mode="after")
    def require_message_or_image(self) -> "AiAgentTurnRequest":
        if not self.message and not self.resolved_images:
            raise ValueError("请输入指令或上传药盒照片")
        return self


class AiAgentTurnResponse(BaseModel):
    """Agent turn result containing final answer, traces, references, and draft actions."""

    answer: str
    tool_traces: list[AiAgentToolTrace] = Field(default_factory=list)
    referenced_medicines: list[AiReferencedMedicine] = Field(default_factory=list)
    pending_actions: list[AiAgentPendingAction] = Field(default_factory=list)
    nav_links: list[AiAgentNavLink] = Field(default_factory=list)
    safety_alerts: list[str] = Field(default_factory=list)
    need_doctor: bool = False
    mode: str
    disclaimer: str


class AiAgentExecuteRequest(BaseModel):
    """Confirmed action payload submitted by the user from an AgentActionCard."""

    action_type: AiAgentActionType
    payload: dict[str, Any] = Field(default_factory=dict)


class AiAgentExecuteResponse(BaseModel):
    """Outcome of executing a confirmed AI agent action card against the database."""

    ok: bool = True
    action_type: AiAgentActionType
    message: str
    medicine_id: int | None = None
    medicine_name: str | None = None
    batch_id: int | None = None
    detail_summary: str | None = None
