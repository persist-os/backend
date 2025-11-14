"""
Widget Operation Helpers - Extracted from artifact_executor_v2.py

CRITICAL: These are reusable components for widget execution.
DO NOT add orchestration logic here - keep it in widget_executor.py
"""

import logging
import asyncio
from typing import Dict, Any, Optional, List, Literal
from pydantic import BaseModel, Field

from app.agents.agent_factory import run_agent

logger = logging.getLogger(__name__)


# ============================================================================
# MODELS (Pydantic schemas for structured output)
# ============================================================================

class InformationCheck(BaseModel):
    """Widget's assessment of whether it has enough information."""
    has_enough_info: bool = Field(
        description="True if widget has all information needed to complete task"
    )
    missing_info: List[str] = Field(
        default_factory=list,
        description="List of specific information that is missing"
    )
    questions: List[str] = Field(
        default_factory=list,
        description="Specific questions to ask user (if has_enough_info=False)"
    )
    suggested_answers: Optional[List[List[str]]] = Field(
        None,
        description="Suggested answers for each question (parallel array)"
    )
    announcement: str = Field(
        description="Conversational announcement about the information check (e.g., 'Checking if widget has sufficient information to proceed. Found 2 missing pieces: deadline and target audience.')"
    )


class ArtifactAction(BaseModel):
    """Widget's plan for a single artifact action."""
    action: Literal["create", "update", "skip"] = Field(
        description="What action to take: create new artifact, update existing, or skip"
    )
    artifact_type: str = Field(
        description="Type of artifact (e.g., 'structured_list', 'tracker', 'timeline')"
    )
    artifact_id: Optional[str] = Field(
        None,
        description="ID of existing artifact to update (required if action='update')"
    )
    reason: str = Field(
        description="Why this action was chosen (brief explanation)"
    )


class ArtifactActionPlan(BaseModel):
    """Widget's complete action plan for all artifacts."""
    actions: List[ArtifactAction] = Field(
        description="List of actions widget plans to take"
    )
    collaboration_notes: Optional[str] = Field(
        None,
        description="Notes about collaboration with sibling families"
    )
    announcement: str = Field(
        description="Conversational announcement about the artifact planning (e.g., 'Planning artifact actions. Will create timeline and update existing report with new data.')"
    )


# ============================================================================
# RUNTIME DISCOVERY (fetch artifacts and siblings)
# ============================================================================

async def discover_project_artifacts(
    project_id: str,
    user_id: str
) -> List[Dict[str, Any]]:
    """
    Discover all artifacts in project at runtime.
    
    Returns:
        List of artifact dicts
    """
    try:
        from app.convex_toolkit.api.widget_artifacts_convex import get_project_artifacts
        
        logger.info(f"[DISCOVER] Fetching artifacts for project {project_id}")
        response = await get_project_artifacts(project_id=project_id, user_id=user_id)
        
        if response.success and response.data:
            artifacts = response.data
            logger.info(f"[DISCOVER] Found {len(artifacts)} artifacts")
            return artifacts
        
        return []
        
    except Exception as e:
        logger.error(f"[DISCOVER] Failed to fetch artifacts: {e}", exc_info=True)
        return []


async def discover_sibling_families(
    project_id: str,
    user_id: str,
    widget_id: str
) -> List[Dict[str, Any]]:
    """
    Discover all sibling widget families in project at runtime.
    
    Args:
        widget_id: Current widget's ID (to filter out self)
    
    Returns:
        List of sibling widget dicts
    """
    try:
        from app.convex_toolkit.api.project_widgets_convex import get_project_widgets_by_project
        
        logger.info(f"[DISCOVER] Fetching sibling families for project {project_id}")
        response = await get_project_widgets_by_project(project_id=project_id, user_id=user_id)
        
        if response and isinstance(response, dict):
            # Response is a dict with "widgets" key
            all_families = response.get("widgets", [])
            # Filter out self
            siblings = [
                w for w in all_families
                if w.get("_id") != widget_id and w.get("widget_id") != widget_id
            ]
            logger.info(f"[DISCOVER] Found {len(siblings)} sibling families")
            return siblings
        
        return []
        
    except Exception as e:
        logger.error(f"[DISCOVER] Failed to fetch siblings: {e}", exc_info=True)
        return []


