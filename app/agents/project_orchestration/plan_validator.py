"""
Plan Validation Logic

Validates execution plans before execution for safety.
"""

import logging
from typing import List, Dict, Any, Set, Optional, Tuple
from app.models.project_execution_models import ExecutionPlan, PlanStep

logger = logging.getLogger(__name__)


async def validate_plan(
    plan: ExecutionPlan,
    available_widgets: List[Dict[str, Any]]
) -> Tuple[bool, Optional[str]]:
    """
    Validate execution plan before execution.
    
    Args:
        plan: ExecutionPlan to validate
        available_widgets: List of available widgets
        
    Returns:
        (is_valid, error_message)
    """
    try:
        # Build widget ID set for fast lookup
        widget_ids = {w.get("widget_id") for w in available_widgets if w.get("widget_id")}
        
        # Validate all steps
        for step in plan.steps:
            # Check widget exists
            if step.widget_id not in widget_ids:
                return False, f"Widget not found: {step.widget_id}"
            
            # Check dependencies exist
            for dep_id in step.dependencies:
                if dep_id not in widget_ids:
                    return False, f"Dependency widget not found: {dep_id}"
        
        # Check for circular dependencies
        has_cycle, cycle_error = _check_circular_dependencies(plan.steps)
        if has_cycle:
            return False, cycle_error
        
        # Validate execution order
        order_valid, order_error = _validate_execution_order(plan.steps)
        if not order_valid:
            return False, order_error
        
        logger.info(f"[PlanValidator] Plan validation passed: {plan.plan_id}")
        return True, None
        
    except Exception as e:
        logger.error(f"[PlanValidator] Validation error: {e}", exc_info=True)
        return False, f"Validation error: {str(e)}"


def _check_circular_dependencies(steps: List[PlanStep]) -> Tuple[bool, Optional[str]]:
    """
    Check for circular dependencies in plan steps.
    
    Returns:
        (has_cycle, error_message)
    """
    # Build dependency graph
    graph: Dict[str, Set[str]] = {}
    for step in steps:
        graph[step.widget_id] = set(step.dependencies)
    
    # DFS to detect cycles
    visited: Set[str] = set()
    rec_stack: Set[str] = set()
    
    def has_cycle_util(node: str) -> bool:
        visited.add(node)
        rec_stack.add(node)
        
        for neighbor in graph.get(node, set()):
            if neighbor not in visited:
                if has_cycle_util(neighbor):
                    return True
            elif neighbor in rec_stack:
                return True
        
        rec_stack.remove(node)
        return False
    
    # Check all nodes
    for widget_id in graph:
        if widget_id not in visited:
            if has_cycle_util(widget_id):
                return True, f"Circular dependency detected involving: {widget_id}"
    
    return False, None


def _validate_execution_order(steps: List[PlanStep]) -> Tuple[bool, Optional[str]]:
    """
    Validate that execution order respects dependencies.
    
    Returns:
        (is_valid, error_message)
    """
    # Build execution order map
    order_map = {step.widget_id: step.execution_order for step in steps}
    
    # Check each step's dependencies come before it
    for step in steps:
        step_order = step.execution_order
        
        for dep_id in step.dependencies:
            dep_order = order_map.get(dep_id)
            
            if dep_order is None:
                return False, f"Dependency {dep_id} not in execution plan"
            
            if dep_order >= step_order:
                return False, f"Widget {step.widget_id} depends on {dep_id} but runs before/with it"
    
    return True, None

