"""
Project Execution Plan Generator

Minimal plan generation service using existing patterns.
Leverages existing widget queries and agent factory.
"""

import logging
import time
import json
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.agents.agent_factory import create_agent, AgentConfig, AIModelConfig
from app.models.project_execution_models import ExecutionPlan, PlanStep, ExecutionPlanResponse
from app.convex_toolkit.api.project_widgets_convex import get_widgets_by_workflow_stage
from app.utils.runoutput_utils import extract_content_from_runoutput
from pydantic import ValidationError

logger = logging.getLogger(__name__)


async def generate_execution_plan(
    user_id: str,
    project_id: str,
    project_name: str,
    project_domain: str
) -> ExecutionPlanResponse:
    """
    Generate AI execution plan for project widgets.
    
    Uses existing widget orchestration metadata to create intelligent plan.
    """
    try:
        start_time = time.time()
        
        # Get all widgets with orchestration metadata (using existing toolkit)
        widgets_response = await get_widgets_by_workflow_stage(project_id, user_id)
        
        if not widgets_response.success or not widgets_response.data:
            return ExecutionPlanResponse(
                success=False,
                error="No widgets found for project"
            )
        
        widgets = widgets_response.data
        logger.info(f"[PlanGen] Found {len(widgets)} widgets for project {project_id}")
        
        # Prepare context for AI
        widgets_context = _build_widgets_context(widgets)
        
        # Create planning agent (using existing agent factory)
        agent_config = AgentConfig(
            agent_type="plan_generator",
            model_settings=AIModelConfig(
                temperature=0.3,  # Lower temp for consistent planning
                max_tokens=2048
            )
        )
        
        agent = create_agent(
            user_id=user_id,
            session_id=f"plan_{project_id}_{int(time.time())}",
            user_info=f"Project: {project_name} (Domain: {project_domain})",
            agent_config=agent_config
        )
        
        # Generate plan using AI
        plan_prompt = _build_plan_prompt(project_name, project_domain, widgets_context)
        
        result = agent.run(
            input=plan_prompt,
            stream=False,
            add_to_memory=False
        )
        
        # Extract and parse response
        response_content = extract_content_from_runoutput(
            result,
            fallback_content="{}"
        )
        
        # Parse JSON response
        plan = _parse_plan_response(response_content, user_id, project_id)
        
        processing_time = time.time() - start_time
        logger.info(f"[PlanGen] Generated plan with {len(plan.steps)} steps in {processing_time:.2f}s")
        
        return ExecutionPlanResponse(
            success=True,
            plan=plan
        )
        
    except Exception as e:
        logger.error(f"[PlanGen] Failed: {e}", exc_info=True)
        return ExecutionPlanResponse(
            success=False,
            error=str(e)
        )


def _build_widgets_context(widgets: List[Dict[str, Any]]) -> str:
    """Build context string from widgets."""
    context_parts = []
    
    for widget in widgets:
        widget_info = [
            f"Widget: {widget.get('title', 'Unknown')}",
            f"  ID: {widget.get('widget_id', 'unknown')}",
            f"  Type: {widget.get('widget_type', 'unknown')}",
            f"  Workflow Stage: {widget.get('workflow_stage', 'unknown')}",
        ]
        
        # Add orchestration metadata if present
        if widget.get('input_requirements'):
            widget_info.append(f"  Needs: {', '.join(widget['input_requirements'])}")
        
        if widget.get('dependency_hints', {}).get('should_run_after'):
            widget_info.append(f"  After: {', '.join(widget['dependency_hints']['should_run_after'])}")
        
        if widget.get('execution_profile', {}).get('frequency_suggestion'):
            widget_info.append(f"  Frequency: {widget['execution_profile']['frequency_suggestion']}")
        
        context_parts.append("\n".join(widget_info))
    
    return "\n\n".join(context_parts)


def _build_plan_prompt(project_name: str, project_domain: str, widgets_context: str) -> str:
    """Build prompt for plan generation."""
    return f"""Generate an execution plan for project: {project_name} ({project_domain})

Available widgets with orchestration metadata:

{widgets_context}

Generate a JSON execution plan with steps in order. Consider:
- Workflow stages (gathering → analysis → synthesis → tracking → reporting)
- Dependencies between widgets
- Frequency suggestions
- Input requirements

Return JSON format:
{{
  "steps": [
    {{
      "widgetId": "widget_id",
      "executionOrder": 1,
      "timing": "now",
      "rationale": "Why this widget should run",
      "expectedOutput": "What this will produce",
      "dependencies": [],
      "skipRecommended": false
    }}
  ]
}}

IMPORTANT: Return ONLY valid JSON, no markdown formatting."""


def _parse_plan_response(response_content: str, user_id: str, project_id: str) -> ExecutionPlan:
    """Parse AI response into ExecutionPlan."""
    try:
        # Remove markdown if present
        cleaned = response_content.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        if cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()
        
        # Parse JSON
        data = json.loads(cleaned)
        
        # Build plan
        steps = []
        for step_data in data.get("steps", []):
            step = PlanStep(
                widget_id=step_data.get("widgetId", ""),
                execution_order=step_data.get("executionOrder", 0),
                timing=step_data.get("timing", "now"),
                rationale=step_data.get("rationale", ""),
                expected_output=step_data.get("expectedOutput", ""),
                dependencies=step_data.get("dependencies", []),
                skip_recommended=step_data.get("skipRecommended", False),
                skip_reason=step_data.get("skipReason")
            )
            steps.append(step)
        
        # Calculate duration
        total_minutes = sum(
            10 if step.timing == "now"
            else 20 if "minutes" in step.timing
            else 60 for step in steps
        )
        
        plan = ExecutionPlan(
            plan_id=f"plan_{project_id}_{int(time.time())}",
            user_id=user_id,
            project_id=project_id,
            steps=steps,
            total_estimated_duration_minutes=total_minutes,
            created_at=time.time()
        )
        
        return plan
        
    except (json.JSONDecodeError, ValidationError) as e:
        logger.error(f"[PlanGen] Parse failed: {e}")
        # Return empty plan on parse failure
        return ExecutionPlan(
            plan_id=f"plan_{project_id}_{int(time.time())}",
            user_id=user_id,
            project_id=project_id,
            steps=[],
            total_estimated_duration_minutes=0,
            created_at=time.time()
        )

