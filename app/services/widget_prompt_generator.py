"""
Widget Prompt Generator - LLM-powered prompt generation from agent roster.

Generates specialized prompts for widget operations based on:
- Widget family identity
- Agent roster (multiple agents with different roles)
- Operation type (information_check, planning, generation, validation)

Uses Azure Llama 4 Scout for fast, powerful structured output generation.
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional

from app.agents.agent_factory import run_agent
from app.models.agent_invocation_models import AgentInvocationResult, ContextProfile
from app.models.prompt_generator_models import PromptGenerationOutput

logger = logging.getLogger(__name__)


class WidgetPromptGenerator:
    """Generates widget-specific prompts using LLM and agent roster."""
    
    def select_agent_for_operation(
        self,
        agent_roster: List[Dict[str, Any]],
        operation: str
    ) -> Optional[Dict[str, Any]]:
        """
        Select agent from roster based on operation.
        
        Mapping:
        - information_check → First agent in roster
        - planning → Agent with "plan" in responsibilities
        - generation → Agent with "generate" in responsibilities
        - validation → Agent with "review" in responsibilities
        
        Args:
            agent_roster: List of agent definitions from widget config
            operation: Operation type
        
        Returns:
            Selected agent dict or None if roster empty
        """
        if not agent_roster:
            logger.warning(f"[PromptGen] No agent roster provided for operation {operation}")
            return None
        
        # Try to find agent matching operation
        for agent in agent_roster:
            responsibilities = agent.get("responsibilities", [])
            role_name = agent.get("roleName", "").lower()
            
            # Check if agent's responsibilities match operation
            if operation in role_name or any(operation in r.lower() for r in responsibilities):
                logger.info(f"[PromptGen] Selected agent '{agent.get('roleName')}' for operation {operation}")
                return agent
        
        # Fallback: first agent
        logger.info(f"[PromptGen] No matching agent found, using first agent for operation {operation}")
        return agent_roster[0]
    
    async def generate_widget_prompt(
        self,
        widget_config: Dict[str, Any],
        operation: str,
        user_id: str
    ) -> Optional[str]:
        """
        Generate prompt for widget operation using LLM.
        
        Steps:
        1. Extract family identity and agent roster
        2. Select appropriate agent for operation
        3. Build generation prompt
        4. Use LLM to generate widget-specific prompt
        5. Save to Convex with proper tags
        6. Return prompt ID
        
        Args:
            widget_config: Full widget configuration (including familyIdentity, agentRoster)
            operation: Operation type (e.g., "information_check", "planning")
            user_id: User ID
        
        Returns:
            Prompt ID if successful, None if failed
        """
        try:
            # Validate widget_config structure
            if not isinstance(widget_config, dict):
                logger.error(
                    f"[PromptGen] Invalid widget_config type: {type(widget_config)} - "
                    f"operation={operation}, user_id={user_id}"
                )
                return None
            
            # Extract and validate family identity
            family_identity = widget_config.get("familyIdentity", {})
            if not isinstance(family_identity, dict) or not family_identity:
                logger.error(
                    f"[PromptGen] Missing or invalid familyIdentity in widget_config - "
                    f"operation={operation}, user_id={user_id}"
                )
                return None
            
            family_name = family_identity.get("familyName")
            if not family_name or not isinstance(family_name, str):
                logger.error(
                    f"[PromptGen] Missing or invalid familyName in familyIdentity - "
                    f"operation={operation}, user_id={user_id}, "
                    f"family_identity_keys={list(family_identity.keys())}"
                )
                return None
            
            # Extract agent roster (allow empty list)
            agent_roster = widget_config.get("agentRoster", [])
            if not isinstance(agent_roster, list):
                logger.error(
                    f"[PromptGen] Invalid agentRoster type: {type(agent_roster)} - "
                    f"operation={operation}, user_id={user_id}"
                )
                return None
            
            # Extract remaining fields with defaults (already validated above)
            mission = family_identity.get("mission", "Execute tasks")
            collaboration_style = family_identity.get("collaborationStyle", "Independent")
            quality_standard = family_identity.get("qualityStandard", "High quality")
            
            # Get widget_id early for error logging
            widget_id = widget_config.get("_id") or widget_config.get("widget_id")
            
            # Extract project_id and conversation_id for context enrichment
            project_id = widget_config.get("projectId") or widget_config.get("project_id")
            conversation_id = widget_config.get("conversationId") or widget_config.get("conversation_id")
            
            # Query feedback signals for this widget + operation (for prompt learning)
            from app.services.unified_feedback_service import get_unified_feedback_service
            unified_feedback_service = get_unified_feedback_service()
            
            feedback_data = await unified_feedback_service.get_prompt_feedback(
                widget_id=widget_id,
                operation=operation
            )
            
            # Select agent for operation
            selected_agent = self.select_agent_for_operation(agent_roster, operation)
            
            if not selected_agent:
                logger.warning(f"[PromptGen] No agent selected, using generic prompt for {operation}")
                selected_agent = {
                    "roleName": "Generic Agent",
                    "personality": "Professional",
                    "responsibilities": ["Execute tasks"]
                }
            
            agent_role = selected_agent.get("roleName", "Agent")
            agent_personality = selected_agent.get("personality", "Professional")
            agent_responsibilities = selected_agent.get("responsibilities", [])
            
            logger.info(
                f"[PromptGen] Generating prompt for {family_name} - "
                f"Operation: {operation}, Agent: {agent_role}"
            )
            
            # Build learning context from feedback signals
            learning_context = ""
            if feedback_data:
                # Aggregate feedback signals into learning patterns
                positive_patterns = []
                negative_patterns = []
                user_preferences = []
                
                # Process feedback data (could be list of signals or aggregated dict)
                if isinstance(feedback_data, list):
                    for signal in feedback_data:
                        sentiment = signal.get("sentiment", "neutral")
                        if sentiment == "positive":
                            positive_patterns.append("Previous executions were well-received")
                        elif sentiment == "negative":
                            negative_patterns.append("Previous executions had negative feedback")
                        # Extract user preferences from learning_signals
                        learning_signals = signal.get("learningSignals", {})
                        if learning_signals.get("user_input_length"):
                            user_preferences.append("User provides detailed input")
                elif isinstance(feedback_data, dict):
                    # Already aggregated
                    positive_patterns = feedback_data.get("positive_patterns", [])
                    negative_patterns = feedback_data.get("negative_patterns", [])
                    user_preferences = feedback_data.get("user_preferences", [])
                
                if positive_patterns or negative_patterns or user_preferences:
                    learning_context = f"""

