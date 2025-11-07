"""
Orchestrator Service - Background widget orchestration analysis.

Lyra Track 1: Dual-agent chat architecture.
This service runs after chat completes to analyze conversation and manage widgets.

Agent-to-Agent (A2A) Communication:
- Chat agent announces what it promised user
- Orchestrator announces what widgets it created/triggered
- A2A notes are structured + conversational
- All agents in the system can read these announcements
"""
from typing import Dict, Any, List, Optional
from pydantic import BaseModel
import logging
import asyncio

logger = logging.getLogger(__name__)


class A2ANote(BaseModel):
    """
    Agent-to-Agent communication note.
    
    Structured announcement for the agent network.
    Conversational AND machine-readable.
    """
    agent_id: str  # "chat" or "orchestrator"
    announcement: str  # Conversational message for other agents
    promised_actions: List[str] = []  # What this agent committed to
    completed_actions: List[str] = []  # What this agent did
    widget_families_suggested: List[str] = []  # Widget types to use
    suggested_title: Optional[str] = None  # Suggested conversation/project title
    metadata: Dict[str, Any] = {}  # Additional structured data


class OrchestratorService:
    """
    Background orchestration service for widget management.
    
    Follows Echo's context-enriched style from Track 2.
    """
    
    async def analyze_and_orchestrate(
        self,
        user_id: str,
        project_id: str,
        chat_output: str,
        conversation_id: Optional[str] = None
    ) -> A2ANote:
        """
        Run orchestrator analysis and return A2A notes.
        
        Gets chat's A2A report from Convex, enriched context from Nexus,
        then decides what widgets to create/trigger.
        
        Args:
            user_id: User ID
            project_id: Project context
            chat_output: What chat said to user
            conversation_id: Optional conversation ID (from context if available)
        
        Returns:
            A2ANote: Orchestrator's announcement to agent network
        """
        logger.info(f"[OrchestratorService] 🎯 START orchestration for project {project_id}")
        logger.debug(f"[OrchestratorService] Chat output length: {len(chat_output)} chars")
        
        try:
            from app.agents.agent_factory import run_agent
            
            # Get enriched context from Nexus
            logger.info(f"[OrchestratorService] 📊 Fetching enriched context...")
            enriched_context = await self.get_enriched_context(user_id, project_id)
            
            existing_widget_count = len(enriched_context.get("existing_widgets", []))
            goal_count = len(enriched_context.get("project_goals", []))
            constraint_count = len(enriched_context.get("user_constraints", []))
            
            logger.info(
                f"[OrchestratorService] Context loaded: "
                f"{existing_widget_count} widgets, {goal_count} goals, {constraint_count} constraints"
            )
            
            # Build orchestrator input
            logger.debug(f"[OrchestratorService] 📝 Formatting orchestrator input...")
            orchestrator_input = self._format_input(
                chat_output=chat_output,
                enriched_context=enriched_context
            )
            
            logger.debug(f"[OrchestratorService] Input formatted ({len(orchestrator_input)} chars)")
            
            # Run orchestrator WITHOUT tools (outputs structured analysis)
            logger.info(f"[OrchestratorService] 🤖 Running orchestrator agent...")
            
            # Get conversation_id for project
            conversation_id = await self._get_project_conversation_id(
                project_id, user_id, conversation_id
            )
            
            # Import structured output model
            from app.models.orchestrator_models import OrchestratorDecision
            
            # Run orchestrator with structured output (NO TOOLS)
            result = await run_agent(
                user_id=user_id,
                input=orchestrator_input,
                agent_type="orchestrator",
                tools=[],  # NO TOOLS
                output_schema=OrchestratorDecision,  # Structured JSON output
                project_id=project_id,
                session_id=conversation_id,
                stream=False
            )
            
            logger.info(f"[OrchestratorService] ✅ Orchestrator agent completed")
            
            # Extract structured decision
            if hasattr(result, 'output_data'):
                decision = result.output_data  # Should be OrchestratorDecision object
            elif hasattr(result, 'run_output') and result.run_output:
                decision = result.run_output.content
            else:
                logger.error(f"[OrchestratorService] Failed to extract decision from result type: {type(result)}")
                decision = None
            
            if not decision:
                logger.error(f"[OrchestratorService] No decision extracted - skipping orchestration")
                return A2ANote(
                    agent_id="orchestrator",
                    announcement="Orchestration failed - no decision",
                    completed_actions=[],
                    metadata={"error": "No decision extracted", "project_id": project_id}
                )
            
            logger.info(f"[OrchestratorService] 📋 Decision action: {decision.widget_action.action}")
            
            # Post progress message to chat
            if conversation_id and decision.progress_message:
                from app.convex_toolkit.api.chat_convex import add_message_to_conversation
                import time
                
                try:
                    message = {
                        "content": decision.progress_message,
                        "role": "assistant",
                        "timestamp": int(time.time() * 1000),
                        "contentType": "orchestrator_progress"
                    }
                    
                    await add_message_to_conversation(
                        user_id=user_id,
                        conversation_id=conversation_id,
                        message=message
                    )
                    
                    logger.info(f"[OrchestratorService] ✅ Posted progress message")
                    
                except Exception as e:
                    logger.error(f"[OrchestratorService] ❌ Failed to post message: {e}")
            
            # Execute widget action programmatically
            widget_action_result = None
            if decision.widget_action.action == "create":
                widget_action_result = await self._create_widget_programmatically(
                    user_id=user_id,
                    project_id=project_id,
                    widget_name=decision.widget_action.widget_name,
                    mission=decision.widget_action.mission,
                    capabilities=decision.widget_action.capabilities,
                    orchestrator_vision=decision.analysis_summary  # Pass orchestrator's vision
                )
            elif decision.widget_action.action == "update":
                widget_action_result = await self._trigger_widget_update_programmatically(
                    user_id=user_id,
                    project_id=project_id,
                    widget_id=decision.widget_action.widget_id,
                    reason=decision.widget_action.update_reason
                )
            
            logger.info(f"[OrchestratorService] ✅ Analysis complete for project {project_id}")
            
            return A2ANote(
                agent_id="orchestrator",
                announcement=f"Action: {decision.widget_action.action}",
                completed_actions=[widget_action_result] if widget_action_result else [],
                metadata={
                    "action": decision.widget_action.action,
                    "widget_action_result": widget_action_result,
                    "existing_widgets": existing_widget_count,
                    "project_id": project_id
                }
            )
                
        except Exception as e:
            logger.error(
                f"[OrchestratorService] ❌ FAILED for project {project_id}: {e}", 
                exc_info=True
            )
            logger.error(f"[OrchestratorService] Error type: {type(e).__name__}")
            
            # Return error note (silent failure)
            return A2ANote(
                agent_id="orchestrator",
                announcement="Analysis failed - will retry on next message",
                metadata={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "project_id": project_id
                }
            )
    
    async def _get_project_conversation_id(
        self,
        project_id: str,
        user_id: str,
        conversation_id: Optional[str]
    ) -> Optional[str]:
        """Get conversation_id for project using toolkit (not direct API calls)."""
        if conversation_id:
            return conversation_id
        
        try:
            from app.convex_toolkit.api.chat_convex import get_or_create_project_conversation
            
            result = await get_or_create_project_conversation(
                project_id=project_id,
                user_id=user_id
            )
            
            if result.get("success"):
                found_id = result.get("data")
                if found_id:
                    logger.info(f"[OrchestratorService] Found project conversation: {found_id}")
                    return found_id
            
            logger.warning(f"[OrchestratorService] No conversation found for project {project_id}")
            return None
            
        except Exception as e:
            logger.error(f"[OrchestratorService] Failed to get conversation: {e}")
            return None
    
    async def _load_enriched_context(
        self,
        user_id: str,
        project_id: str
    ) -> Dict[str, Any]:
        """Load enriched context from Nexus."""
        logger.info(f"[OrchestratorService] 📊 Fetching enriched context...")
        context = await self.get_enriched_context(user_id, project_id)
        
        existing_widgets = context.get("existing_widgets", [])
        project_goals = context.get("assignment_fingerprint", {}).get("goals", [])
        project_constraints = context.get("assignment_fingerprint", {}).get("constraints", [])
        
        logger.info(
            f"[OrchestratorService] Context loaded: {len(existing_widgets)} widgets, "
            f"{len(project_goals)} goals, {len(project_constraints)} constraints"
        )
        
        return context
    
    def _build_orchestrator_prompt(
        self,
        chat_output: str,
        enriched_context: Dict[str, Any]
    ) -> str:
        """Build orchestrator input prompt from chat output and context."""
        existing_widgets = enriched_context.get("existing_widgets", [])
        project_goals = enriched_context.get("assignment_fingerprint", {}).get("goals", [])
        
        widget_list = "\n".join([
            f"  - {w.get('family_identity', {}).get('artifact_type', 'unknown')}: "
            f"{w.get('family_identity', {}).get('mission', 'No mission')}"
            for w in existing_widgets
        ]) if existing_widgets else "  (none)"
        
        return f"""
CHAT OUTPUT:
{chat_output}

PROJECT CONTEXT:
**EXISTING ARTIFACTS ({len(existing_widgets)}):**
{widget_list}

**PROJECT GOALS ({len(project_goals)}):**
{chr(10).join(f"  - {g}" for g in project_goals[:5])}

Analyze this chat exchange and decide what widgets to create or trigger.
"""
    
    async def get_enriched_context(
        self,
        user_id: str,
        project_id: str
    ) -> Dict[str, Any]:
        """
        Get enriched context using shared context enrichment service.
        
        Provides:
        - Project fingerprint insights
        - Project cognitive field
        - Existing widgets
        - Existing artifacts
        - Project goals and constraints
        """
        try:
            from app.agents.shared.context_enrichment_service import context_enrichment_service
            
            # Use shared context enrichment service with all project features enabled
            enrichment = await context_enrichment_service.enrich_context(
                user_id=user_id,
                user_message="",  # Orchestrator doesn't need vector search
                use_vector_search=False,
                include_user_info=False,  # Don't need user info
                project_id=project_id,
                include_widgets=True,  # Get existing widgets
                include_artifacts=True,  # Get existing artifacts  
                include_cognitive_field=True  # Get project cognitive field
            )
            
            # Extract what we need from enrichment
            # Use 'or' operator to coerce None values to empty dicts (dict.get() default only applies when key is missing)
            fingerprint = enrichment.get("assignment_fingerprint") or {}
            cognitive_field = enrichment.get("project_cognitive_field") or {}
            cognitive_layers = cognitive_field.get("layers") or {}
            
            logger.debug(
                f"[OrchestratorService] Context enrichment: "
                f"{enrichment['enrichment_metadata']['widget_count']} widgets, "
                f"{enrichment['enrichment_metadata']['artifact_count']} artifacts"
            )
            
            return {
                "user_id": user_id,  # Inject for tools
                "project_id": project_id,  # Inject for tools
                "fingerprint": fingerprint,
                "cognitive_layers": cognitive_layers,
                "cognitive_field": cognitive_field,
                "existing_widgets": enrichment.get("existing_widgets", []),
                "existing_artifacts": enrichment.get("existing_artifacts", []),
                "project_goals": self._extract_goals(fingerprint, cognitive_layers),
                "user_constraints": self._extract_constraints(fingerprint, cognitive_layers)
            }
            
        except Exception as e:
            logger.error(f"[OrchestratorService] Failed to get context: {e}", exc_info=True)
            return {}
    
    def _extract_goals(self, fingerprint: Dict, cognitive_layers: Dict) -> List[str]:
        """Extract user goals from intelligence."""
        goals = []
        
        if "insights" in fingerprint:
            for insight in fingerprint["insights"]:
                if insight.get("category") in ["goal", "success_vision"]:
                    goals.append(insight.get("text", ""))
        
        if "layer_0" in cognitive_layers:
            layer_0 = cognitive_layers["layer_0"]
            if isinstance(layer_0, dict):
                goals.extend(layer_0.get("goals", []))
        
        return goals
    
    def _extract_constraints(self, fingerprint: Dict, cognitive_layers: Dict) -> List[str]:
        """Extract user constraints from intelligence."""
        constraints = []
        
        if "insights" in fingerprint:
            for insight in fingerprint["insights"]:
                if insight.get("category") in ["constraint", "requirement"]:
                    constraints.append(insight.get("text", ""))
        
        if "layer_1" in cognitive_layers:
            layer_1 = cognitive_layers["layer_1"]
            if isinstance(layer_1, dict):
                constraints.extend(layer_1.get("constraints", []))
        
        return constraints
    
    async def _create_widget_programmatically(
        self,
        user_id: str,
        project_id: str,
        widget_name: Optional[str],
        mission: Optional[str],
        capabilities: Optional[List[str]],
        orchestrator_vision: Optional[str] = None
    ) -> Optional[str]:
        """Create widget programmatically using toolkit function."""
        if not widget_name or not mission or not capabilities:
            logger.warning(f"[OrchestratorService] Missing widget creation params - skipping")
            return None
            
        try:
            from app.convex_toolkit.api.assignment_fingerprint import get_assignment_fingerprint
            from app.agents.project_widgets.runner import generate_single_widget_family
            
            logger.info(f"[OrchestratorService] 🔧 Creating widget: {widget_name}")
            
            # Get ASSIGNMENT fingerprint (not just project fingerprint)
            assignment_response = await get_assignment_fingerprint(project_id, user_id)
            assignment_fingerprint = {}
            fingerprint_id = None
            
            if assignment_response.success and assignment_response.data:
                fingerprint_data = assignment_response.data
                fingerprint_id = fingerprint_data.get("_id")
                # Extract fingerprint dict (may be nested or flat)
                assignment_fingerprint = fingerprint_data.get("fingerprint", fingerprint_data)
                logger.info(f"[OrchestratorService] Using assignment fingerprint: {fingerprint_id}")
            else:
                logger.warning(f"[OrchestratorService] No assignment fingerprint - widget will work with available context")
            
            # Map capabilities to widget_type
            widget_type = "task_tracker" if "tracker" in capabilities else (capabilities[0] if capabilities else "analysis")
            
            # Build widget need with orchestrator's vision
            widget_need = {
                "widget_type": widget_type,
                "priority": "high",
                "rationale": mission,
                "capabilities": capabilities,
                "config": {},
                "orchestrator_vision": orchestrator_vision  # Orchestrator drives the vision
            }
            
            # Generate widget with assignment fingerprint
            result = await asyncio.wait_for(
                generate_single_widget_family(
                    widget_need=widget_need,
                    assignment_fingerprint=assignment_fingerprint,  # Use assignment fingerprint
                    project_id=project_id,
                    fingerprint_id=fingerprint_id,
                    user_id=user_id
                ),
                timeout=30.0
            )
            
            if result.success:
                widgets_id = result.widgets_id  # This is the layout ID from Convex
                logger.info(f"[OrchestratorService] ✅ Widget created: {widgets_id}")
                return widgets_id
            else:
                error_msg = result.error or "Unknown error"
                logger.error(f"[OrchestratorService] ❌ Widget creation failed: {error_msg}")
                return None
                
        except asyncio.TimeoutError:
            logger.error(f"[OrchestratorService] ❌ Widget creation timed out")
            return None
        except Exception as e:
            logger.error(f"[OrchestratorService] ❌ Exception creating widget: {e}", exc_info=True)
            return None
    
    async def _trigger_widget_update_programmatically(
        self,
        user_id: str,
        project_id: str,
        widget_id: Optional[str],
        reason: Optional[str]
    ) -> Optional[str]:
        """Trigger widget update programmatically using toolkit function."""
        if not widget_id:
            logger.warning(f"[OrchestratorService] No widget_id provided - skipping update")
            return None
            
        try:
            from app.background_jobs.types.job_types import JobType, WidgetExecutionPayload
            from app.background_jobs.job_trigger import trigger_background_job
            
            logger.info(f"[OrchestratorService] 🔧 Triggering widget update: {widget_id}")
            
            # Create payload for widget execution
            payload = WidgetExecutionPayload(
                widget_id=widget_id,
                project_id=project_id,
                user_id=user_id,
                scheduled=False,
                execution_prompt=f"Orchestrator trigger: {reason or 'Check for updates'}",
                metadata={"trigger_source": "orchestrator", "trigger_reason": reason}
            )
            
            # Enqueue background job
            job_id = await trigger_background_job(
                job_type=JobType.WIDGET_EXECUTION,
                user_id=user_id,
                payload=payload.model_dump()
            )
            
            if job_id:
                logger.info(f"[OrchestratorService] ✅ Widget update triggered: {widget_id} (job: {job_id})")
                return widget_id
            else:
                logger.error(f"[OrchestratorService] ❌ Widget update failed: {widget_id}")
                return None
                
        except Exception as e:
            logger.error(f"[OrchestratorService] ❌ Exception triggering update: {e}", exc_info=True)
            return None

    def _format_input(
        self,
        chat_output: str,
        enriched_context: Dict[str, Any]
    ) -> str:
        """
        Format input prompt for orchestrator.
        
        Orchestrator reads chat output directly and decides what to do.
        """
        
        # Format existing widgets
        widgets = enriched_context.get("existing_widgets") or []
        # Ensure widgets is a list (defensive programming)
        if not isinstance(widgets, list):
            widgets = []
        
        widget_info = []
        for w in widgets:
            mission = w.get("familyIdentity", {}).get("mission", "No mission")
            widget_info.append(f"  - {w.get('name', 'Unnamed')}: {mission}")
        
        # Format existing artifacts
        artifacts = enriched_context.get("existing_artifacts") or []
        # Ensure artifacts is a list (defensive programming)
        if not isinstance(artifacts, list):
            artifacts = []
        
        artifact_info = []
        for a in artifacts[:5]:  # Show first 5
            artifact_type = a.get("artifactType", "unknown")
            title = a.get("title", "Untitled")
            artifact_info.append(f"  - {artifact_type}: {title}")
        
        if len(artifacts) > 5:
            artifact_info.append(f"  ... and {len(artifacts) - 5} more")
        
        # Extract goals and constraints for context
        project_goals = enriched_context.get('project_goals', [])
        user_constraints = enriched_context.get('user_constraints', [])
        
        return f"""
**CHAT SAID TO USER:**
{chat_output}

**PROJECT CONTEXT:**
Goals: {', '.join(project_goals) if project_goals else 'None yet'}
Constraints: {', '.join(user_constraints) if user_constraints else 'None'}

**EXISTING WIDGETS ({len(widgets)}):**
{chr(10).join(widget_info) if widget_info else "  None"}

**EXISTING ARTIFACTS ({len(artifacts)}):**
{chr(10).join(artifact_info) if artifact_info else "  None"}

**YOUR TASK:**
Narrate what you're doing naturally (3-5 sentences):
- What assignment you detected
- Existing infrastructure status  
- What widget/tool you're using (if any)
- Execution status and time estimate

Example: "Analyzing finance/trading assignment. No existing infrastructure. Creating Trading System Coordinator to generate market reports and strategies. Widget activated - autonomous execution beginning, estimated 20 minutes."

**AVAILABLE ARTIFACT TYPES:**
- report, analysis, structured_list, timeline, tracker, summary

Your entire output is posted to chat as your progress update.
"""


# Singleton instance
_orchestrator_service: Optional[OrchestratorService] = None


def get_orchestrator_service() -> OrchestratorService:
    """Get global orchestrator service instance."""
    global _orchestrator_service
    if _orchestrator_service is None:
        _orchestrator_service = OrchestratorService()
    return _orchestrator_service

