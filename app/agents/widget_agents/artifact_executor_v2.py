"""
Artifact-Aware Widget Executor v2

CRITICAL PHILOSOPHY:
- Widgets are autonomous AI agents
- Artifacts are structured data outputs
- Widgets DECIDE what artifacts to create/update
- Widgets SEE all project artifacts
- Widgets ASK questions if they lack information
- Widgets NEVER hallucinate or fill in blanks

Flow:
1. Fetch existing artifacts (widget becomes artifact-aware)
2. Pre-check: Does widget have enough info?
3. If NO: Ask user questions, pause execution
4. If YES: Generate artifacts
5. Save artifacts to Convex
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.agents.agent_factory import create_agent_invocation, AgentConfig
from app.models.agent_invocation_models import AgentInvocationConfig, ContextProfile
from app.models.artifact_registry import ArtifactRegistry
from app.utility import load_prompt
from app.convex_toolkit.api.widget_artifacts_convex import (
    get_project_artifacts,
    save_artifacts_batch
)
from app.agents.widget_agents.widget_question import request_user_input
from pydantic import BaseModel, Field
from typing import Literal

logger = logging.getLogger(__name__)


class ArtifactDecision(BaseModel):
    """Widget's decision about what artifacts to create/update."""
    action: Literal["create", "update", "skip"] = Field(
        description="What to do: create new artifact, update existing, or skip"
    )
    artifact_type: Optional[Literal["structured_list", "report", "analysis", "summary", "tracker", "timeline"]] = Field(
        None,
        description="Type of artifact to create/update"
    )
    artifact_id: Optional[str] = Field(
        None,
        description="ID of existing artifact to update (if action=update)"
    )
    reasoning: str = Field(
        description="Why this action was chosen"
    )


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


async def execute_widget(
    widget_id: str,
    widget_config: Dict[str, Any],
    user_id: str,
    project_id: str,
    execution_prompt: Optional[str] = None
) -> Dict[str, Any]:
    """
    Execute widget family with full family awareness and runtime discovery.
    
    Widget discovers artifacts and siblings at RUNTIME via background jobs.
    No pre-defined relationships - everything is dynamic.
    
    Args:
        widget_id: Widget ID
        widget_config: Full widget configuration (including familyIdentity, agentRoster, etc.)
        user_id: User ID
        project_id: Project ID
        execution_prompt: Optional custom execution context
    
    Returns:
        Dict with:
            - output_id: Execution ID
            - artifacts: List of generated artifact dicts
            - project_id: Project ID
            - widget_id: Widget ID
    """
    try:
        # Extract family identity (NEW - Phase 2)
        family_identity = widget_config.get("familyIdentity", {})
        agent_roster = widget_config.get("agentRoster", [])
        
        family_name = family_identity.get("familyName", "Unknown Family")
        logger.info(
            f"[ARTIFACT_EXECUTOR_V2] Executing {family_name} "
            f"with {len(agent_roster)} agents in roster"
        )
        
        # STEP 1: Fetch ALL artifacts in project (widget discovers at runtime)
        logger.info(f"[ARTIFACT_EXECUTOR_V2] Discovering artifacts for project {project_id}")
        existing_artifacts_response = await get_project_artifacts(
            project_id=project_id,
            user_id=user_id
        )
        
        existing_artifacts = []
        if existing_artifacts_response.success and existing_artifacts_response.data:
            existing_artifacts = existing_artifacts_response.data
            logger.info(
                f"[ARTIFACT_EXECUTOR_V2] Discovered {len(existing_artifacts)} artifacts"
            )
        
        # STEP 2: Fetch ALL widget families in project (widget discovers siblings)
        logger.info(f"[ARTIFACT_EXECUTOR_V2] Discovering sibling families")
        from app.convex_toolkit.api.project_widgets_convex import get_project_widgets
        
        all_families_response = await get_project_widgets(
            project_id=project_id,
            user_id=user_id
        )
        
        sibling_families = []
        if all_families_response and hasattr(all_families_response, 'data'):
            all_families = all_families_response.data or []
            # Filter out self
            sibling_families = [
                w for w in all_families
                if w.get("_id") != widget_id and w.get("widget_id") != widget_id
            ]
            logger.info(
                f"[ARTIFACT_EXECUTOR_V2] Discovered {len(sibling_families)} sibling families"
            )
        
        # STEP 3: Pre-check - Does widget have enough information?
        logger.info(f"[ARTIFACT_EXECUTOR_V2] Running information check")
        info_check = await _check_information_completeness(
            widget_config=widget_config,
            existing_artifacts=existing_artifacts,
            sibling_families=sibling_families,
            project_id=project_id,
            user_id=user_id,
            execution_prompt=execution_prompt
        )
        
        # STEP 3: If missing info, ask questions and pause
        if not info_check.has_enough_info:
            logger.info(
                f"[ARTIFACT_EXECUTOR_V2] Widget needs more information. "
                f"Missing: {info_check.missing_info}"
            )
            
            # Ask the first critical question
            if info_check.questions:
                first_question = info_check.questions[0]
                suggested = None
                if info_check.suggested_answers and len(info_check.suggested_answers) > 0:
                    suggested = info_check.suggested_answers[0]
                
                # Get family name for conversation posting
                family_identity = widget_config.get("familyIdentity", {})
                family_name = family_identity.get("familyName", widget_config.get("title", "Widget"))
                
                # This will raise NeedsUserInputException and pause execution
                request_user_input(
                    question=first_question,
                    context={
                        "user_id": user_id,
                        "widget_id": widget_id,
                        "project_id": project_id,
                        "family_name": family_name,  # For conversation posting
                        "missing_info": info_check.missing_info,
                        "all_questions": info_check.questions
                    },
                    suggested_answers=suggested
                )
                # Execution stops here - will resume when user answers
        
        # STEP 4: Widget has enough info - proceed with artifact generation
        logger.info(f"[ARTIFACT_EXECUTOR_V2] Family has sufficient information, proceeding")
        
        # Generate artifacts with full family awareness
        generated_artifacts = await _generate_artifacts(
            widget_config=widget_config,
            existing_artifacts=existing_artifacts,
            sibling_families=sibling_families,
            project_id=project_id,
            user_id=user_id,
            widget_id=widget_id,
            execution_prompt=execution_prompt
        )
        
        logger.info(
            f"[ARTIFACT_EXECUTOR_V2] Successfully generated {len(generated_artifacts)} artifacts"
        )
        
        return {
            "output_id": f"{widget_id}_{int(datetime.now().timestamp())}",
            "artifacts": generated_artifacts,
            "project_id": project_id,
            "widget_id": widget_id,
            "status": "completed"
        }
        
    except Exception as e:
        logger.error(
            f"[ARTIFACT_EXECUTOR_V2] Execution failed for widget {widget_id}: {e}",
            exc_info=True
        )
        raise


