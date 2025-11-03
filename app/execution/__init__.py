"""
Execution System - Universal widget/artifact execution.

Replaces:
- assignment_orchestrator.py (786 lines)
- project_widgets/runner.py (533 lines)
- widget_runner.py + service (200 lines)

Architecture:
- factory.py: Entry point execute(config)
- decision_engine.py: Continuous decision-making
- models/execution_models.py: ExecutionConfig, ExecutionDecision, ExecutionResult
- handlers/: Execution handlers by scope
- shared/: Reusable helpers
"""

from app.execution.factory import execute
from app.models.execution_models import (
    ExecutionConfig,
    ExecutionScope,
    ExecutionMode,
    ExecutionResult,
    ExecutionDecision
)
from app.execution.decision_engine import ExecutionDecisionEngine

# Import handlers to trigger registration
import app.execution.handlers  # noqa: F401

__all__ = [
    "execute",
    "ExecutionConfig",
    "ExecutionScope",
    "ExecutionMode",
    "ExecutionResult",
    "ExecutionDecision",
    "ExecutionDecisionEngine"
]

