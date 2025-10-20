"""
Convergence Storage Type Definitions

CRITICAL: These types MUST match heycontent-web/convex/types/convergenceStorage.ts exactly
Any changes here should be mirrored in TypeScript and vice versa.
"""

from typing import Any, Dict, Optional, List, Literal
from pydantic import BaseModel, Field


# ============================================================================
# RL TRAINING DATA TYPES
# ============================================================================

RLRecordType = Literal["episode", "trajectory", "agent_legacy", "training_run"]


class RLTrainingData(BaseModel):
    """
    RL training data entry - MUST match Convex schema exactly
    
    Schema-first architecture: mirrors convergence_rl_training_data table
    """
    rl_key: str = Field(..., description="Unique key for this RL record")
    rl_record_type: RLRecordType = Field(..., description="Type of RL record")
    agent_id: str = Field(..., description="Agent this data belongs to")
    civilization_id: Optional[str] = Field(None, description="Multi-agent evolution group")
    station: Optional[str] = Field(None, description="Station/environment identifier")
    reward_score: Optional[float] = Field(None, description="RL reward (0-1)")
    fitness_score: Optional[float] = Field(None, description="Overall fitness score")
    episode_timestamp: float = Field(..., description="When this episode occurred")
    success: Optional[bool] = Field(None, description="Did episode succeed?")
    rl_episode_data: Dict[str, Any] = Field(..., description="Complete episode data")


# ============================================================================
# OPTIMIZATION EXPERIMENT TYPES
# ============================================================================


class OptimizationExperiment(BaseModel):
    """
    Optimization experiment entry - MUST match Convex schema exactly
    
    Schema-first architecture: mirrors convergence_optimization_experiments table
    """
    experiment_id: str = Field(..., description="Unique experiment identifier")
    optimization_run_id: str = Field(..., description="Parent optimization run")
    system_name: str = Field(..., description="System being optimized")
    algorithm_name: str = Field(..., description="Algorithm used")
    test_case_id: str = Field(..., description="Test case identifier")
    tested_config: Dict[str, Any] = Field(..., description="Configuration tested")
    generation_number: Optional[int] = Field(None, description="Generation (for evolutionary)")
    experiment_score: float = Field(..., description="Performance score (0-1)")
    test_passed: bool = Field(..., description="Did test pass?")
    latency_ms: Optional[float] = Field(None, description="Performance timing")
    cost_usd: Optional[float] = Field(None, description="API/compute cost")
    full_metrics: Optional[Dict[str, Any]] = Field(None, description="Additional metrics")
    session_id: Optional[str] = Field(None, description="Session identifier")
    experiment_timestamp: float = Field(..., description="When experiment ran")


# ============================================================================
# OPTIMIZATION RUN TYPES
# ============================================================================


class OptimizationRun(BaseModel):
    """
    Optimization run entry - MUST match Convex schema exactly
    
    Schema-first architecture: mirrors convergence_optimization_runs table
    """
    run_id: str = Field(..., description="Unique run identifier")
    system_name: str = Field(..., description="System being optimized")
    algorithm_name: str = Field(..., description="Algorithm used")
    run_started_at: float = Field(..., description="Run start timestamp")
    run_completed_at: Optional[float] = Field(None, description="Run completion timestamp")
    total_duration_ms: Optional[float] = Field(None, description="Total run duration")
    total_experiments_run: int = Field(..., description="Number of experiments")
    best_experiment_score: float = Field(..., description="Best score achieved")
    avg_experiment_score: float = Field(..., description="Average score")
    experiments_by_generation: Optional[List[Dict[str, Any]]] = Field(
        None, description="Per-generation stats"
    )
    winning_config_id: Optional[str] = Field(None, description="Winner config ID")
    winning_config_snapshot: Optional[Dict[str, Any]] = Field(
        None, description="Winner config snapshot"
    )
    total_generations: Optional[int] = Field(None, description="Total generations")
    convergence_achieved: Optional[bool] = Field(None, description="Did it converge?")


# ============================================================================
# RESPONSE TYPES
# ============================================================================


class StorageResponse(BaseModel):
    """Standard API response wrapper for storage operations"""
    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None


class BatchSaveRLResult(BaseModel):
    """Result of batch RL data save"""
    success: bool
    record_ids: List[str]
    count: int


class BatchSaveExperimentsResult(BaseModel):
    """Result of batch experiments save"""
    success: bool
    experiment_ids: List[str]
    count: int


class SystemOptimizationStats(BaseModel):
    """System-wide optimization statistics"""
    total_runs: int
    completed_runs: int
    best_score_ever: float
    avg_best_score: float
    total_experiments: int
    avg_experiments_per_run: float
    convergence_rate: float
    last_run_timestamp: Optional[float] = None

