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
import threading
from app.agents.email_fetcher.runner import fetch_and_store_email_context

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
    conversation_stage: Optional[str] = None  # Stage: brainstorming, initialization, expansion, refinement, maintenance
    user_intent: Optional[str] = None  # What user is trying to accomplish
    needs_immediate_action: bool = False  # Whether immediate action is needed
    chat_promised: List[str] = []  # What chat promised to deliver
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
        conversation_id: str,
        fingerprint_id: str,
        cognitive_field_id: str,
        user_input: Optional[str] = None  # NEW: User's original message for feedback extraction
    ) -> A2ANote:
        """
        Run orchestrator analysis and return A2A notes.
        
        Gets chat's A2A report from Convex, enriched context from Nexus,
        then decides what widgets to create/trigger.
        
        Also extracts feedback signals from user input and chat output.
        
        Args:
            user_id: User ID
            project_id: Project context
            chat_output: What chat said to user
            conversation_id: Optional conversation ID (from context if available)
            fingerprint_id: Fingerprint ID
            cognitive_field_id: Cognitive field ID
            user_input: Optional user's original message (for feedback extraction)
        
        Returns:
            A2ANote: Orchestrator's announcement to agent network
        """
        logger.info(f"[OrchestratorService] 🎯 START orchestration for project {project_id}")
        logger.debug(f"[OrchestratorService] Chat output length: {len(chat_output)} chars")
        
        # Log user_input received
        if user_input:
            user_input_preview = user_input[:200] + "..." if len(user_input) > 200 else user_input
            logger.info(
                f"[OrchestratorService] 📝 Received user_input - "
                f"length: {len(user_input)} chars, preview: '{user_input_preview}'"
            )
        else:
            logger.debug(f"[OrchestratorService] ⚠️ No user_input provided")
        
        # Extract feedback signals from user input and chat output
        feedback_signals = None
        if user_input:
            try:
                from app.services.unified_feedback_service import get_unified_feedback_service
                unified_feedback_service = get_unified_feedback_service()
                
                feedback_signals = await unified_feedback_service.extract_feedback_signals(
                    user_input=user_input,
                    llm_response=chat_output,
                    explicit_rating=None,  # No explicit rating in orchestrator context
                    user_actions=None
                )
                
                logger.info(
                    f"[OrchestratorService] ✅ Extracted feedback signals - "
                    f"sentiment={feedback_signals.sentiment}, implicit_reward={feedback_signals.implicit_reward:.3f}"
                )
                
                # Store feedback signals for prompt learning (if widget context available)
                # Note: This happens before widget creation, so we'll store after widgets are created
                
            except Exception as e:
                logger.error(f"[OrchestratorService] Failed to extract feedback signals: {e}", exc_info=True)
        
        try:
            from app.agents.agent_factory import run_agent
            
            # Get enriched context from Nexus (with exception handling)
            logger.info(f"[OrchestratorService] 📊 Fetching enriched context...")
            try:
                enriched_context = await self.get_enriched_context(user_id, project_id)
            except Exception as e:
                logger.error(f"[OrchestratorService] Failed to get enriched context: {e}", exc_info=True)
                enriched_context = {}  # Fallback to empty dict
            
            existing_widget_count = len(enriched_context.get("existing_widgets", []))
            goal_count = len(enriched_context.get("project_goals", []))
            constraint_count = len(enriched_context.get("user_constraints", []))
            
            logger.info(
                f"[OrchestratorService] Context loaded: "
                f"{existing_widget_count} widgets, {goal_count} goals, {constraint_count} constraints"
            )
            
            # Build orchestrator input (with exception handling)
            logger.debug(f"[OrchestratorService] 📝 Formatting orchestrator input...")
            try:
                orchestrator_input = self._format_input(
                    chat_output=chat_output,
                    enriched_context=enriched_context,
                    user_input=user_input
                )
            except Exception as e:
                logger.error(f"[OrchestratorService] Failed to format input: {e}", exc_info=True)
                # Fallback to minimal input
                orchestrator_input = f"Chat output: {chat_output[:500]}..."
            
            logger.debug(f"[OrchestratorService] Input formatted ({len(orchestrator_input)} chars)")
            
            # Run orchestrator WITHOUT tools (outputs structured analysis)
            logger.info(f"[OrchestratorService] 🤖 Running orchestrator agent...")
            
            # Import structured output model
            from app.models.orchestrator_models import OrchestratorDecision
            from app.models.agent_invocation_models import ContextProfile
            
            # Run orchestrator with structured output (NO TOOLS) - with exception handling
            # CRITICAL: Include full context profile for orchestrator (vector search, project items, A2A notes)
            # This ensures orchestrator has access to relevant user context for better widget decisions
            try:
                result = await run_agent(
                    user_id=user_id,
                    input=orchestrator_input,
                    agent_type="orchestrator",
                    tools=[],  # NO TOOLS
                    output_schema=OrchestratorDecision,  # Structured JSON output
                    project_id=project_id,
                    session_id=conversation_id,
                    stream=False,
                    context_profile=ContextProfile(
                        include_user_info=True,
                        include_shards=True,  # Vector search enabled
                        include_project_items=True,  # Project items prioritized
                        include_a2a_notes=True,  # Always include A2A notes
                        manual_overrides={
                            "project_id": project_id,
                            "conversation_id": conversation_id,
                            "content_types": ["message", "note", "shard"],
                            "vector_search_limit": 10
                        }
                    )
                )
            except Exception as e:
                logger.error(f"[OrchestratorService] run_agent failed: {e}", exc_info=True)
                # Return error A2ANote instead of raising
                return A2ANote(
                    agent_id="orchestrator",
                    announcement="Orchestration failed - agent execution error",
                    completed_actions=[],
                    metadata={
                        "error": str(e),
                        "error_type": type(e).__name__,
                        "project_id": project_id,
                        "stage": "run_agent"
                    }
                )
            
            logger.info(f"[OrchestratorService] ✅ Orchestrator agent completed")
            
            # Extract structured decision (with comprehensive exception handling)
            decision = None
            try:
                if hasattr(result, 'output_data') and result.output_data:
                    # ✅ output_schema was used - output_data is already validated Pydantic model
                    decision = result.output_data
                    logger.info(f"[OrchestratorService] ✅ Using output_data (Pydantic model)")
                elif hasattr(result, 'run_output') and result.run_output:
                    # Fallback: parse from run_output.content (should be JSON string)
                    import json
                    try:
                        content = result.run_output.content if hasattr(result.run_output, 'content') else str(result.run_output)
                        if isinstance(content, str):
                            # Parse JSON string to dict, then create Pydantic model
                            decision_dict = json.loads(content)
                            decision = OrchestratorDecision(**decision_dict)
                            logger.info(f"[OrchestratorService] ✅ Parsed decision from run_output.content")
                        elif isinstance(content, dict):
                            # Already a dict, create Pydantic model
                            decision = OrchestratorDecision(**content)
                            logger.info(f"[OrchestratorService] ✅ Created decision from dict")
                        else:
                            logger.error(f"[OrchestratorService] Unexpected content type: {type(content)}")
                    except (json.JSONDecodeError, ValueError, TypeError) as e:
                        logger.error(f"[OrchestratorService] Failed to parse decision: {e}", exc_info=True)
                        logger.error(f"[OrchestratorService] Content: {content[:500] if isinstance(content, str) else content}")
                else:
                    logger.error(f"[OrchestratorService] Failed to extract decision from result type: {type(result)}")
                    logger.error(f"[OrchestratorService] Result attributes: {dir(result)}")
            except Exception as e:
                logger.error(f"[OrchestratorService] Exception extracting decision: {e}", exc_info=True)
                decision = None
            
            if not decision:
                logger.error(f"[OrchestratorService] No decision extracted - skipping orchestration")
                return A2ANote(
                    agent_id="orchestrator",
                    announcement="Orchestration failed - no decision",
                    completed_actions=[],
                    metadata={"error": "No decision extracted", "project_id": project_id, "stage": "decision_extraction"}
                )
            
            # Validate decision is OrchestratorDecision instance
            if not isinstance(decision, OrchestratorDecision):
                logger.error(f"[OrchestratorService] Decision is not OrchestratorDecision: {type(decision)}")
                return A2ANote(
                    agent_id="orchestrator",
                    announcement="Orchestration failed - invalid decision type",
                    completed_actions=[],
                    metadata={"error": f"Invalid decision type: {type(decision)}", "project_id": project_id, "stage": "decision_validation"}
                )
            
            logger.info(f"[OrchestratorService] 📋 Decision action: {decision.widget_action.action}")
            logger.info(f"[OrchestratorService] 📋 Intelligence updates: cognitive_field={decision.should_update_cognitive_field}")
            
            # Store email intent in metadata if present
            email_intent_data = None
            if decision.email_intent:
                try:
                    email_intent_data = decision.email_intent.model_dump() if hasattr(decision.email_intent, 'model_dump') else decision.email_intent
                    logger.info(f"[OrchestratorService] 📧 Email intent detected: query_type={email_intent_data.get('query_type')}")
                    
                    # Trigger email fetcher with dynamic intent (non-blocking)
                    try:
                        logger.info(f"[OrchestratorService] Triggering email fetcher with intent")
                        await fetch_and_store_email_context(
                            user_id=user_id,
                            email_intent=email_intent_data,
                            conversation_id=conversation_id,
                            project_id=project_id
                        )
                        logger.info(f"[OrchestratorService] ✅ Email fetcher triggered successfully")
                    except Exception as e:
                        logger.warning(f"[OrchestratorService] Email fetcher failed (non-blocking): {e}", exc_info=True)
                        # Continue orchestration even if email fetch fails
                except Exception as e:
                    logger.warning(f"[OrchestratorService] Failed to extract email intent: {e}", exc_info=True)
            
            # IDs are required - no lookups needed
            logger.info(
                f"[OrchestratorService] ✅ Using provided IDs (no lookups): "
                f"conversation={conversation_id}, fingerprint={fingerprint_id}, cognitive_field={cognitive_field_id}"
            )
            
            # Trigger cognitive field layer update if orchestrator decided (with exception handling)
            cognitive_field_update_result = None
            if decision.should_update_cognitive_field and conversation_id:
                try:
                    cognitive_field_update_result = await self._trigger_cognitive_field_update(
                        project_id=project_id,
                        user_id=user_id,
                        conversation_id=conversation_id,
                        cognitive_field_id=cognitive_field_id
                    )
                except Exception as e:
                    logger.error(f"[OrchestratorService] Failed to trigger cognitive field update: {e}", exc_info=True)
                    cognitive_field_update_result = None
            
            # Post progress message to chat using conversational factory
            if decision.progress_message:
                from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
                import time
                
                try:
                    message = {
                        "content": decision.progress_message,
                        "role": "assistant",
                        "timestamp": int(time.time() * 1000),
                        "contentType": "orchestrator_progress"
                    }
                    
                    factory = get_conversational_factory()
                    result = await factory._post_to_conversation(
                        project_id=project_id,
                        user_id=user_id,
                        message=message,
                        conversation_id=conversation_id  # Use conversation_id from chat
                    )
                    
                    if result.success:
                        logger.info(f"[OrchestratorService] ✅ Posted progress message")
                    else:
                        logger.error(f"[OrchestratorService] ❌ Failed to post message: {result.error}")
                    
                except Exception as e:
                    logger.error(f"[OrchestratorService] ❌ Exception posting message: {e}", exc_info=True)
            
            # Execute widget action programmatically (with exception handling)
            widget_action_result = None
            try:
                # Log user_input being passed to widget methods
                if user_input:
                    logger.info(
                        f"[OrchestratorService] 📤 Passing user_input to widget action '{decision.widget_action.action}' - "
                        f"length: {len(user_input)} chars"
                    )
                
                if decision.widget_action.action == "create":
                    widget_action_result = await self._create_widget_programmatically(
                        user_id=user_id,
                        project_id=project_id,
                        conversation_id=conversation_id,  # Pass conversation_id from chat
                        widget_name=decision.widget_action.widget_name,
                        mission=decision.widget_action.mission,
                        capabilities=decision.widget_action.capabilities,
                        orchestrator_vision=decision.analysis_summary,  # Pass orchestrator's vision
                        user_input=user_input  # Pass user input for execution_prompt
                    )
                elif decision.widget_action.action == "update":
                    # Resolve widget name to ID programmatically using enriched context
                    try:
                        widget_id = self._resolve_widget_name_to_id(
                            enriched_context=enriched_context,
                            widget_name=decision.widget_action.widget_name
                        )
                        if not widget_id:
                            logger.warning(
                                f"[OrchestratorService] Could not resolve widget name '{decision.widget_action.widget_name}' "
                                f"to ID - skipping update"
                            )
                            widget_action_result = None
                        else:
                            widget_action_result = await self._trigger_widget_update_programmatically(
                                user_id=user_id,
                                project_id=project_id,
                                widget_id=widget_id,  # Now using programmatically resolved ID
                                reason=decision.widget_action.update_reason,
                                conversation_id=conversation_id  # Pass conversation_id from chat
                            )
                    except Exception as e:
                        logger.error(f"[OrchestratorService] Failed to resolve or trigger widget update: {e}", exc_info=True)
                        widget_action_result = None
            except Exception as e:
                logger.error(f"[OrchestratorService] Failed to execute widget action: {e}", exc_info=True)
                widget_action_result = None
            
            logger.info(f"[OrchestratorService] ✅ Analysis complete for project {project_id}")
            
            # Use A2A fields directly from decision (orchestrator generates them)
            # Include feedback signals in metadata for agent network
            a2a_metadata = {
                "action": decision.widget_action.action,
                "widget_action_result": widget_action_result,
                "existing_widgets": existing_widget_count,
                "project_id": project_id,
                "cognitive_field_update": cognitive_field_update_result,
                "analysis_summary": decision.analysis_summary
            }
            
            # Add email intent to metadata if present
            if email_intent_data:
                a2a_metadata["emailIntent"] = email_intent_data
            
            # Add feedback signals to metadata if available
            if feedback_signals:
                a2a_metadata["feedback_signals"] = feedback_signals.model_dump(by_alias=True)
                # Update cognitive field preferences (non-blocking)
                if conversation_id:
                    try:
                        from app.services.unified_feedback_service import get_unified_feedback_service
                        unified_feedback_service = get_unified_feedback_service()
                        await unified_feedback_service.update_cognitive_field_preferences(
                            user_id=user_id,
                            conversation_id=conversation_id,
                            feedback_signals=feedback_signals
                        )
                    except Exception as e:
                        logger.error(f"[OrchestratorService] Failed to update cognitive field: {e}", exc_info=True)
            
            return A2ANote(
                agent_id="orchestrator",
                announcement=decision.announcement,
                promised_actions=decision.chat_promised,
                completed_actions=[widget_action_result] if widget_action_result else [],
                widget_families_suggested=decision.widget_action.capabilities or [],
                suggested_title=decision.suggested_title,
                conversation_stage=decision.conversation_stage,
                user_intent=decision.user_intent,
                needs_immediate_action=decision.needs_immediate_action,
                chat_promised=decision.chat_promised,
                metadata=a2a_metadata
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
    
    async def _load_enriched_context(
        self,
        user_id: str,
        project_id: str
    ) -> Dict[str, Any]:
        """
        Load enriched context from Nexus using shared context enrichment service.
        
        This helper extracts context loading logic from the main orchestration function,
        following separation of concerns principle. Each helper does ONE thing.
        
        Pattern: Follows Gold Standard Service Pattern - focused helper functions
        
        Args:
            user_id: User ID for context enrichment
            project_id: Project ID to enrich context for
        
        Returns:
            Dict[str, Any]: Enriched context containing:
                - existing_widgets: List of widget families
                - project_fingerprint: Goals, constraints, insights
                - project_cognitive_field: Cognitive layers and context
                - existing_artifacts: Artifacts already created
        
        Raises:
            None: Returns empty dict on failure (non-blocking)
        """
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
        """
        Build orchestrator input prompt from chat output and enriched context.
        
        This helper formats the prompt that the orchestrator agent receives,
        separating prompt construction from orchestration logic.
        
        Pattern: Follows Gold Standard Service Pattern - focused helper functions
        
        Args:
            chat_output: The chat agent's response to the user
            enriched_context: Context dict from _load_enriched_context()
        
        Returns:
            str: Formatted prompt string for orchestrator agent
        
        Note:
            Prompt includes existing widgets, project goals, and chat output
            to enable intelligent widget creation decisions.
        """
        existing_widgets = enriched_context.get("existing_widgets", [])
        project_goals = enriched_context.get("assignment_fingerprint", {}).get("goals", [])
        
        widget_list = "\n".join([
            f"  - {w.get('title', 'Unknown')}: {w.get('family_identity', {}).get('mission', 'No mission')}"
            for w in existing_widgets
        ]) if existing_widgets else "  (none)"

        return f"""
CHAT OUTPUT:
{chat_output}

**🚨 CRITICAL REMINDER:**
- Chat agents CANNOT create widgets - they can only describe what they would do
- If chat says "I'm activating Widget X" or "I'm creating Widget Y", that means NOTHING
- ONLY check the EXISTING WIDGETS list below to see if widgets actually exist
- If chat promised deliverables but widget is NOT in EXISTING WIDGETS → YOU MUST create it

PROJECT CONTEXT:
**EXISTING WIDGETS ({len(existing_widgets)}):**
{widget_list}

**PROJECT GOALS ({len(project_goals)}):**
{chr(10).join(f"  - {g}" for g in project_goals[:5])}

Analyze this chat exchange and decide what widgets to create or trigger.
**VERIFY**: Before choosing action="none", confirm the widget ACTUALLY exists in EXISTING WIDGETS above.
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
            # CRITICAL: Pattern 12 (Defensive Dict Access) - Use 'or' operator to coerce None values to empty dicts
            # dict.get(key, default) only uses default when key is MISSING, not when key exists with value None
            # This ensures graceful degradation for new/empty projects (see patterns.md Pattern 12)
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
        conversation_id: str,
        widget_name: Optional[str],
        mission: Optional[str],
        capabilities: Optional[List[str]],
        orchestrator_vision: Optional[str] = None,
        user_input: Optional[str] = None
    ) -> Optional[str]:
        """Create widget programmatically using toolkit function.
        
        Args:
            user_id: User ID
            project_id: Project ID
            widget_name: Widget name (optional)
            mission: Widget mission statement (optional)
            capabilities: Widget capabilities list (optional)
            orchestrator_vision: Orchestrator's vision for the widget (optional)
            conversation_id: Conversation ID (REQUIRED - chat always provides it)
            user_input: User's latest message (optional, used as execution_prompt)
        
        Returns:
            Optional[str]: Widget layout ID if successful, None otherwise
        """
        if not conversation_id:
            logger.error(f"[OrchestratorService] conversation_id required for widget creation - skipping")
            return None
        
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
                widgets_id = result.widgets_id  # Layout ID from Convex
                widget_id = result.widget_id  # Actual widget ID (Convex ID) - from response
                logger.info(f"[OrchestratorService] ✅ Widget created: layout_id={widgets_id}, widget_id={widget_id}")
                
                # Phase 4: Email fetcher trigger - if email-related widget, fetch email context
                is_email_widget = (
                    (capabilities and "email" in [c.lower() for c in capabilities]) or
                    (widget_name and "email" in widget_name.lower())
                )
                if is_email_widget:
                    try:
                        logger.info(f"[OrchestratorService] Email-related widget detected, fetching email context")
                        await fetch_and_store_email_context(
                            user_id=user_id,
                            conversation_id=conversation_id,
                            project_id=project_id
                        )
                        logger.info(f"[OrchestratorService] ✅ Email context fetched for email widget")
                    except Exception as e:
                        logger.warning(f"[OrchestratorService] Email fetch failed (non-blocking): {e}", exc_info=True)
                        # Continue widget creation even if email fetch fails (graceful degradation)
                
                # ✅ NEW: Automatically trigger widget execution via background job
                # Widget executor will handle: preflight questions, dependency graph, execution
                if widget_id:
                    try:
                        from app.background_jobs.types.job_types import JobType, WidgetExecutionPayload
                        from app.background_jobs.job_trigger import trigger_background_job
                        from dataclasses import asdict
                        
                        # Use user_input if available, otherwise fallback to default message
                        if user_input and user_input.strip():
                            execution_prompt = user_input
                            execution_prompt_source = "user_input"
                            logger.info(
                                f"[OrchestratorService] ✅ Using user_input as execution_prompt - "
                                f"length: {len(user_input)} chars"
                            )
                        else:
                            execution_prompt = "Automatic activation after creation"
                            execution_prompt_source = "fallback"
                            logger.info(
                                f"[OrchestratorService] ⚠️ No user_input provided, using fallback execution_prompt: '{execution_prompt}'"
                            )
                        
                        # Trigger background execution with actual widget ID
                        payload = WidgetExecutionPayload(
                            widget_id=widget_id,
                            project_id=project_id,
                            user_id=user_id,
                            scheduled=False,
                            execution_prompt=execution_prompt,
                            conversation_id=conversation_id,  # Pass conversation_id from chat
                            metadata={
                                "trigger_source": "auto_activation",
                                "layout_id": widgets_id,
                                "execution_prompt_source": execution_prompt_source
                            }
                        )
                        
                        job_id = await trigger_background_job(
                            job_type=JobType.WIDGET_EXECUTION,
                            user_id=user_id,
                            payload=asdict(payload)
                        )
                        
                        if job_id:
                            logger.info(f"[OrchestratorService] ✅ Widget execution triggered: {widget_id} (job: {job_id})")
                        else:
                            logger.warning(f"[OrchestratorService] ⚠️ Widget execution trigger failed")
                            
                    except Exception as e:
                        logger.error(f"[OrchestratorService] ❌ Auto-activation failed: {e}", exc_info=True)
                        # Don't fail widget creation if activation fails
                else:
                    logger.warning(f"[OrchestratorService] ⚠️ No widget_id in response, skipping auto-activation")
                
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
        widget_id: str,  # Now expects resolved Convex ID (not optional)
        reason: Optional[str],
        conversation_id: str
    ) -> Optional[str]:
        """Trigger widget update programmatically using toolkit function.
        
        Args:
            user_id: User ID
            project_id: Project ID
            widget_id: Convex widget ID (already resolved programmatically)
            reason: Update reason (optional)
            conversation_id: Conversation ID (REQUIRED - chat always provides it)
        
        Returns:
            Optional[str]: Widget ID if successful, None otherwise
        """
        if not conversation_id:
            logger.error(f"[OrchestratorService] conversation_id required for widget update - skipping")
            return None
        
        if not widget_id:
            logger.warning(f"[OrchestratorService] No widget_id provided - skipping update")
            return None
            
        try:
            from app.background_jobs.types.job_types import JobType, WidgetExecutionPayload
            from app.background_jobs.job_trigger import trigger_background_job
            
            logger.info(f"[OrchestratorService] 🔧 Triggering widget update: {widget_id}")
            
            # Extract latest user message from conversation for execution_prompt
            latest_user_message = await self._extract_latest_user_message(conversation_id, user_id)
            
            # Use latest user message if found, otherwise fallback to reason
            if latest_user_message:
                execution_prompt = latest_user_message
                execution_prompt_source = "user_message"
                logger.info(
                    f"[OrchestratorService] ✅ Using latest user message as execution_prompt - "
                    f"length: {len(latest_user_message)} chars"
                )
            else:
                execution_prompt = f"Orchestrator trigger: {reason or 'Check for updates'}"
                execution_prompt_source = "fallback"
                logger.info(
                    f"[OrchestratorService] ⚠️ No user message found, using fallback execution_prompt: '{execution_prompt}'"
                )
            
            # Create payload for widget execution
            from dataclasses import asdict
            
            payload = WidgetExecutionPayload(
                widget_id=widget_id,  # Already resolved Convex ID
                project_id=project_id,
                user_id=user_id,
                scheduled=False,
                execution_prompt=execution_prompt,
                conversation_id=conversation_id,
                metadata={
                    "trigger_source": "orchestrator",
                    "trigger_reason": reason,
                    "execution_prompt_source": execution_prompt_source
                }
            )
            
            # Enqueue background job
            job_id = await trigger_background_job(
                job_type=JobType.WIDGET_EXECUTION,
                user_id=user_id,
                payload=asdict(payload)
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
    
    async def _extract_latest_user_message(
        self,
        conversation_id: str,
        user_id: str
    ) -> Optional[str]:
        """
        Extract the most recent user message from a conversation.
        
        Uses Pattern 6 (Toolkit Usage) - calls get_conversation_by_id from toolkit.
        
        Args:
            conversation_id: Conversation ID to fetch
            user_id: User ID for authentication
            
        Returns:
            Optional[str]: Content of latest user message, or None if not found
        """
        try:
            from app.convex_toolkit.api.chat_convex import get_conversation_by_id
            
            logger.debug(
                f"[OrchestratorService] 🔍 Extracting latest user message from conversation {conversation_id}"
            )
            
            # Use Pattern 6: call toolkit function
            conversation_response = await get_conversation_by_id(user_id, conversation_id)
            
            # Log conversation fetch result
            if conversation_response.success and conversation_response.data:
                logger.debug(
                    f"[OrchestratorService] ✅ Conversation fetch successful - "
                    f"conversation_id: {conversation_id}"
                )
            else:
                logger.warning(
                    f"[OrchestratorService] ⚠️ Failed to fetch conversation {conversation_id} - "
                    f"error: {conversation_response.error}"
                )
                return None
            
            conversation = conversation_response.data
            messages = conversation.get("messages", [])
            
            # Log message extraction result
            if not messages:
                logger.debug(
                    f"[OrchestratorService] ⚠️ No messages found in conversation {conversation_id}"
                )
                return None
            
            logger.debug(
                f"[OrchestratorService] 📨 Found {len(messages)} messages in conversation, "
                f"searching for latest user message"
            )
            
            # Find most recent user message (iterate backwards)
            for message in reversed(messages):
                role = message.get("role")
                content = message.get("content", "")
                
                if role == "user" and content:
                    content_preview = content[:200] + "..." if len(content) > 200 else content
                    logger.info(
                        f"[OrchestratorService] ✅ Found latest user message - "
                        f"length: {len(content)} chars, preview: '{content_preview}'"
                    )
                    return content
            
            # Log message extraction result (not found)
            logger.debug(
                f"[OrchestratorService] ⚠️ No user message found in {len(messages)} messages - "
                f"searched all messages, none had role='user' with content"
            )
            return None
            
        except Exception as e:
            logger.error(
                f"[OrchestratorService] ❌ Exception extracting latest user message: {e}",
                exc_info=True
            )
            return None
    
    def _resolve_widget_name_to_id(
        self,
        enriched_context: Dict[str, Any],
        widget_name: Optional[str]
    ) -> Optional[str]:
        """
        Resolve widget name to Convex widget ID using enriched context.
        
        This is programmatic - no LLM involved, no API calls.
        Uses the widgets already loaded in enriched_context.
        
        CRITICAL: Matches exactly what's shown in the prompt (normalized).
        
        Args:
            enriched_context: Context dict containing existing_widgets
            widget_name: Widget name/title to resolve (should match prompt exactly)
            
        Returns:
            Convex widget ID (_id) if found, None otherwise
        """
        if not widget_name:
            return None
        
        try:
            widgets = enriched_context.get("existing_widgets") or []
            if not isinstance(widgets, list):
                widgets = []
            
            # Normalize input: strip whitespace, remove quotes if present, lowercase for comparison
            widget_name_normalized = widget_name.strip().strip('"').strip("'").lower()
            
            # Search for matching widget by title (primary) or name (fallback)
            for w in widgets:
                # Use title as primary field (matches Convex schema)
                widget_title = (w.get("title") or w.get("name") or "").strip()
                widget_title_normalized = widget_title.lower()
                
                # Exact match (case-insensitive, whitespace-normalized)
                if widget_name_normalized == widget_title_normalized:
                    # Return Convex _id (preferred) or widget_id
                    widget_id = w.get("_id") or w.get("widget_id")
                    if widget_id:
                        logger.info(
                            f"[OrchestratorService] ✅ Resolved widget name '{widget_name}' "
                            f"(normalized: '{widget_name_normalized}') to ID '{widget_id}' programmatically"
                        )
                        return widget_id
            
            # Log available widgets for debugging
            available_titles = [
                (w.get("title") or w.get("name") or "Unnamed").strip() 
                for w in widgets
            ]
            logger.warning(
                f"[OrchestratorService] Widget name '{widget_name}' (normalized: '{widget_name_normalized}') "
                f"not found in enriched context. Available widgets: {available_titles}"
            )
            return None
            
        except Exception as e:
            logger.error(
                f"[OrchestratorService] Error resolving widget name '{widget_name}': {e}",
                exc_info=True
            )
            return None
    
    async def _resolve_widget_id(
        self,
        project_id: str,
        user_id: str,
        widget_identifier: str
    ) -> Optional[str]:
        """
        Resolve widget identifier (name, title, or ID) to Convex widget ID.
        
        Args:
            project_id: Project ID
            user_id: User ID
            widget_identifier: Widget name, title, widget_id, or Convex _id
            
        Returns:
            Convex widget ID (_id) if found, None otherwise
        """
        try:
            # If it looks like a Convex ID (starts with letter, contains alphanumeric), try direct lookup
            if len(widget_identifier) > 10 and widget_identifier[0].isalpha():
                from app.convex_toolkit.api.project_widgets_convex import get_widget_by_id
                widget = await get_widget_by_id(project_id, widget_identifier, user_id)
                if widget:
                    # Return the Convex _id
                    return widget.get("_id") or widget.get("widget_id") or widget_identifier
            
            # Otherwise, search widgets by name/title
            from app.convex_toolkit.api.project_widgets_convex import get_project_widgets_by_project
            widgets_result = await get_project_widgets_by_project(project_id, user_id)
            
            if not widgets_result:
                return None
            
            # Extract widgets array
            widgets = []
            if isinstance(widgets_result, dict):
                if "widgets" in widgets_result:
                    widgets = widgets_result["widgets"]
                elif "data" in widgets_result and isinstance(widgets_result["data"], dict) and "widgets" in widgets_result["data"]:
                    widgets = widgets_result["data"]["widgets"]
            
            if not widgets:
                return None
            
            # Search for matching widget by name, title, widget_id, or _id
            widget_identifier_lower = widget_identifier.lower()
            for w in widgets:
                widget_name = (w.get("name") or w.get("title") or "").lower()
                widget_id = (w.get("widget_id") or "").lower()
                widget_convex_id = (w.get("_id") or "").lower()
                
                if (widget_identifier_lower == widget_name or 
                    widget_identifier_lower == widget_id or 
                    widget_identifier_lower == widget_convex_id):
                    # Return Convex _id (preferred) or widget_id
                    return w.get("_id") or w.get("widget_id")
            
            logger.warning(f"[OrchestratorService] Widget '{widget_identifier}' not found in project {project_id}")
            return None
            
        except Exception as e:
            logger.error(f"[OrchestratorService] Error resolving widget ID '{widget_identifier}': {e}", exc_info=True)
            return None

    def _format_input(
        self,
        chat_output: str,
        enriched_context: Dict[str, Any],
        user_input: Optional[str] = None
    ) -> str:
        """
        Format input prompt for orchestrator.
        
        Orchestrator reads chat output directly and decides what to do.
        """
        
        # Format existing widgets
        # CRITICAL: Pattern 12 (Type Validation) - Validate type before list operations
        # Edge cases can return dict instead of list, causing KeyError when slicing (see patterns.md Pattern 12)
        widgets = enriched_context.get("existing_widgets") or []
        if not isinstance(widgets, list):
            widgets = []
        
        widget_info = []
        for w in widgets:
            # Use title field (primary field from Convex) - normalize whitespace
            widget_title = (w.get("title") or w.get("name") or "Unnamed").strip()
            mission = w.get("familyIdentity", {}).get("mission", "No mission")
            # Show exact widget title in quotes for clarity - LLM must use this exact name
            widget_info.append(f"  - \"{widget_title}\": {mission}")
        
        # Format existing artifacts
        # CRITICAL: Pattern 12 (Type Validation) - Validate type before list slicing
        # Prevents KeyError: slice(None, 5, None) when artifacts is dict instead of list
        artifacts = enriched_context.get("existing_artifacts") or []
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
        
        user_input_section = ""
        if user_input:
            user_input_section = f"""
**USER'S ORIGINAL REQUEST:**
{user_input}
"""
        
        return f"""
**CHAT SAID TO USER:**
{chat_output}
{user_input_section}
**PROJECT CONTEXT:**
Goals: {', '.join(project_goals) if project_goals else 'None yet'}
Constraints: {', '.join(user_constraints) if user_constraints else 'None'}

**EXISTING WIDGETS ({len(widgets)}):**
{chr(10).join(widget_info) if widget_info else "  None"}

**EXISTING ARTIFACTS ({len(artifacts)}):**
{chr(10).join(artifact_info) if artifact_info else "  None"}

**EMAIL INTENT EXTRACTION:**
If the user request involves fetching emails, extract email_intent with the following fields:
- query_type: "latest" (most recent), "search" (by query string), "unread" (unread emails), "by_sender" (from specific sender), "by_date" (date range), "by_thread" (specific thread)
- search_query: Optional search string for query_type=search (e.g., "project X", "meeting notes")
- sender: Optional sender email/name for query_type=by_sender (e.g., "john@example.com", "John")
- date_range: Optional date range for query_type=by_date (e.g., "last week", "2025-01-01 to 2025-01-31")
- limit: Number of emails to fetch (default: 1)
- read_status: "all" (no filter), "unread" (only unread), "read" (only read)

Examples:
- "get emails from John" → query_type=by_sender, sender="John", limit=1
- "get unread emails" → query_type=unread, read_status=unread, limit=1
- "get latest email" → query_type=latest, limit=1
- "get emails about project X" → query_type=search, search_query="project X", limit=1
- "get 5 unread emails from last week" → query_type=unread, read_status=unread, date_range="last week", limit=5

If user request does NOT involve fetching emails, set email_intent to null.

**YOUR TASK:**
Narrate what you're doing naturally (3-5 sentences):
- What assignment you detected
- Existing infrastructure status  
- What widget/tool you're using (if any)
- Execution status and time estimate (NEVER claim more than a few minutes - keep estimates to 2-3 minutes maximum)

Example: "Analyzing finance/trading assignment. No existing infrastructure. Creating Trading System Coordinator to generate market reports and strategies. Widget activated - autonomous execution beginning, estimated 2-3 minutes."

**AVAILABLE ARTIFACT TYPES:**
- report, analysis, structured_list, timeline, tracker, summary

Your entire output is posted to chat as your progress update.
"""
    
    async def _get_all_ids(
        self,
        project_id: str,
        user_id: str,
        conversation_id: Optional[str]
    ) -> Dict[str, Optional[str]]:
        """
        Get all IDs needed for intelligence updates.
        
        Returns conversationId, projectId, fingerprintId, cognitiveFieldId.
        Uses toolkit functions following Pattern 2 (Backend-to-Convex Bridge).
        
        Args:
            project_id: Project ID
            user_id: User ID
            conversation_id: Optional conversation ID (will fetch if not provided)
        
        Returns:
            Dict with keys: conversation_id, project_id, fingerprint_id, cognitive_field_id
        """
        result = {
            "project_id": project_id,
            "conversation_id": conversation_id,
            "fingerprint_id": None,
            "cognitive_field_id": None
        }
        
        try:
            # Use conversation_id as provided (from chat)
            result["conversation_id"] = conversation_id
            
            if not conversation_id:
                logger.warning(f"[OrchestratorService] No conversation_id found for project {project_id}")
                return result
            
            # Get fingerprint ID
            from app.convex_toolkit.api.assignment_fingerprint import get_assignment_fingerprint
            fingerprint_response = await get_assignment_fingerprint(project_id, user_id)
            if fingerprint_response.success and fingerprint_response.data:
                fingerprint_data = fingerprint_response.data
                result["fingerprint_id"] = fingerprint_data.get("_id") if isinstance(fingerprint_data, dict) else None
            
            # Get cognitive field ID
            from app.convex_toolkit.api.cognitive_convex import get_cognitive_field_by_conversation
            cognitive_response = await get_cognitive_field_by_conversation(conversation_id, user_id)
            if cognitive_response.success and cognitive_response.data:
                cognitive_data = cognitive_response.data
                result["cognitive_field_id"] = cognitive_data.get("fieldId") if isinstance(cognitive_data, dict) else None
            
            logger.debug(
                f"[OrchestratorService] IDs retrieved: "
                f"conversation={result['conversation_id']}, "
                f"fingerprint={result['fingerprint_id']}, "
                f"cognitive_field={result['cognitive_field_id']}"
            )
            
        except Exception as e:
            logger.error(f"[OrchestratorService] Failed to get IDs: {e}", exc_info=True)
        
        return result
    
    async def _trigger_cognitive_field_update(
        self,
        project_id: str,
        user_id: str,
        conversation_id: str,
        cognitive_field_id: Optional[str],
        force_all_layers: bool = False
    ) -> Optional[Dict[str, Any]]:
        """
        Trigger cognitive field layer update using layer_executor.
        
        Uses the existing layered cognitive field system for execution.
        Orchestrator acts as liaison - decides when to trigger, layer_executor does the work.
        
        Args:
            project_id: Project ID
            user_id: User ID
            conversation_id: Conversation ID to get shards/stardust from
            cognitive_field_id: Optional cognitive field ID (will fetch if needed)
            force_all_layers: If True, execute all 5 layers (for first formation)
        
        Returns:
            Dict with update result or None on failure
        """
        try:
            logger.info(f"[OrchestratorService] 🔄 Triggering cognitive field update for project {project_id}")
            
            # Get existing cognitive field if ID not provided
            if not cognitive_field_id:
                from app.convex_toolkit.api.cognitive_convex import get_cognitive_field_by_conversation
                cognitive_response = await get_cognitive_field_by_conversation(conversation_id, user_id)
                if cognitive_response.success and cognitive_response.data:
                    cognitive_data = cognitive_response.data
                    cognitive_field_id = cognitive_data.get("fieldId") if isinstance(cognitive_data, dict) else None
            
            # If no cognitive field exists and we're not forcing all layers, skip
            # (for first formation with force_all_layers=True, we proceed even without existing field)
            if not cognitive_field_id and not force_all_layers:
                logger.warning(f"[OrchestratorService] No cognitive field found - cannot update")
                return None
            
            # Get shards and stardust for this conversation
            # Use query_shard pattern (same as batch_orchestrator)
            from app.convex_toolkit.api.shard_convex import query_shard
            from app.convex_toolkit.api.stardust_convex import get_stardust
            
            # Get shards for this conversation
            shards_response = await query_shard(
                user_id=user_id,
                filters={"conversationId": conversation_id},
                limit=100
            )
            shards = shards_response.data if (shards_response.success and isinstance(shards_response.data, list)) else []
            
            # Get stardust for user (stardust doesn't have conversationId filter, get all user stardust)
            stardust_response = await get_stardust(user_id=user_id, limit=100)
            stardust = stardust_response.data if (stardust_response.success and isinstance(stardust_response.data, list)) else []
            
            if not shards and not stardust:
                logger.info(f"[OrchestratorService] No shards/stardust found - skipping cognitive field update")
                return {"success": False, "reason": "no_data"}
            
            # Get existing cognitive field
            from app.convex_toolkit.api.cognitive_convex import get_cognitive_field_by_conversation
            cognitive_response = await get_cognitive_field_by_conversation(conversation_id, user_id)
            existing_field = None
            if cognitive_response.success and cognitive_response.data:
                existing_field = cognitive_response.data
            
            # Use layer_executor (staggered approach - updates 0-1 layers per run)
            from app.agents.cognitive_field_layered.layer_executor import layer_executor
            
            formation_result = await layer_executor.execute_full_formation(
                user_id=user_id,
                shards=shards or [],
                stardust=stardust or [],
                existing_field=existing_field,
                force_all_layers=force_all_layers,
                conversation_id=conversation_id,
                project_id=project_id
            )
            
            if formation_result.success:
                # Count non-None layer outputs (model stores individual fields, not a dict)
                layers_updated = sum([
                    1 if formation_result.layer_1_core else 0,
                    1 if formation_result.layer_2_semantic else 0,
                    1 if formation_result.layer_3_transparency else 0,
                    1 if formation_result.layer_4_cross_domain else 0,
                    1 if formation_result.layer_5_user_preferences else 0,
                ])
                
                # If this is a new field (force_all_layers=True and no existing field), persist it
                if force_all_layers and not existing_field and layers_updated > 0:
                    from app.agents.unified_intelligence.entity_factories import CognitiveFieldFactory
                    
                    # Extract shard and stardust IDs
                    shard_ids = [s.get("_id") for s in (shards or []) if s.get("_id")]
                    stardust_ids = [s.get("_id") for s in (stardust or []) if s.get("_id")]
                    
                    # Persist the new cognitive field
                    factory_result = await CognitiveFieldFactory.create_from_layered_formation(
                        user_id=user_id,
                        formation_result=formation_result,
                        source_shard_ids=shard_ids,
                        source_stardust_ids=stardust_ids,
                        conversation_id=conversation_id,
                        project_id=project_id
                    )
                    
                    if factory_result.success and factory_result.created_ids:
                        cognitive_field_id = factory_result.created_ids[0]
                        logger.info(f"[OrchestratorService] ✅ Created new cognitive field {cognitive_field_id} with {layers_updated} layers (conversation={conversation_id}, project={project_id})")
                    else:
                        logger.warning(f"[OrchestratorService] ⚠️ Failed to persist new cognitive field: {factory_result.error}")
                        return {"success": False, "error": f"Failed to persist field: {factory_result.error}"}
                else:
                    # Existing field update - layer_executor handles updates internally
                    logger.info(f"[OrchestratorService] ✅ Cognitive field update completed: {layers_updated} layers updated")
                
                # If we created a new field, try to get the ID
                if not cognitive_field_id:
                    cognitive_response = await get_cognitive_field_by_conversation(conversation_id, user_id)
                    if cognitive_response.success and cognitive_response.data:
                        cognitive_data = cognitive_response.data
                        cognitive_field_id = cognitive_data.get("fieldId") if isinstance(cognitive_data, dict) else None
                
                return {
                    "success": True,
                    "cognitive_field_id": cognitive_field_id,
                    "layers_updated": layers_updated
                }
            else:
                logger.warning(f"[OrchestratorService] ⚠️ Cognitive field update had errors: {formation_result.errors_by_layer}")
                return {
                    "success": False,
                    "errors": formation_result.errors_by_layer
                }
                
        except Exception as e:
            logger.error(f"[OrchestratorService] ❌ Cognitive field update failed: {e}", exc_info=True)
            return {"success": False, "error": str(e)}


# Singleton instance
_orchestrator_service: Optional[OrchestratorService] = None
_orchestrator_lock = threading.Lock()


def get_orchestrator_service() -> OrchestratorService:
    """Get global orchestrator service instance (thread-safe)."""
    global _orchestrator_service
    if _orchestrator_service is None:
        with _orchestrator_lock:
            if _orchestrator_service is None:
                _orchestrator_service = OrchestratorService()
    return _orchestrator_service

