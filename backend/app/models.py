from sqlalchemy import Column, Integer, String, Boolean, JSON, ForeignKey, Text, Float, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()

class DBUser(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, index=True, default=lambda: __import__("uuid").uuid4().hex)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, default="")
    role = Column(String, default="admin")  # "admin" | "viewer"
    is_active = Column(Boolean, default=True)
    created_at = Column(String, default=lambda: datetime.utcnow().isoformat())
    # TOTP 2FA: secret is stored ENCRYPTED (never plaintext). Empty when disabled.
    totp_secret = Column(Text, nullable=True, default=None)
    totp_enabled = Column(Boolean, default=False)
    # One-time recovery codes (e.g. when the authenticator is lost). Stored as a
    # JSON list of BCRYPT HASHES (never plaintext). Consumed one-by-one on use.
    totp_backup_codes = Column(Text, nullable=True, default=None)
    # Bumped on password change to invalidate existing session JWTs (F-24).
    token_version = Column(Integer, nullable=False, default=0)


class DBInviteCode(Base):
    """Admin-generated, single-use invitation codes for self-signup.

    The raw code is never stored — only a hash (it is a bearer credential).
    State is derived: revoked flag, used_by/used_at, plus an optional role the
    new account should receive.
    """
    __tablename__ = "invite_codes"
    id = Column(String, primary_key=True, index=True, default=lambda: __import__("uuid").uuid4().hex)
    code_hash = Column(String, nullable=False, unique=True, index=True)
    role = Column(String, default="viewer")  # role granted to the account created with this code
    created_by = Column(String, nullable=False)  # admin user id
    created_at = Column(String, default=lambda: datetime.utcnow().isoformat())
    used_by = Column(String, nullable=True)  # user id that consumed the code
    used_at = Column(String, nullable=True)
    revoked = Column(Boolean, default=False)
    revoked_at = Column(String, nullable=True)


class DBRateLimit(Base):
    """Persistent sliding-window rate-limit counters (replaces the old in-memory
    limiter that reset on every Vercel deploy/cold-start and was not shared across
    serverless instances). Keyed by (scope, key) e.g. ('login', '<ip>')."""
    __tablename__ = "rate_limits"
    id = Column(Integer, primary_key=True, index=True)
    scope = Column(String, nullable=False, index=True)        # 'login' | 'register'
    key = Column(String, nullable=False, index=True)          # client IP (or other id)
    last_ts = Column(Float, nullable=False)                   # epoch seconds of last hit
    window_started_at = Column(Float, nullable=True)          # epoch seconds window opened (fixed-window anchor; legacy rows fall back to last_ts)
    count = Column(Integer, nullable=False, default=0)        # hits within the window
    __table_args__ = (UniqueConstraint("scope", "key", name="uq_rate_limits_scope_key"),)

class DBUserSettings(Base):
    __tablename__ = "user_settings"
    id = Column(Integer, primary_key=True, index=True)
    director_name = Column(String, default="Alexander Vance")
    shareholder_posture = Column(String, default="Aggressive Compounder")
    openai_api_key = Column(String, default="")
    anthropic_api_key = Column(String, default="")
    openrouter_api_key = Column(String, default="")
    llm_model = Column(String, default="openai/gpt-4o-mini")
    auto_execute_tier1 = Column(Boolean, default=True)
    auto_execute_tier2 = Column(Boolean, default=True)
    email_briefing_time = Column(String, default="07:00 AM")

class DBSite(Base):
    __tablename__ = "sites"
    id = Column(String, primary_key=True, index=True)
    # Tenant ownership. Nullable so legacy rows (seeded before tenancy) stay
    # valid; _ensure_owner backfills NULLs to the pinned owner on boot.
    # Non-owner users only see sites they own (or that are explicitly shared
    # via owner_id IS NULL + role admin handled in security.site_visible).
    owner_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    name = Column(String)
    niche = Column(String)
    url = Column(String)
    asset_value = Column(String)
    monthly_revenue = Column(String)
    revenue_growth = Column(String)
    topical_authority_score = Column(Integer)
    geo_visibility_score = Column(Integer)
    predictive_health_score = Column(Integer)
    layer3_memory = Column(JSON)  # Dict