# ============================================================================
# INFORMATION CHECK (does widget have enough info?)
# ============================================================================

async def check_information_completeness(
    widget_config: Dict[str, Any],
    existing_artifacts: List[Dict[str, Any]],
    sibling_families: List[Dict[str, Any]],
    project_id: str,
    user_id: str,
    execution_prompt: Optional[str]
) -> InformationCheck:
    """
    Pre-check: Ask widget family if it has enough information to complete its task.
    
    Uses Universal Prompt System for dynamic, learning-enabled prompts.
    
    Returns:
        InformationCheck with assessment and potential questions
    """
    try:
        from app.services.prompt_formatters import PromptFormatters
        from app.models.agent_invocation_models import ContextProfile
        
        # Execute check using unified run_agent() API with Universal Prompt System
        # CRITICAL: Include full context profile for information checks (vector search, project items, A2A notes)
        result = await run_agent(
            user_id=user_id,
            input="",  # Prompt composed from Convex blocks
            agent_type="information_check",
            provider="azure",  # Azure Llama 4 Scout for fast structured output
            model_id="llama-4-scout-17b-16e",
            project_id=project_id,
            widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
            widget_config=widget_config,  # Contains familyIdentity, agentRoster
            operation="information_check",  # Operation-specific prompts from Convex
            template_context={  # Template variables for {{variable}} substitution
                "artifacts": PromptFormatters.format_artifacts_summary(existing_artifacts),
                "siblings": PromptFormatters.format_siblings(sibling_families),
                "execution_context": PromptFormatters.format_execution_context(execution_prompt)
            },
            context_profile=ContextProfile(
                include_user_info=True,
                include_shards=True,  # Vector search enabled
                include_project_items=True,  # Project items prioritized
                include_a2a_notes=True,  # Already default, but explicit
                manual_overrides={
                    "project_id": project_id,
                    "conversation_id": widget_config.get("conversation_id"),
                    "content_types": ["message", "note", "shard"],
                    "vector_search_limit": 10
                }
            ),
            output_schema=InformationCheck  # Pydantic-native structured output
        )
        
        # Extract structured output from result
        info_check = result.output_data
        
        if not info_check:
            logger.error("[INFO_CHECK] No output_data in result")
            # Default to safe: assume we need more info
            return InformationCheck(
                has_enough_info=False,
                missing_info=["Unable to verify information completeness"],
                questions=["Please provide more context about what you want this widget to do."],
                announcement="Unable to verify information completeness - defaulting to requesting more context."
            )
        
        logger.info(
            f"[INFO_CHECK] Result: has_enough_info={info_check.has_enough_info}, "
            f"questions={len(info_check.questions)}"
        )
        
        # Post announcement to conversation if available
        conversation_id = widget_config.get("conversation_id")
        if conversation_id and info_check.announcement:
            try:
                from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
                family_name = widget_config.get("familyIdentity", {}).get("familyName", "Widget")
                factory = get_conversational_factory()
                result = await factory.post_widget_agent_announcement(
                    project_id=project_id,
                    user_id=user_id,
                    widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
                    family_name=family_name,
                    agent_name="Information Checker",
                    announcement=info_check.announcement,
                    conversation_id=conversation_id
                )
                if result.success:
                    logger.info(f"[INFO_CHECK] ✅ Posted announcement to conversation")
            except Exception as e:
                logger.warning(f"[INFO_CHECK] Failed to post announcement: {e}")
        
        return info_check
        
    except Exception as e:
        logger.error(f"[INFO_CHECK] Error: {e}", exc_info=True)
        # Default to safe: assume we need more info
        return InformationCheck(
            has_enough_info=False,
            missing_info=["Error during information check"],
            questions=["Please provide more context about your project."],
            announcement="Error during information check - requesting more context."
        )


# ============================================================================
# ARTIFACT PLANNING (what artifacts to create/update/skip?)
# ============================================================================

