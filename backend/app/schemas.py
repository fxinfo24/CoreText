import json
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Dict, Any, Optional, Literal

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class TokenData(BaseModel):
    user_id: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None

class UserPublic(BaseModel):
    id: str
    email: str
    full_name: str = ""
    role: str = "viewer"
    is_active: bool = True
    totp_enabled: bool = False
    # Unused one-time recovery codes left (0 when 2FA off / none generated).
    backup_codes_remaining: int = 0

class LoginRequest(BaseModel):
    email: str
    password: str
    # Required only when the account has 2FA enabled (second login step).
    totp_code: Optional[str] = None

class LoginResponse(BaseModel):
    # Either a full token (no 2FA, or totp_code supplied) ...
    access_token: Optional[str] = None
    token_type: str = "bearer"
    # ... or a pending state requiring the 2FA code.
    totp_required: bool = False
    temp_token: Optional[str] = None

class TwoFactorSetupResponse(BaseModel):
    secret: str            # base32 — show once, user enters into authenticator app
    otpauth_uri: str       # otpauth://totp/... for QR rendering
    qr_code_data_uri: Optional[str] = None  # locally generated PNG data URI (never a third-party URL)
    issuer: str

class TwoFactorVerifyRequest(BaseModel):
    code: str

class TwoFactorEnableRequest(BaseModel):
    code: str             # must match current pending secret


class TwoFactorStepUpRequest(BaseModel):
    """Step-up re-authentication for sensitive 2FA changes (F-11).

    Requires the account password AND (when 2FA is enabled) a fresh TOTP/
    backup code, so a stolen bare session token alone cannot disable 2FA
    or silently replace recovery codes.
    """
    password: str
    code: Optional[str] = None  # TOTP or backup code; required when 2FA enabled


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(default="", min_length=8)


class TwoFactorBackupCodesResponse(BaseModel):
    backup_codes: list[str]   # plaintext, shown ONCE — store somewhere safe

class TwoFactorConfirmRequest(BaseModel):
    temp_token: str
    code: str

_VALID_ROLES = {"owner", "admin", "viewer"}
_ASSIGNABLE_ROLES = {"admin", "viewer"}  # owner is pinned by OWNER_EMAIL; never assignable via API (F-20)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    full_name: Optional[str] = Field(default="", max_length=200)
    role: Optional[str] = "viewer"
    invite_code: Optional[str] = None

    @field_validator("role")
    @classmethod
    def _valid_role(cls, v):
        if v is None:
            return v
        if v not in _ASSIGNABLE_ROLES:
            raise ValueError("role must be one of: admin, viewer")
        return v

    @field_validator("email")
    @classmethod
    def _valid_email_shape(cls, v):
        v = (v or "").strip()
        if "@" not in v or v.startswith("@") or v.endswith("@"):
            raise ValueError("invalid email")
        local, _, domain = v.partition("@")
        if not local or "." not in domain:
            raise ValueError("invalid email")
        return v


class InviteGenerateRequest(BaseModel):
    count: int = Field(default=1, ge=1, le=50)
    role: str = "viewer"  # role granted to accounts created with these codes

    @field_validator("role")
    @classmethod
    def _valid_role(cls, v):
        if v not in _ASSIGNABLE_ROLES:
            raise ValueError("role must be one of: admin, viewer")
        return v


class InviteCodePublic(BaseModel):
    id: str
    role: str
    created_at: str
    created_by: str
    used_by: Optional[str] = None
    used_at: Optional[str] = None
    revoked: bool = False
    revoked_at: Optional[str] = None
    # The raw code is only returned at generation time, never on list.
    code: Optional[str] = None

class UserUpdate(BaseModel):
    email: Optional[str] = None
    full_name: Optional[str] = None
    role: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=8)
    is_active: Optional[bool] = None

    @field_validator("role")
    @classmethod
    def _valid_role(cls, v):
        if v is not None and v not in _ASSIGNABLE_ROLES:
            raise ValueError("role must be one of: admin, viewer")
        return v

    @field_validator("email")
    @classmethod
    def _valid_email_shape(cls, v):
        if v is None:
            return v
        v = v.strip()
        if "@" not in v or "." not in v.partition("@")[2]:
            raise ValueError("invalid email")
        return v

