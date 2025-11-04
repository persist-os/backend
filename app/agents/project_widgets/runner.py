"""
Project Widgets Agent Runner

Clean, maintainable orchestration for widget + artifact generation.
- Extracts helpers to separate modules
- Reduces duplication
- Uses new artifact system (artifacts_convex.py)
- Generates artifacts with proper AIGenerated models
"""

import logging
from typing import Dict, Any, Optional, Tuple, List
from datetime import datetime

from app.agents.agent_factory import run_agent
from app.models.project_widgets import ProjectWidgetsResponse, WidgetFamilyConfig
from app.models.artifacts import (
    ArtifactAIGenerated, 
    ArtifactCreate, 
    ArtifactGenerationConfig,
    ArtifactGenerationItem
)
from app.models.artifact_registry import ArtifactRegistry
from app.convex_toolkit.api.project_widgets_convex import create_project_widgets
from app.convex_toolkit.api.artifacts_convex import create_artifact
from app.agents.project_widgets.context_builder import prepare_fingerprint_context
from app.utility.json_repair import repair_and_parse_json

logger = logging.getLogger(__name__)


class ProjectWidgetsRunner:
    """Orchestrates widget family + artifact generation workflow."""
    
    async def generate_and_save_widgets(
        self,
        project_fingerprint: Dict[str, Any],
        project_id: str,
        fingerprint_id: str,
        user_id: str,
        user_preferences: Optional[Dict[str, Any]] = None
    ) -> ProjectWidgetsResponse:
        """
        Complete workflow: Generate widgets + artifacts, save to Convex.
        
        Returns:
            ProjectWidgetsResponse with success status and metadata
        """
        try:
            logger.info(f"[WidgetGen] START - project: {project_id}, user: {user_id}")
            
            # Step 1: Generate widget families from project fingerprint only
            widget_families = await self._generate_widget_families(
                project_fingerprint=project_fingerprint,
                project_id=project_id,
                fingerprint_id=fingerprint_id,
                user_id=user_id,
                user_preferences=user_preferences
            )
            
            # Step 2: Generate artifact shells from project fingerprint and widgets
            artifacts = await self._generate_artifact_shells(
                project_fingerprint=project_fingerprint,
                widget_families=widget_families,
                project_id=project_id,
                user_id=user_id
            )
            
            # Step 3: Save widget families to Convex
            widgets_id = await self._save_widgets(
                widget_families=widget_families,
                project_id=project_id,
                fingerprint_id=fingerprint_id,
                user_id=user_id
            )
            
            # Step 4: Save artifacts to Convex (new artifact table)
            artifact_ids = await self._save_artifacts(
                artifacts=artifacts,
                project_id=project_id,
                user_id=user_id
            )
            
            logger.info(f"[WidgetGen] SUCCESS - {len(widget_families)} families, {len(artifacts)} artifacts")
            
            # Step 7: Trigger decision engine
            try:
                from app.services.project_decision_engine import get_decision_engine
                
                logger.info(f"[WidgetGen] Starting decision loop for project {project_id}")
                
                engine = await get_decision_engine()
                await engine.start_decision_loop(project_id, user_id)
                
                return ProjectWidgetsResponse(
                    success=True,
                    widgets_id=widgets_id,
                    metadata={
                        "generated_at": datetime.now().isoformat(),
                        "project_id": project_id,
                        "fingerprint_id": fingerprint_id,
                        "user_id": user_id,
                        "widget_family_count": len(widget_families),
                        "artifact_count": len(artifacts),
                        "artifact_ids": artifact_ids,
                        "execution_status": "decision_loop_started",
                        "auto_executed": True
                    }
                )
                
            except Exception as auto_exec_error:
                logger.error(f"[WidgetGen] Decision loop failed: {auto_exec_error}", exc_info=True)
                # Don't fail widget generation
                return ProjectWidgetsResponse(
                    success=True,
                    widgets_id=widgets_id,
                    metadata={
                        "generated_at": datetime.now().isoformat(),
                        "project_id": project_id,
                        "fingerprint_id": fingerprint_id,
                        "user_id": user_id,
                        "widget_family_count": len(widget_families),
                        "artifact_count": len(artifacts),
                        "artifact_ids": artifact_ids,
                        "execution_status": "error",
                        "auto_executed": False,
                        "auto_exec_error": str(auto_exec_error)
                    }
                )
            
        except Exception as e:
            logger.error(f"[WidgetGen] FAILED: {e}", exc_info=True)
            return ProjectWidgetsResponse(
                success=False,
                error=str(e),
                metadata={
                    "generated_at": datetime.now().isoformat(),
                    "project_id": project_id
                }
            )
    
    async def _generate_widget_families(
        self,
        project_fingerprint: Dict[str, Any],
        project_id: str,
        fingerprint_id: str,
        user_id: str,
        user_preferences: Optional[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Generate widget families using project_widgets agent - project fingerprint only."""
        try:
            # Build context from project fingerprint only
            fingerprint_context = prepare_fingerprint_context(
                project_fingerprint,
                project_id,
                fingerprint_id,
                user_preferences
            )
            
            logger.info(f"[WidgetGen] Generating families - context: {len(fingerprint_context)} chars")
            
            # Execute using unified run_agent() API with project context only
            result = await run_agent(
                user_id=user_id,
                input=f"Generate widget families for this project:\n\n{fingerprint_context}",
                agent_type="project_widgets",
                provider="google",
                model_id="gemini-2.0-flash-exp",
                output_schema=WidgetFamilyConfig
            )
            
            # Parse result
            widget_families = self._parse_widget_families(result.output_data)
            
            logger.info(f"[WidgetGen] Generated {len(widget_families)} widget families")
            return widget_families
            
        except Exception as e:
            logger.error(f"[WidgetGen] Widget family generation failed: {e}", exc_info=True)
            return []
    
    async def _generate_artifact_shells(
        self,
        project_fingerprint: Dict[str, Any],
        widget_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str
    ) -> List[ArtifactAIGenerated]:
        """Generate artifact shells using project_artifacts agent - project info only."""
        try:
            # Build context from project fingerprint and widget families only
            project_summary = f"Project: {project_fingerprint.get('name', 'Unknown')}\n"
            project_summary += f"Domain: {project_fingerprint.get('domain', 'Unknown')}\n"
            project_summary += f"Description: {project_fingerprint.get('description', '')}\n\n"
            
            families_summary = "Widget Families:\n"
            for family in widget_families[:5]:  # Limit to first 5 for context
                families_summary += f"- {family.get('title', 'Unknown')}: {family.get('description', '')}\n"
            
            full_context = f"{project_summary}\n{families_summary}"
            
            logger.info(f"[ArtifactGen] Generating artifacts - context: {len(full_context)} chars")
            
            # Execute using unified run_agent() API with project context only
            # Note: Using Gemini for artifact generation to avoid Azure content filter issues
            result = await run_agent(
                user_id=user_id,
                input=full_context,
                agent_type="project_artifacts",
                provider="google",
                model_id="gemini-2.0-flash-exp",
                output_schema=ArtifactGenerationConfig  # Wrapper model (like WidgetFamilyConfig)
            )
            
            # Parse result using helper method (follows widget generation pattern)
            artifacts_ai = self._parse_artifact_shells(result.output_data)
            
            logger.info(f"[ArtifactGen] Generated {len(artifacts_ai)} artifact shells")
            return artifacts_ai
            
        except Exception as e:
            logger.error(f"[ArtifactGen] Artifact generation failed: {e}", exc_info=True)
            return []
    
    def _parse_widget_families(self, run_output: Any) -> List[Dict[str, Any]]:
        """Parse widget families from LLM output."""
        try:
            content = run_output.content if hasattr(run_output, 'content') else run_output
            
            if isinstance(content, WidgetFamilyConfig):
                return [f.model_dump(by_alias=True) for f in content.widget_families]
            
            if isinstance(content, str):
                from agno.utils.string import parse_response_model_str
                config = parse_response_model_str(content, WidgetFamilyConfig)
                if config:
                    return [f.model_dump(by_alias=True) for f in config.widget_families]
                
                # Fallback to JSON repair
                parsed_dict, error = repair_and_parse_json(content, context="widget_families")
                if parsed_dict:
                    config = WidgetFamilyConfig(**parsed_dict)
                    return [f.model_dump(by_alias=True) for f in config.widget_families]
            
            if isinstance(content, dict):
                config = WidgetFamilyConfig(**content)
                return [f.model_dump(by_alias=True) for f in config.widget_families]
            
            logger.error(f"[WidgetGen] Unexpected content type: {type(content)}")
            return []
            
        except Exception as e:
            logger.error(f"[WidgetGen] Parse failed: {e}", exc_info=True)
            return []
    
    def _parse_artifact_shells(self, run_output: Any) -> List[ArtifactAIGenerated]:
        """Parse artifact shells from LLM output."""
        try:
            # Extract content from RunOutput wrapper
            content = run_output.content if hasattr(run_output, 'content') else run_output
            
            # If already parsed as ArtifactGenerationConfig
            if isinstance(content, ArtifactGenerationConfig):
                return self._convert_artifact_items_to_typed(content.artifacts)
            
            # If string, parse it
            if isinstance(content, str):
                from agno.utils.string import parse_response_model_str
                config = parse_response_model_str(content, ArtifactGenerationConfig)
                if config:
                    return self._convert_artifact_items_to_typed(config.artifacts)
                
                # Fallback to JSON repair
                parsed_dict, error = repair_and_parse_json(content, context="artifact_generation")
                if parsed_dict:
                    config = ArtifactGenerationConfig(**parsed_dict)
                    return self._convert_artifact_items_to_typed(config.artifacts)
            
            # If dict, validate it
            if isinstance(content, dict):
                config = ArtifactGenerationConfig(**content)
                return self._convert_artifact_items_to_typed(config.artifacts)
            
            logger.error(f"[ArtifactGen] Unexpected content type: {type(content)}")
            return []
            
        except Exception as e:
            logger.error(f"[ArtifactGen] Parse failed: {e}", exc_info=True)
            return []
    
    def _convert_artifact_items_to_typed(self, items: List[ArtifactGenerationItem]) -> List[ArtifactAIGenerated]:
        """Convert ArtifactGenerationItems to ArtifactAIGenerated models."""
        artifacts_ai: List[ArtifactAIGenerated] = []
        
        for item in items:
            try:
                # Validate artifact type
                if not ArtifactRegistry.is_registered(item.type):
                    logger.error(f"[ArtifactGen] Invalid artifact type: '{item.type}'")
                    continue
                
                # Convert to universal AI model (they're basically the same structure)
                typed_artifact = ArtifactAIGenerated(
                    type=item.type,
                    data_model=item.data_model,
                    data=item.data,
                    tags=item.tags
                )
                artifacts_ai.append(typed_artifact)
            except Exception as parse_err:
                logger.error(f"[ArtifactGen] Failed to parse artifact of type '{item.type}': {parse_err}")
                continue
        
        return artifacts_ai
    
    async def _save_widgets(
        self,
        widget_families: List[Dict[str, Any]],
        project_id: str,
        fingerprint_id: str,
        user_id: str
    ) -> str:
        """Save widget families to Convex."""
        payload = {
            "projectId": project_id,
            "fingerprintId": fingerprint_id,
            "userId": user_id,
            "widgets": widget_families,
            "generated_at": datetime.now().isoformat()
        }
        
        widgets_id = await create_project_widgets(payload)
        logger.info(f"[WidgetGen] Saved widgets: {widgets_id}")
        return widgets_id
    
    async def _save_artifacts(
        self,
        artifacts: List[ArtifactAIGenerated],
        project_id: str,
        user_id: str
    ) -> List[str]:
        """Save artifacts to Convex using new artifact table."""
        artifact_ids = []
        
        for ai_artifact in artifacts:
            try:
                # Convert AIGenerated to Create by adding backend metadata
                # Use get_create_model to get the Create class with from_ai_generated
                artifact_type = ai_artifact.type
                create_model_class = ArtifactRegistry.get_create_model(artifact_type)
                
                # Call the from_ai_generated classmethod
                artifact_create = create_model_class.from_ai_generated(
                    ai_artifact,
                    project_id=project_id,
                    user_id=user_id,
                    widget_id=None  # Project-level artifacts not linked to specific widget
                )
                
                # Save via artifacts_convex.py
                response = await create_artifact(artifact_create)
                
                if response.success:
                    artifact_ids.append(response.data)
                    logger.info(f"[ArtifactGen] Saved {artifact_type} artifact: {response.data}")
                else:
                    logger.error(f"[ArtifactGen] Failed to save {artifact_type}: {response.error}")
                    
            except Exception as e:
                logger.error(f"[ArtifactGen] Error saving artifact {ai_artifact.type}: {e}", exc_info=True)
        
        logger.info(f"[ArtifactGen] Saved {len(artifact_ids)}/{len(artifacts)} artifacts")
        return artifact_ids


# Global instance
project_widgets_runner = ProjectWidgetsRunner()


async def generate_and_save_project_widgets(
    project_fingerprint: Dict[str, Any],
    project_id: str,
    fingerprint_id: str,
    user_id: str,
    user_preferences: Optional[Dict[str, Any]] = None
) -> ProjectWidgetsResponse:
    """Convenience function to generate and save project widgets + artifacts."""
    return await project_widgets_runner.generate_and_save_widgets(
        project_fingerprint=project_fingerprint,
        project_id=project_id,
        fingerprint_id=fingerprint_id,
        user_id=user_id,
        user_preferences=user_preferences
    )