LEARNING FROM PREVIOUS EXECUTIONS:
- What worked: {', '.join(positive_patterns) if positive_patterns else 'No positive patterns yet'}
- What didn't: {', '.join(negative_patterns) if negative_patterns else 'No negative patterns yet'}
- User preferences: {', '.join(user_preferences) if user_preferences else 'No preferences yet'}

Generate a prompt that AVOIDS previous failures and LEVERAGES what worked."""
            
            # Build generation prompt
            generation_prompt = f"""Generate a specialized prompt for this widget family agent:

FAMILY IDENTITY:
- Family Name: {family_name}
- Mission: {mission}
- Collaboration Style: {collaboration_style}
- Quality Standard: {quality_standard}

SELECTED AGENT:
- Role: {agent_role}
- Personality: {agent_personality}
- Responsibilities: {', '.join(agent_responsibilities)}

OPERATION: {operation}

Generate a complete prompt that:
1. Identifies the agent's role and personality
2. References the family mission
3. Provides operation-specific instructions
4. Includes quality standards
5. Uses existing artifacts and sibling context

Context variables available (use these in your prompt):
- {{{{family_identity}}}} - Family identity and agent roster
- {{{{artifacts}}}} - Existing project artifacts
- {{{{siblings}}}} - Other widget families in project
- {{{{execution_context}}}} - User's execution prompt

