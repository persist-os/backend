"""
Execution Plan Generator Runner

Orchestrates the complete plan generation workflow following established patterns.
Uses create_agent_invocation for unified pipeline with telemetry.
"""

import logging
import time
from typing import Dict, Any, Optional, List

from app.agents.agent_factory import create_agent_invocation, AgentConfig, AIModelConfig
from app.models.agent_invocation_models import AgentInvocationConfig
from app.models.project_execution_models import ExecutionPlan, ExecutionPlanCreate, PlanStep, ExecutionPlanResponse
from app.convex_toolkit.api.project_widgets_convex import get_all_project_widgets
from app.utils.runoutput_utils import extract_content_from_runoutput
from app.utility.json_repair import repair_and_parse_json
from pydantic import ValidationError


logger = logging.getLogger(__name__)


class PlanGeneratorRunner:
    """Orchestrates the complete execution plan generation workflow."""
    
    async def generate_plan(
        self,
        user_id: str,
        project_id: str,
        project_name: str,
        project_domain: str
    ) -> ExecutionPlanResponse:
        """
        Generate execution plan using AI agent.
        Returns ExecutionPlanCreate (not saved to DB).
        
        Args:
            user_id: User ID
            project_id: Project ID
            project_name: Project name
            project_domain: Project domain/type
            
        Returns:
            ExecutionPlanResponse with ExecutionPlanCreate instance
        """
        try:
            start_time = time.time()
            logger.info(f"[PlanRunner] Starting plan generation - project: {project_id}")
            
            # Step 1: Get widgets (using StandardConvexResponse pattern)
            widgets_result = await get_all_project_widgets(project_id, user_id)
            
            if not widgets_result.success or not widgets_result.data:
                return ExecutionPlanResponse(
                    success=False,
                    error=widgets_result.error or "No widgets found for project"
                )
            
            widgets = widgets_result.data
            logger.info(f"[PlanRunner] Found {len(widgets)} widgets")
            
            # Step 2: Build context for AI
            widgets_context = self._build_widgets_context(widgets)
            plan_prompt = self._build_plan_prompt(project_name, project_domain, widgets_context)
            
            # Step 3: Create agent invocation (unified pipeline with telemetry)
            logger.debug("[PlanRunner] Creating agent invocation...")
            invocation = create_agent_invocation(
                user_id=user_id,
                agent_config=AgentConfig(
                    agent_type="plan_generator",
                    provider="google",
                    model_id="gemini-2.0-flash-exp",
                    model_settings=AIModelConfig(
                        temperature=0.2,  # Low temp for deterministic planning
                        max_tokens=2048
                    ),
                    additional_context={
                        "project_id": project_id,
                        "project_name": project_name,
                        "project_domain": project_domain
                    }
                ),
                invocation_config=AgentInvocationConfig(
                    user_id=user_id,
                    telemetry_context={
                        "agentType": "plan_generator",
                        "projectId": project_id,
                        "projectName": project_name
                    }
                )
            )
            
            # Execute agent with unified pipeline
            logger.debug("[PlanRunner] Executing agent...")
            result = await invocation.execute(input=plan_prompt)
            
            # Step 4: Extract and parse response (robust parsing)
            response_content = extract_content_from_runoutput(
                result.run_output,  # invocation returns AgentInvocationResult
                fallback_content="{}"
            )
            
            logger.debug(f"[PlanRunner] Parsing response ({len(response_content)} chars)...")
            plan = self._parse_plan_response(response_content, user_id, project_id, widgets)
            
            if not plan:
                return ExecutionPlanResponse(
                    success=False,
                    error="Failed to parse plan response"
                )
            
            processing_time = time.time() - start_time
            logger.info(f"[PlanRunner] Generated plan with {len(plan.steps)} steps ({processing_time:.1f}s)")
            
            return ExecutionPlanResponse(
                success=True,
                plan=plan
            )
            
        except Exception as e:
            logger.error(f"[PlanRunner] Generation failed: {e}", exc_info=True)
            return ExecutionPlanResponse(
                success=False,
                error=str(e)
            )
    
    def _build_widgets_context(self, widgets: List[Dict[str, Any]]) -> str:
        """Build formatted context about available widgets."""
        context_parts = []
        
        for widget in widgets:
            widget_info = {
                "id": widget.get("widget_id", "unknown"),
                "title": widget.get("title", "Untitled"),
                "stage": widget.get("workflow_stage", "unknown"),
                "frequency": widget.get("frequency_recommendation", "on_demand"),
                "inputs": widget.get("input_sources", []),
                "outputs": widget.get("output_types", [])
            }
            
            context_parts.append(
                f"Widget: {widget_info['title']}\n"
                f"  ID: {widget_info['id']}\n"
                f"  Stage: {widget_info['stage']}\n"
                f"  Frequency: {widget_info['frequency']}\n"
                f"  Inputs: {', '.join(widget_info['inputs']) if widget_info['inputs'] else 'none'}\n"
                f"  Outputs: {', '.join(widget_info['outputs']) if widget_info['outputs'] else 'none'}"
            )
        
        return "\n\n".join(context_parts)
    
    def _build_plan_prompt(
        self,
        project_name: str,
        project_domain: str,
        widgets_context: str
    ) -> str:
        """Build prompt for plan generation."""
        return f"""Generate an execution plan for project: {project_name} ({project_domain})

Available widgets with orchestration metadata:

{widgets_context}

Generate a JSON execution plan with steps in optimal order. Follow the instructions to create a complete plan."""
    
    def _normalize_timing(self, timing_str: str) -> str:
        """Normalize AI timing output to expected format."""
        timing = timing_str.strip().lower()
        
        # Already correct format
        if timing == "now":
            return "now"
        
        if timing.startswith("in_") and ("_minutes" in timing or "_hours" in timing):
            return timing
        
        # Normalize "5 minutes" → "in_5_minutes"
        # Normalize "2 hours" → "in_2_hours"
        import re
        match = re.match(r'^(\d+)\s*(minute|hour)s?$', timing)
        if match:
            num, unit = match.groups()
            return f"in_{num}_{unit}s"
        
        # Normalize "daily" or "weekly" to reasonable defaults
        if "daily" in timing:
            return "in_24_hours"
        if "weekly" in timing:
            return "in_168_hours"
        
        # Default to "now" if can't parse
        logger.warning(f"[PlanRunner] Could not normalize timing '{timing_str}', defaulting to 'now'")
        return "now"
    
    def _parse_plan_response(
        self,
        response_content: str,
        user_id: str,
        project_id: str,
        widgets: List[Dict[str, Any]]
    ) -> Optional[ExecutionPlan]:
        """Parse AI response into ExecutionPlan using robust JSON repair."""
        try:
            # Use robust JSON repair utility (handles all LLM quirks)
            parsed_data, error = repair_and_parse_json(
                response_content,
                context="plan_generation"
            )
            
            if error or not parsed_data:
                logger.error(f"[PlanRunner] JSON parsing failed: {error}")
                return None
            
            # Build widget lookup for enrichment
            widget_lookup = {w.get("widget_id"): w for w in widgets if w.get("widget_id")}
            
            # Parse steps
            steps = []
            for idx, step_data in enumerate(parsed_data.get("steps", []), 1):
                widget_id = step_data.get("widgetId", "")
                widget = widget_lookup.get(widget_id)
                
                # Normalize timing to expected format
                raw_timing = step_data.get("timing", "now")
                normalized_timing = self._normalize_timing(raw_timing)
                
                step = PlanStep(
                    widget_id=widget_id,
                    widget_title=widget.get("title") if widget else "Unknown Widget",
                    execution_order=step_data.get("executionOrder", idx),
                    timing=normalized_timing,
                    rationale=step_data.get("rationale", ""),
                    expected_output=step_data.get("expectedOutput", ""),
                    dependencies=step_data.get("dependencies", []),
                    skip_recommended=step_data.get("skipRecommended", False),
                    skip_reason=step_data.get("skipReason")
                )
                steps.append(step)
            
            # Calculate total duration estimate
            total_minutes = sum(
                10 if step.timing == "now"
                else 20 if "minute" in step.timing.lower()
                else 60 for step in steps
            )
            
            # Build creation model - Convex generates plan_id, created_at, status
            plan = ExecutionPlanCreate(
                user_id=user_id,
                project_id=project_id,
                steps=steps,
                total_estimated_duration_minutes=total_minutes
                # NO plan_id - Convex generates
                # NO created_at - Convex generates
                # NO status - Convex generates
            )
            
            return plan
            
        except (ValidationError, KeyError, TypeError) as e:
            logger.error(f"[PlanRunner] Plan parsing error: {e}", exc_info=True)
            return None