class UserSettings(BaseModel):
    director_name: str = Field(default="Alexander Vance", max_length=200)
    shareholder_posture: str = Field(default="Aggressive Compounder", max_length=100)
    # Write-only on POST: empty/omitted means "keep the stored key" (see
    # routers/sites.py). Keys are NEVER returned by GET /settings.
    openai_api_key: Optional[str] = ""
    anthropic_api_key: Optional[str] = ""
    openrouter_api_key: Optional[str] = ""
    llm_model: str = Field(default="openai/gpt-4o-mini", max_length=200)
    auto_execute_tier1: bool = True
    auto_execute_tier2: bool = True
    email_briefing_time: str = "07:00 AM"


class UserSettingsPublic(BaseModel):
    """Settings as returned to clients — carries NO secret key values, only
    whether a key is configured (F-03)."""
    director_name: str = "Alexander Vance"
    shareholder_posture: str = "Aggressive Compounder"
    openai_api_key_configured: bool = False
    anthropic_api_key_configured: bool = False
    openrouter_api_key_configured: bool = False
    llm_model: str = "openai/gpt-4o-mini"
    auto_execute_tier1: bool = True
    auto_execute_tier2: bool = True
    email_briefing_time: str = "07:00 AM"

class Layer3Memory(BaseModel):
    posture: str
    primary_audience: str
    tone: str
    topical_clusters: List[str]
    monetization_rules: List[str]

class Site(BaseModel):
    id: str
    owner_id: Optional[str] = None
    name: str
    niche: str
    url: str
    asset_value: str
    monthly_revenue: str
    revenue_growth: str
    topical_authority_score: int = Field(ge=0, le=100)
    geo_visibility_score: int = Field(ge=0, le=100)
    predictive_health_score: int = Field(ge=0, le=100)
    layer3_memory: Layer3Memory

class EmergingTopic(BaseModel):
    cluster: str
    growth: str
    window: str
    comp_level: str

class Layer2Niche(BaseModel):
    site_id: str
    industry_velocity: str
    algorithm_weather: str
    geo_ai_highlights: List[str]
    emerging_topic_clusters: List[EmergingTopic]

class HealthForecast(BaseModel):
    site_id: str
    crawl_budget_status: str
    crawl_budget_text: str
    ctr_micro_status: str
    ctr_micro_text: str
    seasonality_text: str
    competitor_site: str
    competitor_text: str

class DecisionItem(BaseModel):
    id: str
    site_id: str
    tier: str  # "tier1", "tier2", "tier3", "tier4"
    action: str
    detail: str
    confidence: Optional[str] = None
    status: str
    time: Optional[str] = None
    impact: Optional[str] = None
    cost_est: Optional[str] = None
    return_est: Optional[str] = None
    strategic_risk: Optional[str] = None
    discussion_prompt: Optional[str] = None

class ContentPortfolio(BaseModel):
    id: str
    site_id: str
    title: str
    cluster: str
    demand_score: int = Field(ge=0, le=100)
    geo_score: int = Field(ge=0, le=100)
    monetization_score: int = Field(ge=0, le=100)
    comp_gap_score: int = Field(ge=0, le=100)
    authority_fit: int = Field(ge=0, le=100)
    time_to_result: str
    opp_score: int = Field(ge=0, le=100)
    proj_revenue: str
    monetization_type: str
    status: str
    atomized_channels: List[str]

class EngineStat(BaseModel):
    share: str
    status: str
    pattern: str

class GeoEngineVisibility(BaseModel):
    site_id: str
    chatgpt: EngineStat
    perplexity: EngineStat
    claude: EngineStat

class GeoBait(BaseModel):
    id: str
    site_id: str
    query_target: str
    bait_structure: str
    projected_ai_picks: str
    status: str

class GeoAudit(BaseModel):
    id: str
    site_id: str
    article_title: str
    current_geo_score: int
    defect: str
    remediation: str
    ctb_action: str

class DecayItem(BaseModel):
    id: str
    site_id: str
    title: str
    last_updated: str
    decay_prob_score: str
    projected_decay_date: str
    action_type: str
    reason: str
    auto_refresh_brief: Optional[str] = ""
    cost_est: Optional[str] = ""
    # scanner fields (demo rows keep the defaults)
    url: Optional[str] = None
    source: str = "sample"
    status: str = "open"
    score: Optional[int] = None
    signals: List[dict] = []
    checked_at: Optional[str] = None
    handled_at: Optional[str] = None
    handled_by: Optional[str] = None
    handled_note: Optional[str] = None

    @field_validator("signals", mode="before")
    @classmethod
    def _parse_signals(cls, v):
        if v is None or v == "":
            return []
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                return []
        return v if isinstance(v, list) else []

    @field_validator("source", mode="before")
    @classmethod
    def _default_source(cls, v):
        return v or "sample"      # rows that predate the scanner are demo data

    @field_validator("status", mode="before")
    @classmethod
    def _default_status(cls, v):
        return v or "open"

    class Config:
        from_attributes = True