async def plan_artifact_actions(
    widget_config: Dict[str, Any],
    existing_artifacts: List[Dict[str, Any]],
    sibling_families: List[Dict[str, Any]],
    project_id: str,
    user_id: str,
    execution_prompt: Optional[str] = None,
    tool_info: Optional[Dict[str, Any]] = None
) -> ArtifactActionPlan:
    """
    Widget decides what artifacts to create/update/skip.
    
    Uses Universal Prompt System with dynamic block composition.
    
    Args:
        widget_config: Widget configuration
        existing_artifacts: Existing artifacts in project
        sibling_families: Sibling widget families
        project_id: Project ID
        user_id: User ID
        execution_prompt: Optional execution context for tool detection
        tool_info: Optional tool info dict with tools, config, mentioned_systems
    
    Returns:
        ArtifactActionPlan with list of actions to take
    """
    try:
        from app.services.prompt_formatters import PromptFormatters
        
        # Extract tools and config from tool_info (graceful failure)
        tools = tool_info.get("tools", []) if tool_info else []
        config = tool_info.get("config", {}) if tool_info else {}
        mentioned_systems = tool_info.get("mentioned_systems", []) if tool_info else []
        
        # Extract config parameters
        model_id = config.get("model") if config else None
        temperature = config.get("temperature") if config else None
        max_tokens = config.get("max_completion_tokens") if config else None
        
        # Default provider/model if config doesn't specify
        provider = "azure"  # Azure Llama 4 Scout
        default_model_id = "llama-4-scout-17b-16e"
        
        # Log tool/config status for clarity
        if config:
            logger.info(
                f"[ARTIFACT_PLAN] Using optimization config for {mentioned_systems}: "
                f"model={model_id or default_model_id}, temperature={temperature}, "
                f"max_tokens={max_tokens}, tools={len(tools)}"
            )
        elif mentioned_systems:
            logger.info(
                f"[ARTIFACT_PLAN] No optimization config found for {mentioned_systems}, "
                f"using defaults: provider={provider}, model={default_model_id}, "
                f"tools={len(tools)}"
            )
        
        # Execute planning using Universal Prompt System with Convex prompts
        result = await run_agent(
            user_id=user_id,
            input="",  # Prompt composed from Convex blocks
            agent_type="artifact_planner",
            provider=provider,
            model_id=model_id or default_model_id,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=tools,  # Pass tools if available
            project_id=project_id,
            widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
            widget_config=widget_config,
            operation="artifact_planning",
            template_context={
                "artifacts": PromptFormatters.format_artifacts_detail(existing_artifacts),
                "siblings": PromptFormatters.format_siblings(sibling_families)
            },
            output_schema=ArtifactActionPlan
        )
        
        # Extract structured output
        action_plan = result.output_data
        
        if not action_plan:
            logger.error("[ARTIFACT_PLAN] No output_data in result")
            # PHASE 2: Default to UPDATE existing artifacts if they exist, CREATE otherwise
            default_type = get_default_artifact_type(widget_config.get("widget_type", "unknown"))
            
            # Check if artifact of this type already exists
            existing_artifact = _find_artifact_by_type(existing_artifacts, default_type)
            
            if existing_artifact:
                # UPDATE existing artifact
                artifact_id = existing_artifact.get("_id") or existing_artifact.get("artifact_id")
                logger.info(
                    f"[ARTIFACT_PLAN] Existing artifact found: {artifact_id}, "
                    f"setting action='update' (collaboration_mode will be set to 'update' during artifact generation)"
                )
                return ArtifactActionPlan(
                    actions=[
                        ArtifactAction(
                            action="update",
                            artifact_type=default_type,
                            artifact_id=artifact_id,
                            reason="Existing artifact found, updating"
                        )
                    ],
                    announcement="Updating existing artifact."
                )
            else:
                # CREATE new artifact (should be rare - artifacts created upfront)
                logger.warning(
                    f"[ARTIFACT_PLAN] No existing artifact of type {default_type} found. "
                    f"This should be rare as artifacts are created upfront."
                )
                return ArtifactActionPlan(
                    actions=[
                        ArtifactAction(
                            action="create",
                            artifact_type=default_type,
                            reason="Planning failed, defaulting to create (no existing artifact found)"
                        )
                    ],
                    announcement="Planning failed - defaulting to create single artifact."
                )
        
        logger.info(f"[ARTIFACT_PLAN] Planned {len(action_plan.actions)} actions")
        
        # Post announcement to conversation if available
        conversation_id = widget_config.get("conversation_id")
        if conversation_id and action_plan.announcement:
            try:
                from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
                family_name = widget_config.get("familyIdentity", {}).get("familyName", "Widget")
                factory = get_conversational_factory()
                result = await factory.post_widget_agent_announcement(
                    project_id=project_id,
                    user_id=user_id,
                    widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
                    family_name=family_name,
                    agent_name="Artifact Planner",
                    announcement=action_plan.announcement,
                    conversation_id=conversation_id
                )
                if result.success:
                    logger.info(f"[ARTIFACT_PLAN] ✅ Posted announcement to conversation")
            except Exception as e:
                logger.warning(f"[ARTIFACT_PLAN] Failed to post announcement: {e}")
        
        return action_plan
        
    except Exception as e:
        logger.error(f"[ARTIFACT_PLAN] Error: {e}", exc_info=True)
        # PHASE 2: Default to UPDATE existing artifacts if they exist, CREATE otherwise
        default_type = get_default_artifact_type(widget_config.get("widget_type", "unknown"))
        
        # Check if artifact of this type already exists
        existing_artifact = _find_artifact_by_type(existing_artifacts, default_type)
        
        if existing_artifact:
            # UPDATE existing artifact
            artifact_id = existing_artifact.get("_id") or existing_artifact.get("artifact_id")
            return ArtifactActionPlan(
                actions=[
                    ArtifactAction(
                        action="update",
                        artifact_type=default_type,
                        artifact_id=artifact_id,
                        reason="Error during planning, defaulting to update existing artifact"
                    )
                ],
                announcement="Error during planning - defaulting to update existing artifact."
            )
        else:
            # CREATE new artifact (should be rare - artifacts created upfront)
            logger.warning(
                f"[ARTIFACT_PLAN] No existing artifact of type {default_type} found. "
                f"This should be rare as artifacts are created upfront."
            )
            return ArtifactActionPlan(
                actions=[
                    ArtifactAction(
                        action="create",
                        artifact_type=default_type,
                        reason="Error during planning, defaulting to create (no existing artifact found)"
                    )
                ],
                announcement="Error during planning - defaulting to create single artifact."
            )


