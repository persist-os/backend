"""
Artifact First Generator

Proactively generates artifact templates during project creation.
Artifacts are created as empty templates with data_model schemas but minimal/empty data.
Widgets will UPDATE these artifacts during execution (collaborative editing).

LAW VI: This is the new Gold Standard for artifact generation.
Artifacts are generated upfront, not reactively during widget execution.
"""

import json
import logging
from typing import List, Dict, Any, Optional
from app.models.artifacts import ArtifactGenerationConfig, ArtifactGenerationItem, ArtifactCreate, ArtifactMetadataCreate
from app.agents.agent_factory import run_agent
from app.models.agent_invocation_models import ContextProfile
from app.services.unified_artifact_service import get_unified_artifact_service

logger = logging.getLogger(__name__)


async def generate_project_artifacts(
    project_fingerprint: Dict[str, Any],
    project_id: str,
    user_id: str,
    project_name: Optional[str] = None,
    project_description: Optional[str] = None
) -> List[str]:
    """
    Generate artifact templates during project creation.
    
    Artifacts are EMPTY templates (no data, just schema).
    Widgets will UPDATE these artifacts during execution.
    
    Args:
        project_fingerprint: Project fingerprint with 30+ dimensions
        project_id: Project ID
        user_id: User ID
        project_name: Optional project name
        project_description: Optional project description
    
    Returns:
        List of artifact IDs created
    """
    try:
        logger.info(
            f"[ARTIFACT_FIRST] Generating artifact templates for project {project_id}"
        )
        
        # Use LLM to determine what artifacts are needed based on project fingerprint
        # This follows the same pattern as artifact_generator.py but for upfront generation
        result = await run_agent(
            user_id=user_id,
            input="",  # Prompt composed from Convex blocks
            agent_type="artifact_first_generator",  # New agent type for upfront generation
            provider="google",  # Gemini is better at structured output
            model_id="gemini-2.0-flash-exp",
            project_id=project_id,
            operation="artifact_first_generation",
            template_context={
                "project_name": project_name or "Project",
                "project_description": project_description or "",
                "fingerprint": json.dumps(project_fingerprint, indent=2) if project_fingerprint else "{}",
            },
            context_profile=ContextProfile(
                include_user_info=True,
                include_shards=False,  # No shards during project creation
                include_project_items=False,  # No project items yet
                include_a2a_notes=False,  # No notes yet
                manual_overrides={
                    "project_id": project_id,
                    "content_types": [],
                    "vector_search_limit": 0
                }
            ),
            output_schema=ArtifactGenerationConfig
        )
        
        # Extract structured output
        generation_config = result.output_data
        
        if not generation_config or not generation_config.artifacts:
            logger.warning("[ARTIFACT_FIRST] No artifacts generated, using defaults")
            # Fallback: Create default artifacts
            generation_config = ArtifactGenerationConfig(
                artifacts=[
                    ArtifactGenerationItem(
                        type="structured_list",
                        data_model={"layout": "table", "fields": []},
                        data=[]
                    ),
                    ArtifactGenerationItem(
                        type="report",
                        data_model={"layout": "markdown"},
                        data={"markdown": ""}
                    )
                ]
            )
        
        # Convert to ArtifactCreate models
        artifact_creates = []
        for artifact_item in generation_config.artifacts:
            artifact_create = ArtifactCreate(
                type=artifact_item.type,
                data_model=artifact_item.data_model,
                data=artifact_item.data,  # Empty/minimal data for templates
                tags=artifact_item.tags,
                metadata=ArtifactMetadataCreate(
                    last_updated_by="system",
                    edit_source="system"  # System-generated templates
                ),
                project_id=project_id,
                widget_id=None,  # No widget during project creation
                user_id=user_id
            )
            artifact_creates.append(artifact_create)
        
        # Create artifacts in batch using unified service
        unified_service = get_unified_artifact_service()
        create_response = await unified_service.create_artifacts_batch(
            artifacts=artifact_creates,
            edit_source="system"
        )
        
        if create_response.get("success") and create_response.get("artifact_ids"):
            artifact_ids = create_response["artifact_ids"]
            logger.info(
                f"[ARTIFACT_FIRST] ✅ Created {len(artifact_ids)} artifact templates: {artifact_ids}"
            )
            return artifact_ids
        else:
            logger.error(
                f"[ARTIFACT_FIRST] ❌ Failed to create artifacts: {create_response.get('error')}"
            )
            return []
        
    except Exception as e:
        logger.error(f"[ARTIFACT_FIRST] Error generating artifacts: {e}", exc_info=True)
        return []


async def generate_artifact_templates_from_fingerprint(
    project_fingerprint: Dict[str, Any],
    project_id: str,
    user_id: str,
    project_name: Optional[str] = None
) -> List[ArtifactCreate]:
    """
    Generate artifact templates from project fingerprint.
    
    Helper function that returns ArtifactCreate models (not created in Convex).
    Useful for testing or when you want to create artifacts separately.
    
    Args:
        project_fingerprint: Project fingerprint
        project_id: Project ID
        user_id: User ID
        project_name: Optional project name
    
    Returns:
        List of ArtifactCreate models (not yet created in Convex)
    """
    try:
        logger.info(
            f"[ARTIFACT_FIRST] Generating artifact templates from fingerprint for project {project_id}"
        )
        
        # Use LLM to determine what artifacts are needed
        result = await run_agent(
            user_id=user_id,
            input="",  # Prompt composed from Convex blocks
            agent_type="artifact_first_generator",
            provider="google",
            model_id="gemini-2.0-flash-exp",
            project_id=project_id,
            operation="artifact_first_generation",
            template_context={
                "project_name": project_name or "Project",
                "fingerprint": json.dumps(project_fingerprint, indent=2) if project_fingerprint else "{}",
            },
            context_profile=ContextProfile(
                include_user_info=True,
                include_shards=False,
                include_project_items=False,
                include_a2a_notes=False,
                manual_overrides={
                    "project_id": project_id,
                    "content_types": [],
                    "vector_search_limit": 0
                }
            ),
            output_schema=ArtifactGenerationConfig
        )
        
        # Extract structured output
        generation_config = result.output_data
        
        if not generation_config or not generation_config.artifacts:
            logger.warning("[ARTIFACT_FIRST] No artifacts generated, using defaults")
            return []
        
        # Convert to ArtifactCreate models
        artifact_creates = []
        for artifact_item in generation_config.artifacts:
            artifact_create = ArtifactCreate(
                type=artifact_item.type,
                data_model=artifact_item.data_model,
                data=artifact_item.data,  # Empty/minimal data for templates
                tags=artifact_item.tags,
                metadata=ArtifactMetadataCreate(
                    last_updated_by="system",
                    edit_source="system"
                ),
                project_id=project_id,
                widget_id=None,
                user_id=user_id
            )
            artifact_creates.append(artifact_create)
        
        logger.info(
            f"[ARTIFACT_FIRST] ✅ Generated {len(artifact_creates)} artifact templates"
        )
        return artifact_creates
        
    except Exception as e:
        logger.error(f"[ARTIFACT_FIRST] Error generating templates: {e}", exc_info=True)
        return []

