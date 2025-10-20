"""
Convergence Type Definitions

CRITICAL: These types MUST match heycontent-web/convex/types/convergence.ts exactly
Any changes here should be mirrored in TypeScript and vice versa.
"""

from typing import Any, Dict, Optional, List
from pydantic import BaseModel, Field


# Flexible string types instead of enums
ConfigType = str  # "mab_params", "tool_workflow", "agent_config", "feature_params", etc.
ConfigStatus = str  # "candidate", "active", "archived", etc.


class ConfigMetrics(BaseModel):
    """Performance metrics for a configuration"""
    latency_ms: Optional[float] = None
    accuracy: Optional[float] = None
    relevance: Optional[float] = None
    custom_metrics: Optional[Dict[str, Any]] = None


class ConvergenceConfig(BaseModel):
    """Complete configuration entry"""
    system_name: str = Field(..., description="System this config applies to (e.g., 'context_enrichment')")
    config_type: str = Field(..., description="Type of configuration")
    params: Dict[str, Any] = Field(..., description="The actual configuration parameters")
    score: float = Field(..., description="Optimization score (higher is better)")
    rank: int = Field(..., description="Rank among configs for this system (1 = best)")
    test_cases_passed: int = Field(..., description="Number of test cases passed")
    test_cases_total: int = Field(..., description="Total number of test cases")
    optimization_run_id: str = Field(..., description="ID of the optimization run")
    algorithm_used: str = Field(..., description="Algorithm that generated this config")
    version: str = Field(..., description="Config version")
    generation: Optional[int] = Field(None, description="Generation number in evolutionary algorithms")
    metrics: Optional[Dict[str, Any]] = Field(None, description="Performance metrics")
    status: Optional[str] = Field("candidate", description="Config status")
    replaces_config_id: Optional[str] = Field(None, description="ID of config this replaces")


class ConvergenceConfigResponse(BaseModel):
    """Standard API response wrapper"""
    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None


class BatchSaveResult(BaseModel):
    """Result of batch save operation"""
    success: bool
    config_ids: List[str]
    count: int


class PromoteResult(BaseModel):
    """Result of promote operation"""
    archived_count: int
    promoted_count: int


class SystemStats(BaseModel):
    """System-wide statistics"""
    total_configs: int
    active_configs: int
    candidate_configs: int
    archived_configs: int
    best_score: float
    avg_score: float
    total_usage: int
    avg_success_rate: float
    last_updated: float
    last_deployed: Optional[float] = None