TOOL SELECTION:
Based on the agent's role, responsibilities, and operation, select ONE specific tool that the agent needs:
- Research/analysis tasks → "search_web" or "search_wikipedia" (choose most specific)
- Email sending tasks → "send_email", "send_email_reply", or "create_draft_email" (choose most specific)
- Email reading tasks → "get_latest_emails", "get_unread_emails", "search_emails", "get_emails_by_thread", etc. (choose most specific)
- Calculation tasks → "calculate"
- Widget creation → "create_widget"
- Widget updates → "update_widget"
- No clear need → null (don't select a tool "just in case")

CRITICAL: Use granular, specific tool names. "get_latest_emails" is better than "read_email" because it's clear what the agent can do. The goal is to give the agent ONE very specific capability so it cannot mess up.

Available Tools:
**Email Reading:**
- "get_latest_emails" - Get the latest X emails from inbox
- "get_unread_emails" - Get unread emails
- "search_emails" - Search emails by query string
- "get_emails_by_thread" - Get all emails from a specific thread
- "get_emails_by_date" - Get emails within a date range
- "get_emails_from_user" - Get emails from a specific sender
- "get_starred_emails" - Get starred emails
- "get_emails_by_context" - Get emails matching a search term/context
- "read_email" - Generic read (use specific method above if possible)

**Email Sending:**
- "send_email" - Send email immediately
- "send_email_reply" - Reply to an existing email thread
- "create_draft_email" - Create and save a draft email

**Other Tools:**
- "search_web" - Search the web using Google
- "search_wikipedia" - Search Wikipedia
- "calculate" - Perform calculations
- "create_widget" - Create new widgets
- "update_widget" - Update existing widgets

Return ONLY the prompt text, no explanation.{learning_context}"""
            
            # Generate using LLM with timeout protection and structured output
            # CRITICAL: Include full context profile for prompt generation (vector search, project items, A2A notes)
            # This ensures prompt_generator has access to relevant user context for better prompt quality
            # CRITICAL: Use structured output to get both prompt and tool selection
            try:
                result = await asyncio.wait_for(
                    run_agent(
                        user_id=user_id,
                        input=generation_prompt,
                        agent_type="prompt_generator",
                        provider="azure",
                        model_id="llama-4-scout-17b-16e",
                        project_id=project_id,
                        widget_id=widget_id,
                        widget_config=widget_config,
                        output_schema=PromptGenerationOutput,  # Structured output for prompt + tool
                        context_profile=ContextProfile(
                            include_user_info=True,
                            include_shards=True,  # Vector search enabled
                            include_project_items=bool(project_id),  # Project items if project_id available
                            include_a2a_notes=True,  # Always include A2A notes
                            manual_overrides={
                                "project_id": project_id,
                                "conversation_id": conversation_id,
                                "content_types": ["message", "note", "shard"],
                                "vector_search_limit": 10
                            }
                        )
                    ),
                    timeout=60.0  # 60 second timeout
                )
            except asyncio.TimeoutError:
                logger.error(
                    f"[PromptGen] LLM call timed out after 60s - "
                    f"widget_id={widget_id}, operation={operation}, user_id={user_id}"
                )
                return None
            except Exception as e:
                logger.error(
                    f"[PromptGen] run_agent exception - "
                    f"widget_id={widget_id}, operation={operation}, user_id={user_id}: {e}",
                    exc_info=True
                )
                return None
            
            # Validate result structure
            if not result:
                logger.error(
                    f"[PromptGen] run_agent returned None - "
                    f"widget_id={widget_id}, operation={operation}, user_id={user_id}"
                )
                return None
            
            if not isinstance(result, AgentInvocationResult):
                logger.error(
                    f"[PromptGen] Invalid result type: {type(result)} - "
                    f"widget_id={widget_id}, operation={operation}, user_id={user_id}"
                )
                return None
            
            if not hasattr(result, 'run_output') or not result.run_output:
                logger.error(
                    f"[PromptGen] Missing run_output in result - "
                    f"widget_id={widget_id}, operation={operation}, user_id={user_id}"
                )
                return None
            
            # Extract structured output (prompt + tool)
            output_content = result.run_output.content
            
            # Parse structured output
            if isinstance(output_content, dict):
                # Already parsed as dict (structured output)
                generated_prompt = output_content.get("prompt", "")
                selected_tool = output_content.get("tool")
            elif isinstance(output_content, PromptGenerationOutput):
                # Already parsed as Pydantic model
                generated_prompt = output_content.prompt
                selected_tool = output_content.tool
            elif isinstance(output_content, str):
                # Fallback: Try to parse as JSON string
                try:
                    import json
                    parsed = json.loads(output_content)
                    generated_prompt = parsed.get("prompt", "")
                    selected_tool = parsed.get("tool")
                except (json.JSONDecodeError, AttributeError):
                    # Legacy: String output (no structured output)
                    generated_prompt = output_content
                    selected_tool = None
                    logger.warning(
                        f"[PromptGen] Legacy string output detected - no tool selection. "
                        f"widget_id={widget_id}, operation={operation}"
                    )
            else:
                logger.error(
                    f"[PromptGen] Invalid content type: {type(output_content)} - "
                    f"widget_id={widget_id}, operation={operation}, user_id={user_id}"
                )
                return None
            
            # Validate prompt
            if not isinstance(generated_prompt, str):
                logger.error(
                    f"[PromptGen] Invalid prompt type: {type(generated_prompt)} - "
                    f"widget_id={widget_id}, operation={operation}, user_id={user_id}"
                )
                return None
            
            if not generated_prompt or len(generated_prompt) < 50:
                logger.error(
                    f"[PromptGen] Generated prompt too short or empty - "
                    f"widget_id={widget_id}, operation={operation}, user_id={user_id}, "
                    f"length={len(generated_prompt) if generated_prompt else 0}"
                )
                return None
            
            # Validate tool (must be string or None)
            if selected_tool is not None and not isinstance(selected_tool, str):
                logger.warning(
                    f"[PromptGen] Invalid tool type: {type(selected_tool)} - expected string or None. "
                    f"widget_id={widget_id}, operation={operation}, setting tool=None"
                )
                selected_tool = None
            
            logger.info(
                f"[PromptGen] Generated prompt: {len(generated_prompt)} chars, "
                f"tool: {selected_tool or 'none'}"
            )
            
            # Save to Convex
            from app.convex_toolkit.api.prompts_convex import create_widget_prompt
            
            if not widget_id:
                logger.error(
                    f"[PromptGen] No widget_id found in config - "
                    f"operation={operation}, user_id={user_id}"
                )
                return None
            
            # Build tags for discovery
            tags = [
                "widget",
                family_name.lower().replace(" ", "_"),
                operation,
                agent_role.lower().replace(" ", "_")
            ]
            
            prompt_id_response = await create_widget_prompt(
                widget_id=widget_id,
                operation=operation,
                content=generated_prompt,
                tags=tags,
                user_id=user_id,
                tool=selected_tool  # Pass tool from structured output
            )
            
            if prompt_id_response.success:
                prompt_id = prompt_id_response.data
                logger.info(
                    f"[PromptGen] ✅ Generated and saved prompt for {family_name} - "
                    f"{operation} (ID: {prompt_id})"
                )
                
                # VERIFICATION: Confirm prompt is discoverable (Pattern C)
                # WHY: Prompts must be queryable by widget_id + operation for Universal Prompt System.
                # If a prompt is saved but not discoverable, widgets will fail silently.
                # Per Phase 4 of widget_superpowers_activation blueprint. Non-blocking per LAW IV.
                try:
                    from app.convex_toolkit.api.prompts_convex import query_widget_prompts
                    
                    verify_response = await query_widget_prompts(
                        widget_id=widget_id,
                        operation=operation
                    )
                    
                    if verify_response.success and verify_response.data:
                        found_prompt = any(p.get("_id") == prompt_id for p in verify_response.data)
                        if found_prompt:
                            logger.info(f"[PromptGen] ✅ Verified prompt {prompt_id} is discoverable")
                        else:
                            logger.warning(f"[PromptGen] ⚠️ Prompt {prompt_id} not found in query results")
                    else:
                        logger.warning(f"[PromptGen] ⚠️ Failed to verify prompt: {verify_response.error}")
                except Exception as e:
                    logger.warning(f"[PromptGen] ⚠️ Verification error: {e}")
                    # Non-blocking - prompt generation succeeds even if verification fails
                
                return prompt_id
            else:
                logger.error(
                    f"[PromptGen] Failed to save prompt - "
                    f"widget_id={widget_id}, operation={operation}, user_id={user_id}, "
                    f"error={prompt_id_response.error}, "
                    f"prompt_length={len(generated_prompt) if generated_prompt else 0}"
                )
                return None
                
        except Exception as e:
            logger.error(
                f"[PromptGen] Exception generating widget prompt - "
                f"operation={operation}, user_id={user_id}: {e}",
                exc_info=True
            )
            return None


# Singleton instance
_widget_prompt_generator: Optional[WidgetPromptGenerator] = None


def get_widget_prompt_generator() -> WidgetPromptGenerator:
    """Get singleton widget prompt generator instance."""
    global _widget_prompt_generator
    if _widget_prompt_generator is None:
        _widget_prompt_generator = WidgetPromptGenerator()
    return _widget_prompt_generator