async def _check_information_completeness(
    widget_config: Dict[str, Any],
    existing_artifacts: List[Dict[str, Any]],
    sibling_families: List[Dict[str, Any]],
    project_id: str,
    user_id: str,
    execution_prompt: Optional[str]
) -> InformationCheck:
    """
    Pre-check: Ask widget family if it has enough information to complete its task.
    
    Returns:
        InformationCheck with assessment and potential questions
    """
    try:
        # Load information check prompt
        system_prompt = load_prompt("widget_artifact_executor/information_check_system")
        instructions = load_prompt("widget_artifact_executor/information_check_instructions")
        
        # Build context with family awareness
        widget_title = widget_config.get("title", "Unknown Widget")
        widget_description = widget_config.get("description", "")
        widget_type = widget_config.get("widget_type", "unknown")
        family_identity = widget_config.get("familyIdentity", {})
        agent_roster = widget_config.get("agentRoster", [])
        
        # Format family identity
        family_context = _format_family_identity(family_identity, agent_roster)
        
        # Format discovered artifacts and siblings
        artifacts_summary = _format_artifacts_summary(existing_artifacts)
        siblings_summary = _format_siblings(sibling_families)
        
        context_text = f"""
{family_context}

DISCOVERED ARTIFACTS (analyzed at runtime):
{artifacts_summary}

DISCOVERED SIBLING FAMILIES (analyzed at runtime):
{siblings_summary}

EXECUTION CONTEXT:
{execution_prompt or "No specific execution context provided"}

YOUR TASK (ASYNC - Take your time):
Assess whether your family has enough information to complete its mission.
- Review what sibling families have created
- Check if artifacts exist that your family should work on
- Determine if you need more information from the user

- If YES: Return has_enough_info=true
- If NO: List specific missing information and questions to ask the user

CRITICAL: NEVER guess or hallucinate. If you lack information, you MUST ask.
This is background execution - quality over speed.
"""
        
        # Create agent invocation
        agent_config = AgentConfig(
            agent_type="information_checker",
            provider="google",  # Structured output requires Google
            model_id="gemini-2.0-flash-exp",
            system_message=system_prompt,
            instructions=instructions
        )
        
        invocation_config = AgentInvocationConfig(
            agent_config=agent_config,
            user_id=user_id,
            context_profile=ContextProfile.NONE,  # No context enrichment for check
            output_schema=InformationCheck  # Pydantic-native structured output
        )
        
        # Execute check
        result = await create_agent_invocation(
            config=invocation_config,
            input_prompt=context_text
        )
        
        if not result.success:
            logger.error(f"[INFO_CHECK] Failed: {result.error}")
            # Default to safe: assume we need more info
            return InformationCheck(
                has_enough_info=False,
                missing_info=["Unable to verify information completeness"],
                questions=["Please provide more context about what you want this widget to do."]
            )
        
        # Parse structured output
        info_check = result.output_data
        logger.info(
            f"[INFO_CHECK] Result: has_enough_info={info_check.has_enough_info}, "
            f"questions={len(info_check.questions)}"
        )
        
        return info_check
        
    except Exception as e:
        logger.error(f"[INFO_CHECK] Error: {e}", exc_info=True)
        # Default to safe: assume we need more info
        return InformationCheck(
            has_enough_info=False,
            missing_info=["Error during information check"],
            questions=["Please provide more context about your project."]
        )


