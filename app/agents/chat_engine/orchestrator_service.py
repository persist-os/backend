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
        chat_output: str
    ) -> A2ANote:
        """
        Run orchestrator analysis and return A2A notes.
        
        Gets chat's A2A report from Convex, enriched context from Nexus,
        then decides what widgets to create/trigger.
        
        Args:
            user_id: User ID
            project_id: Project context
            chat_output: What chat said to user
        
        Returns:
            A2ANote: Orchestrator's announcement to agent network
        """
        logger.info(f"[OrchestratorService] 🎯 START orchestration for project {project_id}")
        logger.debug(f"[OrchestratorService] Chat output length: {len(chat_output)} chars")
        
        try:
            from app.agents.agent_factory import run_agent
            from app.agents.chat_engine.orchestrator_tools import (
                create_widget,
                trigger_widget_update
            )
            from app.agents.chat_engine.chat_tools import report_to_agents
            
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
            
            # Run orchestrator with tools (including A2A reporting)
            logger.info(f"[OrchestratorService] 🤖 Running orchestrator agent with tools...")
            logger.debug(f"[OrchestratorService] Available tools: create_widget, trigger_widget_update, report_to_agents")
            
            result = await run_agent(
                user_id=user_id,
                input=orchestrator_input,
                agent_type="orchestrator",
                tools=[create_widget, trigger_widget_update, report_to_agents],
                project_id=project_id,
                stream=False
            )
            
            logger.info(f"[OrchestratorService] ✅ Orchestrator agent completed")
            
            # Log tool usage if available
            if hasattr(result, 'tool_calls') and result.tool_calls:
                logger.info(f"[OrchestratorService] 🔧 Tools called: {len(result.tool_calls)}")
                for i, tool_call in enumerate(result.tool_calls, 1):
                    tool_name = getattr(tool_call, 'name', 'unknown')
                    logger.debug(f"[OrchestratorService] Tool {i}: {tool_name}")
            else:
                logger.info(f"[OrchestratorService] ℹ️ No tools called by orchestrator")
            
            # Orchestrator called report_to_agents tool to announce what it did
            logger.info(f"[OrchestratorService] ✅ Analysis complete for project {project_id}")
            
            return A2ANote(
                agent_id="orchestrator",
                announcement="Analysis complete (see A2A notes for details)",
                completed_actions=[],
                metadata={
                    "tool_based_a2a": True,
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
        
        # Extract IDs from context (CRITICAL for tools)
        project_id = enriched_context.get('project_id', '')
        user_id = enriched_context.get('user_id', '')
        
        return f"""
**CHAT SAID TO USER:**
{chat_output}

**PROJECT CONTEXT:**
Project ID: {project_id}
User ID: {user_id}
Goals: {', '.join(enriched_context.get('project_goals', []))}
Constraints: {', '.join(enriched_context.get('user_constraints', []))}

**EXISTING WIDGETS ({len(widgets)}):**
{chr(10).join(widget_info) if widget_info else "  None"}

**EXISTING ARTIFACTS ({len(artifacts)}):**
{chr(10).join(artifact_info) if artifact_info else "  None"}

**YOUR TASK:**
Analyze this conversation. Decide:
1. Do we need a NEW widget? (create_widget)
2. Should an EXISTING widget update its artifacts? (trigger_widget_update)
3. Or is everything covered?

**PRIORITIZE UPDATES OVER NEW WIDGETS:**
- If artifacts already exist, prefer triggering updates
- Only create new widgets for genuinely new capabilities
- Avoid duplication

**AVAILABLE ARTIFACT TYPES:**
- timeline: Chronological event sequences
- tracker: Progress/metric tracking  
- report: Detailed analysis reports
- analysis: Deep analytical insights
- summary: Condensed overviews
- structured_list: Organized categorized lists

**TOOLS AVAILABLE:**
1. create_widget(mission, capabilities, project_id="{project_id}", user_id="{user_id}")
2. trigger_widget_update(widget_id, project_id="{project_id}", user_id="{user_id}", reason)
3. report_to_agents(...) - Announce your decision

CRITICAL: Use the exact project_id and user_id values shown above in all tool calls.
Be selective. Only create widgets that will work autonomously with available context.
Prefer updates to existing widgets over creating new ones.
"""


# Singleton instance
_orchestrator_service: Optional[OrchestratorService] = None


def get_orchestrator_service() -> OrchestratorService:
    """Get global orchestrator service instance."""
    global _orchestrator_service
    if _orchestrator_service is None:
        _orchestrator_service = OrchestratorService()
    return _orchestrator_service