class DBLayer2Niche(Base):
    __tablename__ = "layer2_niche"
    site_id = Column(String, ForeignKey("sites.id"), primary_key=True, index=True)
    industry_velocity = Column(String)
    algorithm_weather = Column(Text)
    geo_ai_highlights = Column(JSON)  # List[str]
    emerging_topic_clusters = Column(JSON)  # List[Dict]

class DBHealthForecast(Base):
    __tablename__ = "health_forecasts"
    site_id = Column(String, ForeignKey("sites.id"), primary_key=True, index=True)
    crawl_budget_status = Column(String)
    crawl_budget_text = Column(Text)
    ctr_micro_status = Column(String)
    ctr_micro_text = Column(Text)
    seasonality_text = Column(Text)
    competitor_site = Column(String)
    competitor_text = Column(Text)

class DBDecisionItem(Base):
    __tablename__ = "decision_items"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    tier = Column(String)  # "tier1", "tier2", "tier3", "tier4"
    action = Column(String)
    detail = Column(Text)
    confidence = Column(String, nullable=True)
    status = Column(String)
    time = Column(String, nullable=True)
    impact = Column(String, nullable=True)
    cost_est = Column(String, nullable=True)
    return_est = Column(String, nullable=True)
    strategic_risk = Column(String, nullable=True)
    discussion_prompt = Column(Text, nullable=True)

class DBContentPortfolio(Base):
    __tablename__ = "content_portfolios"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    title = Column(String)
    cluster = Column(String)
    demand_score = Column(Integer)
    geo_score = Column(Integer)
    monetization_score = Column(Integer)
    comp_gap_score = Column(Integer)
    authority_fit = Column(Integer)
    time_to_result = Column(String)
    opp_score = Column(Integer)
    proj_revenue = Column(String)
    monetization_type = Column(String)
    status = Column(String)
    atomized_channels = Column(JSON)  # List[str]

class DBGeoEngineVisibility(Base):
    __tablename__ = "geo_engine_visibility"
    site_id = Column(String, ForeignKey("sites.id"), primary_key=True, index=True)
    chatgpt = Column(JSON)  # Dict
    perplexity = Column(JSON)  # Dict
    claude = Column(JSON)  # Dict

class DBGeoBait(Base):
    __tablename__ = "geo_baits"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    query_target = Column(Text)
    bait_structure = Column(Text)
    projected_ai_picks = Column(String)
    status = Column(String)

class DBGeoAudit(Base):
    __tablename__ = "geo_audits"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    article_title = Column(String)
    current_geo_score = Column(Integer)
    defect = Column(Text)
    remediation = Column(Text)
    ctb_action = Column(String)

class DBDecayItem(Base):
    __tablename__ = "decay_items"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    title = Column(String)
    last_updated = Column(String)
    decay_prob_score = Column(String)
    projected_decay_date = Column(String)
    action_type = Column(String)
    reason = Column(Text)
    auto_refresh_brief = Column(Text)
    cost_est = Column(String)
    # --- real scanner fields (rows created before the scanner are demo 'sample' rows) ---
    url = Column(String, nullable=True)
    source = Column(String, default="sample")          # 'sample' | 'scan'
    status = Column(String, default="open")            # 'open' | 'handled' | 'resolved'
    score = Column(Integer, nullable=True)             # 0-100 staleness score (deterministic, see decay_scan.py)
    signals = Column(Text, nullable=True)              # JSON list of {code, points, text}
    checked_at = Column(String, nullable=True)
    handled_at = Column(String, nullable=True)
    handled_by = Column(String, nullable=True)
    handled_note = Column(Text, nullable=True)