async def _generate_artifacts(
    widget_config: Dict[str, Any],
    existing_artifacts: List[Dict[str, Any]],
    sibling_families: List[Dict[str, Any]],
    project_id: str,
    user_id: str,
    widget_id: str,
    execution_prompt: Optional[str]
) -> List[Dict[str, Any]]:
    """
    Generate artifacts using widget family AI with full family awareness and runtime discovery.
    
    Returns:
        List of artifact dicts ready for Convex storage
    """
    try:
        # Load artifact generation prompts
        system_prompt = load_prompt("widget_artifact_executor/system")
        instructions = load_prompt("widget_artifact_executor/instructions")
        
        # Build context with family awareness
        widget_title = widget_config.get("title", "Unknown Widget")
        widget_description = widget_config.get("description", "")
        widget_type = widget_config.get("widget_type", "unknown")
        family_identity = widget_config.get("familyIdentity", {})
        agent_roster = widget_config.get("agentRoster", [])
        
        # Format family context
        family_context = _format_family_identity(family_identity, agent_roster)
        
        # Format discovered resources
        artifacts_detail = _format_artifacts_detail(existing_artifacts)
        siblings_detail = _format_siblings(sibling_families)
        
        context_text = f"""
{family_context}

DISCOVERED ARTIFACTS (analyzed at runtime):
{artifacts_detail}

DISCOVERED SIBLING FAMILIES (analyzed at runtime):
{siblings_detail}

EXECUTION CONTEXT:
{execution_prompt or "Execute your family's mission for this project"}

YOUR TASK (ASYNC - Take your time):
1. Analyze which artifacts your family should work on
2. Review what sibling families have done (read their outputs)
3. Decide which agents to spawn from your roster (if needed)
4. Collaborate on shared artifacts
5. Generate high-quality artifact data

ACTIONS:
   - CREATE a new artifact if needed
   - UPDATE an existing artifact if appropriate
   - SKIP if no action needed

This is background execution - prioritize quality over speed.
"""
        
        # Determine which artifact types widget should consider
        # This is based on widget_type → artifact_type mapping
        artifact_type_hint = _get_artifact_type_for_widget(widget_type)
        
        # Get Pydantic model for this artifact type
        artifact_model = ArtifactRegistry.get_model(artifact_type_hint)
        if not artifact_model:
            logger.error(f"[ARTIFACT_GEN] No model found for type: {artifact_type_hint}")
            return []
        
        # Create agent with structured output
        agent_config = AgentConfig(
            agent_type=f"artifact_generator_{widget_type}",
            provider="google",
            model_id="gemini-2.0-flash-exp",
            system_message=system_prompt,
            instructions=instructions
        )
        
        invocation_config = AgentInvocationConfig(
            agent_config=agent_config,
            user_id=user_id,
            context_profile=ContextProfile.MINIMAL,  # Light context for artifact generation
            output_schema=artifact_model  # Pydantic-native output
        )
        
        # Execute generation
        result = await create_agent_invocation(
            config=invocation_config,
            input_prompt=context_text
        )
        
        if not result.success:
            logger.error(f"[ARTIFACT_GEN] Failed: {result.error}")
            return []
        
        # Parse generated artifact
        artifact_data = result.output_data
        
        # Check if we should update existing or create new
        existing_artifact_id = _find_matching_artifact(
            artifact_type=artifact_type_hint,
            existing_artifacts=existing_artifacts
        )
        
        # Build artifact dict for Convex
        artifact_dict = {
            "projectId": project_id,
            "widgetId": widget_id,
            "userId": user_id,
            "artifactType": artifact_type_hint,
            "artifactData": artifact_data.model_dump(by_alias=True),
            "metadata": {
                "generatedAt": datetime.now().isoformat(),
                "widgetTitle": widget_title,
                "widgetType": widget_type
            }
        }
        
        if existing_artifact_id:
            artifact_dict["_id"] = existing_artifact_id
            artifact_dict["metadata"]["action"] = "update"
            logger.info(f"[ARTIFACT_GEN] Updating existing artifact: {existing_artifact_id}")
        else:
            artifact_dict["metadata"]["action"] = "create"
            logger.info(f"[ARTIFACT_GEN] Creating new artifact of type: {artifact_type_hint}")
        
        # Save to Convex
        save_response = await save_artifacts_batch(
            artifacts=[artifact_dict],
            user_id=user_id,
            project_id=project_id
        )
        
        if not save_response.success:
            logger.error(f"[ARTIFACT_GEN] Save failed: {save_response.error}")
            return []
        
        logger.info(f"[ARTIFACT_GEN] Successfully saved artifact")
        return [artifact_dict]
        
    except Exception as e:
        logger.error(f"[ARTIFACT_GEN] Error: {e}", exc_info=True)
        return []


