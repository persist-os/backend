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
            
            # Run orchestrator with NO tools - just structured output
            result = await run_agent(
                user_id=user_id,
                input=orchestrator_input,
                agent_type="orchestrator",
                tools=[],  # NO TOOLS - orchestrator outputs text only
                project_id=project_id,
                session_id=conversation_id,
                stream=False
            )
            
            logger.info(f"[OrchestratorService] ✅ Orchestrator agent completed")
            
            # Extract orchestrator output - handle AgentInvocationResult or RunOutput
            if hasattr(result, 'output_data'):
                # AgentInvocationResult - use convenience property
                output = result.output_data
            elif hasattr(result, 'run_output'):
                # AgentInvocationResult - direct access
                output = result.run_output.content if result.run_output else ""
            elif hasattr(result, 'content'):
                # RunOutput directly
                output = result.content
            elif hasattr(result, 'messages') and result.messages:
                # Get last assistant message content
                last_msg = result.messages[-1]
                output = last_msg.content if hasattr(last_msg, 'content') else ""
            else:
                # Fallback
                logger.error(f"[OrchestratorService] Unexpected result type: {type(result)}, fields: {dir(result)}")
                output = ""
            
            if not output:
                logger.warning(f"[OrchestratorService] Empty output extracted from result type: {type(result)}")
            
            logger.debug(f"[OrchestratorService] Output length: {len(output) if output else 0} chars")
            logger.debug(f"[OrchestratorService] Output preview: {output[:200] if output else 'EMPTY'}")
            
            # Post entire output as orchestrator progress message
            if conversation_id and output.strip():
                from app.convex_toolkit.api.chat_convex import add_message_to_conversation
                import time
                
                try:
                    message = {
                        "content": output.strip(),
                        "role": "assistant",
                        "timestamp": int(time.time() * 1000),
                        "contentType": "orchestrator_progress"
                    }
                    
                    await add_message_to_conversation(
                        user_id=user_id,
                        conversation_id=conversation_id,
                        message=message
                    )
                    
                    logger.info(f"[OrchestratorService] ✅ Posted orchestrator progress message")
                    
                except Exception as e:
                    logger.error(f"[OrchestratorService] ❌ Failed to post message: {e}")
            
            logger.info(f"[OrchestratorService] ✅ Analysis complete for project {project_id}")
            
            return A2ANote(
                agent_id="orchestrator",
                announcement="Posted orchestrator progress update",
                completed_actions=[],
                metadata={
                    "output_posted": bool(output.strip()),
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
        project_goals = context.get("project_fingerprint", {}).get("goals", [])
        project_constraints = context.get("project_fingerprint", {}).get("constraints", [])
        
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
        project_goals = enriched_context.get("project_fingerprint", {}).get("goals", [])
        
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
            fingerprint = enrichment.get("project_fingerprint") or {}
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

