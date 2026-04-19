from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentType(str, Enum):
    SECURITY = "SECURITY"
    STYLE = "STYLE"
    COMPLEXITY = "COMPLEXITY"
    LOGIC = "LOGIC"


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class Verdict(str, Enum):
    APPROVED = "APPROVED"
    NEEDS_CHANGES = "NEEDS_CHANGES"


class Finding(BaseModel):
    file_path: str
    line_number: int | None = None
    agent: AgentType
    severity: Severity
    title: str
    description: str
    remediation: str
    owasp_category: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)


class FindingsReport(BaseModel):
    pr_id: int
    findings: list[Finding]
    verdict: Verdict
    severity_score: int
    review_duration_ms: int
    total_tokens_used: int
    failed_agents: list[AgentType] = Field(default_factory=list)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    ado_organization_url: str = ""
    ado_project: str = ""
    ado_pat: str = ""
    claude_api_key: str = ""
    webhook_hmac_secret: str = ""
    severity_block_threshold: Severity = Severity.CRITICAL
    max_diff_tokens: int = 8000
    claude_model: str = "claude-sonnet-4-6"
    azure_keyvault_url: str = ""
    applicationinsights_connection_string: str = ""


settings = Settings()
