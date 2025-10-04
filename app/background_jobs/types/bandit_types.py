from enum import Enum
from typing import Dict, Any, Callable
from dataclasses import dataclass

@dataclass
class TriggerArmConfig:
    """Configuration for a single MAB arm (trigger strategy)"""
    arm_id: str
    arm_name: str
    check_function: Callable[[Dict[str, float]], bool]
    description: str

@dataclass
class UserState:
    """Current user state for MAB decision"""
    semantic_drift: float
    activity_velocity: float
    hours_since_last: float
    crystal_count: int
    active_crystals: int
    formations_since_last: int

@dataclass
class BanditArmState:
    """Current state of a MAB arm"""
    arm_id: str
    arm_name: str
    alpha: float
    beta: float
    total_pulls: int
    avg_reward: float
    mean_estimate: float
    sampled_value: float = 0.0

@dataclass
class BanditDecision:
    """Result of MAB decision"""
    should_trigger: bool
    selected_arm: str
    confidence: float
    all_arms_state: list  # List[BanditArmState]
    state_snapshot: UserState