class DBDecayScan(Base):
    """One row per scan run, so the UI can say exactly what was and was not checked."""
    __tablename__ = "decay_scans"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    started_at = Column(String)
    finished_at = Column(String)
    discovery = Column(String)                         # 'sitemap' | 'homepage'
    pages_discovered = Column(Integer, default=0)
    pages_scanned = Column(Integer, default=0)
    skipped_budget = Column(Integer, default=0)
    skipped_robots = Column(Integer, default=0)
    links_checked = Column(Integer, default=0)
    opened = Column(Integer, default=0)
    resolved = Column(Integer, default=0)
    warnings = Column(Text, nullable=True)             # JSON list of strings
    created_by = Column(String, nullable=True)

class DBRevenueAttribution(Base):
    __tablename__ = "revenue_attributions"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    title = Column(String)
    visits = Column(String)
    current_rev = Column(String)
    rpm = Column(String)
    intent = Column(String)
    actionable_gap = Column(Text)

class DBMonetizationRecommendation(Base):
    __tablename__ = "monetization_recommendations"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    rec_type = Column(String)
    target_article = Column(String)
    traffic = Column(String)
    current_revenue = Column(String)
    recommendation = Column(Text)
    value_creation = Column(String)
    ctb = Column(String)

class DBMonetizationCapture(Base):
    """Ledger of monetization opportunities the user actually took (real bookkeeping)."""
    __tablename__ = "monetization_captures"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    rec_type = Column(String)
    target_article = Column(String)
    monthly_gain = Column(Integer)
    asset_delta = Column(Integer)
    captured_by = Column(String)
    captured_at = Column(String)
    # Set when the entry is reversed; the row is kept as an audit trail and excluded from totals.
    reversed_at = Column(String, nullable=True)
    reversed_by = Column(String, nullable=True)


class DBMonetizationRadar(Base):
    __tablename__ = "monetization_radar"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    program = Column(String)
    update = Column(Text)
    match_score = Column(String)

class DBCompetitor(Base):
    __tablename__ = "competitors"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    name = Column(String)
    publishing_velocity = Column(String)
    threat_level = Column(String)
    topic_overlap = Column(String)
    open_gap = Column(Text)

class DBInterceptedTrend(Base):
    __tablename__ = "intercepted_trends"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    topic = Column(String)
    source = Column(String)
    urgency = Column(String)
    search_demand_spike = Column(String)
    fast_response_brief = Column(Text)
    ctb = Column(String)

class DBHiveLearning(Base):
    __tablename__ = "hive_learnings"
    id = Column(String, primary_key=True, index=True)
    origin_site = Column(String)
    target_site = Column(String)
    learning_summary = Column(Text)
    adaptation_plan = Column(Text)
    projected_lift = Column(String)
    ctb = Column(String)

class DBMorningBriefing(Base):
    __tablename__ = "morning_briefings"
    site_id = Column(String, ForeignKey("sites.id"), primary_key=True, index=True)
    date = Column(String)
    situation_summary = Column(Text)
    strategic_focus = Column(JSON)  # List[Dict]
    thirty_day_forecast = Column(Text)
    rev_compounded_month = Column(String)
    rev_pacing_target = Column(String)
    rev_rpm_alpha = Column(String)
    rev_top_driver = Column(String)

class DBAuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(String, nullable=True, index=True)
    actor_email = Column(String, nullable=True)
    action = Column(String, nullable=False, index=True)
    target = Column(String, nullable=True)
    detail = Column(Text, nullable=True)
    created_at = Column(String, nullable=False, default=lambda: datetime.utcnow().isoformat(), index=True)


class DBChatMessage(Base):
    __tablename__ = "chat_messages"
    id = Column(String, primary_key=True, index=True)
    site_id = Column(String, ForeignKey("sites.id"), index=True)
    sender = Column(String)  # "user" or "ai"
    text = Column(Text)
    timestamp = Column(String)
