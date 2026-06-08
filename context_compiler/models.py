from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, List, Optional


class TaskType(str, Enum):
    BUGFIX = "bugfix"
    REFACTOR = "refactor"
    TEST_GENERATION = "test_generation"
    CODE_REVIEW = "code_review"
    DEBUGGING = "debugging"
    FEATURE = "feature"
    DOCUMENTATION = "documentation"
    MIGRATION = "migration"
    PERFORMANCE = "performance"
    SECURITY = "security"
    GENERAL_CODING = "general_coding"
    UNKNOWN = "unknown"


class OptimizationMode(str, Enum):
    SAFE = "safe"
    BALANCED = "balanced"
    AGGRESSIVE = "aggressive"
    MAX_SAVINGS = "max_savings"


class ContextDecision(str, Enum):
    INCLUDE = "include"
    SUMMARIZE = "summarize"
    EXCLUDE = "exclude"


class PackageStatus(str, Enum):
    READY = "ready"
    USABLE_WITH_CAUTION = "usable_with_caution"
    INSUFFICIENT = "insufficient"


class PackageType(str, Enum):
    EXECUTION = "execution"
    EXPLORATION = "exploration"


class MissingSeverity(str, Enum):
    BLOCKING = "blocking"
    IMPORTANT = "important"
    HELPFUL = "helpful"


@dataclass
class ContextSegment:
    id: str
    title: str
    content: str
    token_estimate: int
    decision: ContextDecision
    reasons: List[str] = field(default_factory=list)
    summary: Optional[str] = None
    risk_if_removed: str = "low"
    utility_score: float = 0.0
    token_cost: int = 0
    utility_per_token: float = 0.0


@dataclass
class IntermediateTask:
    task_type: TaskType
    goal: str
    current_behavior: Optional[str] = None
    expected_behavior: Optional[str] = None
    constraints: List[str] = field(default_factory=list)
    non_goals: List[str] = field(default_factory=list)
    likely_areas: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    reproduction_steps: List[str] = field(default_factory=list)
    edge_cases: List[str] = field(default_factory=list)
    target_area: Optional[str] = None
    relevant_files: List[str] = field(default_factory=list)
    evidence: List[str] = field(default_factory=list)
    unknowns: List[str] = field(default_factory=list)
    risk_notes: List[str] = field(default_factory=list)


@dataclass
class RiskReport:
    intent_preservation_score: float
    execution_sufficiency_score: float
    risk: str
    warnings: List[str] = field(default_factory=list)
    preserved: List[str] = field(default_factory=list)
    removed: List[str] = field(default_factory=list)


@dataclass
class TokenReport:
    original_input_tokens: int
    optimized_package_tokens: int
    estimated_input_savings_percent: float
    estimated_total_savings_percent: float
    optimizer_mode: str
    compiled_input_tokens: int = 0
    input_savings_percent: float = 0.0
    estimated_output_savings_percent: float = 0.0
    optimization_cost_estimate: float = 0.0
    net_savings_estimate: float = 0.0
    savings_confidence: str = "medium"
    recommended_mode: str = "balanced"


@dataclass
class MissingInformation:
    field: str
    severity: MissingSeverity
    message: str
    why_it_matters: str


@dataclass
class SemanticWarning:
    warning_type: str
    severity: MissingSeverity
    message: str


@dataclass
class RequirementPreservation:
    preserved_requirements: List[str] = field(default_factory=list)
    lost_requirements: List[str] = field(default_factory=list)
    hallucinated_requirements: List[str] = field(default_factory=list)
    weakened_requirements: List[str] = field(default_factory=list)
    preservation_score: float = 1.0


@dataclass
class CanonicalTask:
    task_type: TaskType
    goal: str
    current_behavior: str = ""
    expected_behavior: str = ""
    target_area: str = ""
    relevant_files: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    non_goals: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    evidence: List[str] = field(default_factory=list)
    unknowns: List[str] = field(default_factory=list)
    output_policy: List[str] = field(default_factory=list)
    risk_notes: List[str] = field(default_factory=list)


@dataclass
class TokenBudget:
    max_prompt_tokens: int
    max_raw_context_tokens: int
    max_summarized_context_tokens: int
    max_acceptance_criteria_count: int
    max_output_policy_length: int
    include_threshold: float
    summarize_threshold: float


@dataclass
class AgentPackage:
    optimized_prompt: str
    task: IntermediateTask
    included_context: List[ContextSegment]
    summarized_context: List[ContextSegment]
    excluded_context: List[ContextSegment]
    output_policy: Dict[str, Any]
    risk_report: RiskReport
    token_report: TokenReport
    status: PackageStatus
    package_type: PackageType
    missing_information: List[MissingInformation] = field(default_factory=list)
    semantic_warnings: List[SemanticWarning] = field(default_factory=list)
    recommended_action: str = ""
    preservation: RequirementPreservation = field(default_factory=RequirementPreservation)
    variants: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
