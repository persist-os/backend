"""
Universal Artifact Executor

Replaces legacy widget_executor.py with artifact-first generation.

Key Features:
- Pydantic-native artifact generation (NO JSON parsing)
- Multi-artifact support (widgets can produce multiple artifacts)
- Collaborative artifact updates (widgets can update existing artifacts)
- Google provider only (user mandate for structured output)
- Dedicated artifact prompts from prompts/artifacts/
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.agents.agent_factory import create_agent_invocation, AgentConfig
from app.models.agent_invocation_models import AgentInvocationConfig, ContextProfile
from app.models.artifact_registry import ArtifactRegistry
from app.utility import load_prompt
from app.convex_toolkit.api.widget_artifacts_convex import (
    get_widget_artifacts,
    update_artifact_collaboration
)
from pydantic import BaseModel

logger = logging.getLogger(__name__)


async def execute_widget(
    widget_id: str,
    widget_config: Dict[str, Any],
    user_id: str,
    project_id: str,
    execution_prompt: Optional[str] = None
) -> Dict[str, Any]:
    """
    Execute widget using artifact-first pipeline.
    
    Generates artifacts based on widget's output_artifacts specification.
    Supports multiple artifacts per widget execution.
    Uses Pydantic-native structured output (zero JSON parsing).
    
    Args:
        widget_id: Widget ID
        widget_config: Widget configuration dict (must include output_artifacts)
        user_id: User ID
        project_id: Project ID
        execution_prompt: Optional custom prompt override
    
    Returns:
        Dict with:
            - output_id: Execution ID
            - artifacts: List of generated artifact dicts
            - project_id: Project ID
            - widget_id: Widget ID
    """
    try:
        logger.info(f"[WIDGET_ARTIFACT] Starting - widget: {widget_id}, user: {user_id}")
        
        # Get artifact specifications from widget config
        # ✅ FIX: Check for camelCase first (Convex format), then snake_case (backward compatibility)
        output_artifacts = widget_config.get("outputArtifacts") or widget_config.get("output_artifacts", [])
        
        if not output_artifacts:
            logger.warning(f"[WIDGET_ARTIFACT] Widget {widget_id} has no output_artifacts specified")
            logger.debug(f"[WIDGET_ARTIFACT] Widget config keys: {list(widget_config.keys())}")
            return {
                "output_id": widget_id,
                "artifacts": [],
                "project_id": project_id,
                "widget_id": widget_id,
                "warning": "Widget has no artifact specifications"
            }
        
        # Generate all artifacts
        generated_artifacts = []
        
        for artifact_spec in output_artifacts:
            artifact_type = artifact_spec["type"]
            artifact_description = artifact_spec.get("description", "")
            
            logger.info(f"[WIDGET_ARTIFACT] Generating artifact: {artifact_type}")
            
            # Check for existing artifact of this type for this project (collaboration)
            existing_artifact = await _check_existing_artifact(
                project_id=project_id,
                user_id=user_id,
                artifact_type=artifact_type
            )
            
            # Generate artifact using Pydantic-native execution
            artifact_result = await _generate_artifact(
                widget_config=widget_config,
                user_id=user_id,
                project_id=project_id,
                artifact_type=artifact_type,
                artifact_description=artifact_description,
                execution_prompt=execution_prompt
            )
            
            # Mark for collaboration if artifact already exists
            if existing_artifact:
                artifact_result["collaboration_mode"] = "update"
                artifact_result["existing_artifact_id"] = existing_artifact.get("_id")
                artifact_result["existing_contributors"] = existing_artifact.get("contributors", [])
                logger.info(
                    f"[WIDGET_ARTIFACT] Found existing {artifact_type} artifact, "
                    f"will update collaboratively"
                )
            else:
                artifact_result["collaboration_mode"] = "create"
                logger.info(f"[WIDGET_ARTIFACT] Creating new {artifact_type} artifact")
            
            generated_artifacts.append(artifact_result)
        
        logger.info(f"[WIDGET_ARTIFACT] Generated {len(generated_artifacts)} artifacts, saving to Convex...")
        
        # ✅ Save artifacts to Convex (widget_outputs table)
        from app.convex_toolkit.api.widget_artifacts_convex import create_widget_artifacts
        import uuid
        
        execution_id = str(uuid.uuid4())  # Unique execution ID for this widget run
        
        # Call Convex save
        save_response = await create_widget_artifacts(
            widget_id=widget_id,
            project_id=project_id,
            user_id=user_id,
            artifacts=generated_artifacts,
            execution_id=execution_id
        )
        
        # ✅ LAW #2: Use attributes, not .get()
        if not save_response.success:
            logger.error(
                f"[WIDGET_ARTIFACT] ❌ Failed to save artifacts: {save_response.error}"
            )
            # Don't fail entire execution if save fails - artifacts are generated
            artifact_ids = []
        else:
            artifact_ids = save_response.data or []
            logger.info(
                f"[WIDGET_ARTIFACT] ✅ Saved {len(artifact_ids)} artifacts to Convex: {artifact_ids}"
            )
        
        logger.info(f"[WIDGET_ARTIFACT] Success - widget: {widget_id}, artifacts: {len(generated_artifacts)}")
        
        return {
            "output_id": execution_id,  # Return execution ID, not widget ID
            "artifacts": generated_artifacts,
            "artifact_ids": artifact_ids,
            "project_id": project_id,
            "widget_id": widget_id
        }
        
    except Exception as e:
        logger.error(f"[WIDGET_ARTIFACT] Failed: {str(e)}", exc_info=True)
        raise


async def _generate_artifact(
    widget_config: Dict[str, Any],
    user_id: str,
    project_id: str,
    artifact_type: str,
    artifact_description: str,
    execution_prompt: Optional[str] = None
) -> Dict[str, Any]:
    """
    Generate a single artifact using Pydantic-native structured output.
    
    NO JSON PARSING. NO STRING MANIPULATION. Pure Pydantic.
    
    Args:
        widget_config: Widget configuration
        user_id: User ID
        project_id: Project ID
        artifact_type: Type of artifact to generate
        artifact_description: Description of artifact purpose
        execution_prompt: Optional custom prompt
    
    Returns:
        Artifact dict with:
            - artifact_type: Type identifier
            - artifact_schema: Schema object
            - artifact_data: Data object
            - metadata: Metadata object
    """
    
    # Get Pydantic model from registry
    ArtifactModel = ArtifactRegistry.get_model(artifact_type)
    
    # Build artifact generation prompt
    prompt = _build_artifact_prompt(
        widget_config=widget_config,
        artifact_type=artifact_type,
        artifact_description=artifact_description,
        execution_prompt=execution_prompt
    )
    
    # Create invocation with Pydantic output schema
    invocation = create_agent_invocation(
        user_id=user_id,
        invocation_config=AgentInvocationConfig(
            user_id=user_id,
            context_profile=ContextProfile(
                include_user_info=True,
                include_shards=True,
                include_project_items=True,
                manual_overrides={"project_id": project_id}
            ),
            telemetry_context={
                "widgetId": widget_config.get('_id'),
                "projectId": project_id,
                "artifactType": artifact_type
            },
            post_actions=[]  # No post actions for artifact generation
        ),
        agent_config=AgentConfig(
            agent_type="widget_artifact_generator",
            provider="google",  # MANDATE: Always Google for structured output
            model_id="gemini-2.0-flash-exp",
            output_schema=ArtifactModel,  # Pydantic model as schema
            additional_context={
                "widget_id": widget_config.get('_id'),
                "widget_title": widget_config.get("title"),
                "artifact_type": artifact_type,
                "project_id": project_id
            }
        )
    )
    
    # Execute - Google returns Pydantic model directly
    result = await invocation.execute(input=prompt)
    
    # 🔍 DEBUG: Log raw result structure
    logger.info(f"[WIDGET_ARTIFACT] Raw result type: {type(result)}")
    logger.info(f"[WIDGET_ARTIFACT] Result attributes: {dir(result)}")
    if hasattr(result, 'run_output'):
        logger.info(f"[WIDGET_ARTIFACT] run_output type: {type(result.run_output)}")
        logger.info(f"[WIDGET_ARTIFACT] run_output attributes: {dir(result.run_output)}")
        if hasattr(result.run_output, 'content'):
            logger.info(f"[WIDGET_ARTIFACT] content type: {type(result.run_output.content)}")
    
    # Extract Pydantic model from result
    artifact_model = result.run_output.content if hasattr(result.run_output, 'content') else result.run_output
    
    # 🔍 DEBUG: Log extracted model
    logger.info(f"[WIDGET_ARTIFACT] Extracted model type: {type(artifact_model)}")
    logger.info(f"[WIDGET_ARTIFACT] Is BaseModel: {isinstance(artifact_model, BaseModel)}")
    
    if not isinstance(artifact_model, BaseModel):
        logger.error(f"[WIDGET_ARTIFACT] Expected Pydantic model, got {type(artifact_model)}")
        logger.error(f"[WIDGET_ARTIFACT] Raw artifact_model value: {artifact_model}")
        raise ValueError(f"Invalid artifact output type: {type(artifact_model)}")
    
    # 🔍 DEBUG: Log raw Pydantic model before dict conversion
    logger.info(f"[WIDGET_ARTIFACT] Pydantic model fields: {artifact_model.model_fields.keys() if hasattr(artifact_model, 'model_fields') else 'N/A'}")
    try:
        raw_dict = artifact_model.model_dump(by_alias=True)
        logger.info(f"[WIDGET_ARTIFACT] ✅ RAW ARTIFACT DICT (by_alias=True): {raw_dict}")
        logger.info(f"[WIDGET_ARTIFACT] Schema keys: {raw_dict.get('schema', {}).keys() if isinstance(raw_dict.get('schema'), dict) else 'N/A'}")
        logger.info(f"[WIDGET_ARTIFACT] Data type: {type(raw_dict.get('data'))}, Data value: {raw_dict.get('data')}")
        logger.info(f"[WIDGET_ARTIFACT] Metadata keys: {raw_dict.get('metadata', {}).keys() if isinstance(raw_dict.get('metadata'), dict) else 'N/A'}")
    except Exception as dump_error:
        logger.error(f"[WIDGET_ARTIFACT] Failed to dump model: {dump_error}", exc_info=True)
        raise
    
    # Convert to dict for Convex storage
    artifact_dict = artifact_model.model_dump(by_alias=True)
    
    # 🔍 DEBUG: Log final artifact structure
    logger.info(f"[WIDGET_ARTIFACT] Final artifact structure:")
    logger.info(f"  - artifact_type: {artifact_type}")
    logger.info(f"  - artifact_schema: {artifact_dict.get('schema', {})}")
    logger.info(f"  - artifact_data: {artifact_dict.get('data', {})}")
    logger.info(f"  - metadata: {artifact_dict.get('metadata', {})}")
    
    return {
        "artifact_type": artifact_type,
        "artifact_schema": artifact_dict.get("schema", {}),
        "artifact_data": artifact_dict.get("data", {}),
        "metadata": artifact_dict.get("metadata", {})
    }


async def _check_existing_artifact(
    project_id: str,
    user_id: str,
    artifact_type: str
) -> Optional[Dict[str, Any]]:
    """
    Check if an artifact of this type already exists for this project.
    
    Enables multi-widget collaboration on shared artifacts.
    
    Args:
        project_id: Project ID (assignment in UI)
        user_id: User ID
        artifact_type: Type of artifact to check
    
    Returns:
        Existing artifact dict if found, None otherwise
    """
    try:
        from app.convex_toolkit.api.widget_artifacts_convex import find_artifact_by_project_and_type
        
        logger.debug(
            f"[WIDGET_ARTIFACT] Checking for existing {artifact_type} "
            f"artifact in project {project_id}"
        )
        
        result = await find_artifact_by_project_and_type(
            project_id=project_id,
            artifact_type=artifact_type,
            user_id=user_id
        )
        
        if result.success and result.data:
            logger.info(
                f"[WIDGET_ARTIFACT] Found existing {artifact_type} artifact "
                f"in project {project_id}: {result.data.get('_id')}"
            )
            return result.data
        else:
            logger.debug(
                f"[WIDGET_ARTIFACT] No existing {artifact_type} artifact found "
                f"in project {project_id}"
            )
            return None
        
    except Exception as e:
        logger.warning(
            f"[WIDGET_ARTIFACT] Failed to check existing artifacts: {e}",
            exc_info=True
        )
        return None


def _build_artifact_prompt(
    widget_config: Dict[str, Any],
    artifact_type: str,
    artifact_description: str,
    execution_prompt: Optional[str] = None
) -> str:
    """
    Build prompt for artifact generation.
    
    Combines:
    - Dedicated artifact type prompt (from prompts/artifacts/{type}.txt)
    - Widget context (title, description, type)
    - Artifact purpose from widget config
    - Optional custom execution prompt
    
    Args:
        widget_config: Widget configuration
        artifact_type: Type of artifact
        artifact_description: Purpose description from widget
        execution_prompt: Optional custom prompt
    
    Returns:
        Complete prompt string
    """
    
    # Load artifact-specific prompt
    try:
        artifact_base_prompt = load_prompt(f"artifacts/{artifact_type}")
    except Exception as e:
        logger.warning(f"[WIDGET_ARTIFACT] Could not load artifact prompt for {artifact_type}: {e}")
        artifact_base_prompt = f"Generate a {artifact_type} artifact."
    
    # Extract widget info
    title = widget_config.get("title", "Untitled Widget")
    widget_description = widget_config.get("description", "No description")
    widget_type = widget_config.get("widget_type", "default")
    
    # Build complete prompt
    complete_prompt = f"""Generate a {artifact_type} artifact for this widget:

Widget: {title} ({widget_type})
Widget Description: {widget_description}
Artifact Purpose: {artifact_description}

{execution_prompt or "Use enriched context to create personalized, actionable content."}

{artifact_base_prompt}
"""
    
    return complete_prompt