class DecayScanOut(BaseModel):
    id: str
    site_id: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    discovery: Optional[str] = None
    pages_discovered: int = 0
    pages_scanned: int = 0
    skipped_budget: int = 0
    skipped_robots: int = 0
    links_checked: int = 0
    opened: int = 0
    resolved: int = 0
    warnings: List[str] = []
    created_by: Optional[str] = None

    @field_validator("warnings", mode="before")
    @classmethod
    def _parse_warnings(cls, v):
        if v is None or v == "":
            return []
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                return []
        return v if isinstance(v, list) else []

    class Config:
        from_attributes = True


class DecayHandleRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)

class RevenueAttribution(BaseModel):
    id: str
    site_id: str
    title: str
    visits: str
    current_rev: str
    rpm: str
    intent: str
    actionable_gap: str

class MonetizationRecommendation(BaseModel):
    id: str
    site_id: str
    rec_type: str
    target_article: str
    traffic: str
    current_revenue: str
    recommendation: str
    value_creation: str
    ctb: str

class MonetizationRadar(BaseModel):
    id: str
    site_id: str
    program: str
    update: str
    match_score: str

class Competitor(BaseModel):
    id: str
    site_id: str
    name: str
    publishing_velocity: str
    threat_level: str
    topic_overlap: str
    open_gap: str

class InterceptedTrend(BaseModel):
    id: str
    site_id: str
    topic: str
    source: str
    urgency: str
    search_demand_spike: str
    fast_response_brief: str
    ctb: str

class HiveLearning(BaseModel):
    id: str
    origin_site: str
    target_site: str
    learning_summary: str
    adaptation_plan: str
    projected_lift: str
    ctb: str

class StrategicFocusItem(BaseModel):
    id: str
    decision: str
    tier: str
    return_est: str

class MorningBriefing(BaseModel):
    site_id: str
    date: str
    situation_summary: str
    strategic_focus: List[StrategicFocusItem]
    thirty_day_forecast: str
    rev_compounded_month: str
    rev_pacing_target: str
    rev_rpm_alpha: str
    rev_top_driver: str

class ChatMessage(BaseModel):
    id: str
    sender: str  # "user" or "ai"
    text: str
    timestamp: str  # ISO-8601 UTC for new messages; legacy strings preserved as-is

class ChatRequest(BaseModel):
    site_id: str = Field(min_length=1, max_length=200)
    message: str = Field(..., min_length=1, max_length=4000)

    @field_validator("message")
    @classmethod
    def _non_blank(cls, v):
        if not (v or "").strip():
            raise ValueError("message must not be blank")
        return v

class AtomizationResponse(BaseModel):
    core_title: str
    cluster: str
    newsletter: str
    linkedin: str
    twitter: str
    youtube: str
    podcast: str

class GeoAuditResponse(BaseModel):
    status: str
    message: str

class SiteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    niche: str = Field(min_length=1, max_length=200)
    url: str = Field(min_length=1, max_length=500)
    asset_value: str = Field(default="$0", max_length=100)
    monthly_revenue: str = Field(default="$0", max_length=100)
    revenue_growth: str = Field(default="+0%", max_length=50)
    topical_authority_score: int = Field(default=50, ge=0, le=100)
    geo_visibility_score: int = Field(default=50, ge=0, le=100)
    predictive_health_score: int = Field(default=50, ge=0, le=100)
    layer3_memory: Optional[Layer3Memory] = None


# ---- Monetization ledger (real bookkeeping; amounts are entered by the user) ----
class MonetizationOpportunityCreate(BaseModel):
    rec_type: str = Field(min_length=1, max_length=80)
    target_article: str = Field(min_length=1, max_length=200)
    recommendation: str = Field(min_length=1, max_length=1000)
    projected_monthly_gain: int = Field(ge=0, le=10_000_000)
    traffic: str = Field(default="", max_length=80)
    current_revenue: str = Field(default="", max_length=80)


class MonetizationCaptureRequest(BaseModel):
    monthly_gain: Optional[int] = Field(default=None, ge=0, le=10_000_000)


class MonetizationCapture(BaseModel):
    id: str
    site_id: str
    rec_type: str
    target_article: str
    monthly_gain: int
    asset_delta: int
    captured_by: Optional[str] = None
    captured_at: str
    reversed_at: Optional[str] = None
    reversed_by: Optional[str] = None

    class Config:
        from_attributes = True