def _format_family_identity(family_identity: Dict[str, Any], agent_roster: List[Dict[str, Any]]) -> str:
    """Format family identity and agent roster for context."""
    if not family_identity:
        # Fallback for widgets without family identity (backward compatibility)
        return "WIDGET IDENTITY:\n- Legacy widget (no family identity)"
    
    lines = ["FAMILY IDENTITY:"]
    lines.append(f"- Family Name: {family_identity.get('familyName', 'Unknown')}")
    lines.append(f"- Mission: {family_identity.get('mission', 'No mission defined')}")
    lines.append(f"- Collaboration Style: {family_identity.get('collaborationStyle', 'No style defined')}")
    lines.append(f"- Quality Standard: {family_identity.get('qualityStandard', 'No standard defined')}")
    
    if agent_roster:
        lines.append("\nAGENT ROSTER (You can spawn these agents as needed):")
        for agent in agent_roster:
            lines.append(f"\n  {agent.get('roleName', 'Unknown Role')}:")
            lines.append(f"  - Personality: {agent.get('personality', 'N/A')}")
            lines.append(f"  - Responsibilities: {', '.join(agent.get('responsibilities', []))}")
            lines.append(f"  - Spawn Condition: {agent.get('spawnCondition', 'N/A')}")
    else:
        lines.append("\nAGENT ROSTER: No agents defined")
    
    return "\n".join(lines)


def _format_siblings(sibling_families: List[Dict[str, Any]]) -> str:
    """Format sibling family information for context."""
    if not sibling_families:
        return "No sibling families in this project. You are the only family."
    
    lines = []
    for sibling in sibling_families:
        family_identity = sibling.get("familyIdentity", {})
        title = sibling.get("title", "Unknown Widget")
        family_name = family_identity.get("familyName", title)
        mission = family_identity.get("mission", "No mission")
        
        lines.append(f"- {family_name}: {mission}")
    
    return "\n".join(lines)


def _format_artifacts_summary(artifacts: List[Dict[str, Any]]) -> str:
    """Format artifacts as brief summary for information check."""
    if not artifacts:
        return "No existing artifacts in this project."
    
    summary_lines = []
    for artifact in artifacts:
        artifact_type = artifact.get("artifactType", "unknown")
        widget_id = artifact.get("widgetId", "unknown")
        created = artifact.get("createdAt", 0)
        
        summary_lines.append(f"- {artifact_type} (created by widget {widget_id})")
    
    return "\n".join(summary_lines)


def _format_artifacts_detail(artifacts: List[Dict[str, Any]]) -> str:
    """Format artifacts with full detail for generation context."""
    if not artifacts:
        return "No existing artifacts. You are starting fresh."
    
    detail_lines = []
    for idx, artifact in enumerate(artifacts, 1):
        artifact_type = artifact.get("artifactType", "unknown")
        artifact_data = artifact.get("artifactData", {})
        artifact_id = artifact.get("_id", "unknown")
        
        detail_lines.append(f"\n{idx}. {artifact_type.upper()} (ID: {artifact_id})")
        detail_lines.append(f"   Data: {str(artifact_data)[:200]}...")  # Truncate for readability
    
    return "\n".join(detail_lines)


def _get_artifact_type_for_widget(widget_type: str) -> str:
    """
    Map widget_type to default artifact_type.
    
    This provides a sensible default, but widget AI can decide differently.
    """
    mapping = {
        "tracker": "tracker",
        "task_tracker": "structured_list",
        "decision_logger": "tracker",
        "analyzer": "analysis",
        "reporter": "report",
        "summarizer": "summary",
        "timeline": "timeline"
    }
    
    return mapping.get(widget_type, "structured_list")  # Default fallback


def _find_matching_artifact(
    artifact_type: str,
    existing_artifacts: List[Dict[str, Any]]
) -> Optional[str]:
    """
    Find existing artifact of same type to update.
    
    Returns artifact ID if found, None if should create new.
    """
    for artifact in existing_artifacts:
        if artifact.get("artifactType") == artifact_type:
            return artifact.get("_id")
    
    return None