# ============================================================================
# PROMPT EFFECTIVENESS TRACKING
# ============================================================================

async def track_prompt_effectiveness(
    widget_id: str,
    operation: str,
    success: bool
) -> None:
    """
    Track prompt effectiveness for learning (async, non-blocking).
    
    Passes raw execution result to Convex, which calculates effectiveness metrics internally.
    """
    try:
        from app.convex_toolkit.api.prompts_convex import (
            query_widget_prompts,
            update_prompt_effectiveness
        )
        
        # Query widget prompts for this operation
        prompts_response = await query_widget_prompts(widget_id=widget_id, operation=operation)
        
        if not prompts_response.success or not prompts_response.data:
            logger.debug(f"[PROMPT_TRACK] No prompts found for widget {widget_id}, operation {operation}")
            return
        
        prompts = prompts_response.data
        
        # Collect all update tasks (no await in loop - LAW IV compliance)
        update_tasks = []
        prompt_ids = []  # Store prompt IDs for logging
        
        for prompt in prompts:
            prompt_id = prompt.get("_id")
            if not prompt_id:
                continue
            
            # Create update task (no await yet) - pass raw execution result
            update_tasks.append(
                update_prompt_effectiveness(
                    prompt_id=prompt_id,
                    execution_success=success,
                    usage_increment=1
                )
            )
            
            # Store prompt ID for logging
            prompt_ids.append(prompt_id)
        
        # Execute all updates in parallel (LAW IV: Atomicity)
        if update_tasks:
            results = await asyncio.gather(*update_tasks, return_exceptions=True)
            
            # Log results (handle exceptions gracefully)
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    logger.debug(
                        f"[PROMPT_TRACK] Failed to update prompt {prompt_ids[i]}: {result}"
                    )
                elif hasattr(result, 'success') and result.success:
                    logger.debug(
                        f"[PROMPT_TRACK] Updated prompt {prompt_ids[i]}: execution_success={success}"
                    )
                else:
                    logger.debug(
                        f"[PROMPT_TRACK] Update failed for prompt {prompt_ids[i]}: {getattr(result, 'error', 'Unknown error')}"
                    )
            
    except Exception as e:
        logger.debug(f"[PROMPT_TRACK] Error (non-fatal): {e}")


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def get_default_artifact_type(widget_type: str) -> str:
    """Get default artifact type for a widget type."""
    type_map = {
        "tracker": "tracker",
        "timeline": "timeline",
        "list": "structured_list",
        "report": "report",
        "analysis": "analysis",
        "email": "email",
        "communication": "email",
        "outreach": "email"
    }
    return type_map.get(widget_type.lower(), "structured_list")


def extract_family_info(widget_config: Dict[str, Any]) -> tuple[str, str]:
    """
    Extract family name and mission from widget config.
    
    Returns:
        (family_name, mission)
    """
    family_identity = widget_config.get("familyIdentity", {})
    family_name = family_identity.get("familyName", "Unknown Family")
    mission = family_identity.get("mission", "")
    return family_name, mission


def _find_artifact_by_type(artifacts: List[Dict[str, Any]], artifact_type: str) -> Optional[Dict[str, Any]]:
    """
    Find first artifact of given type in list.
    
    PHASE 2: Helper function to prioritize UPDATE over CREATE.
    Used when planning fails to find existing artifacts to update.
    
    Args:
        artifacts: List of artifact dicts
        artifact_type: Type of artifact to find
    
    Returns:
        Artifact dict if found, None otherwise
    """
    if not artifacts:
        return None
    
    for artifact in artifacts:
        # Handle different field names for artifact type
        art_type = artifact.get("type") or artifact.get("artifact_type") or artifact.get("artifactType")
        if art_type == artifact_type:
            return artifact
    
    return None


def extract_artifact_title(
    artifact: Dict[str, Any],
    widget_config: Dict[str, Any],
    artifact_type: Optional[str] = None
) -> str:
    """
    Extract artifact title with comprehensive fallback chain.
    
    Priority order:
    1. artifact.title (top-level)
    2. artifact.data.title (nested)
    3. artifact.data.markdown first heading (for reports)
    4. widget_config.title (widget title)
    5. "Untitled Artifact" (final fallback)
    
    Args:
        artifact: Artifact dict (may have title, data.title, or data.markdown)
        widget_config: Widget configuration (for fallback title)
        artifact_type: Optional artifact type (for report markdown extraction)
    
    Returns:
        Extracted title string
    """
    # Priority 1: Top-level title from artifact
    artifact_title = artifact.get("title")
    
    if artifact_title:
        return artifact_title
    
    # Priority 2: Extract from data.title (for nested structures)
    if isinstance(artifact.get("data"), dict):
        artifact_title = artifact.get("data", {}).get("title")
        if artifact_title:
            return artifact_title
        
        # Priority 3: Extract from markdown first heading (for reports)
        artifact_type_from_data = artifact_type or artifact.get("type") or artifact.get("artifact_type")
        if artifact_type_from_data == "report":
            markdown = artifact.get("data", {}).get("markdown", "")
            if markdown:
                import re
                match = re.search(r'^#\s+(.+)$', markdown, re.MULTILINE)
                if match:
                    return match.group(1).strip()
    
    # Priority 4: Fallback to widget title
    widget_title = widget_config.get("title") if widget_config else None
    if widget_title:
        return widget_title
    
    # Priority 5: Final fallback
    return "Untitled Artifact"

