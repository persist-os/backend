"""
Project Widgets Agent Runner and Orchestration Logic.

Handles the complete widget generation workflow:
- Executes agent to generate widgets
- Saves/updates widgets in Convex  
- Returns consistent response format
"""

import logging
import traceback
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime

from agno.agent import Agent
from app.agents.agent_factory import create_agent_invocation, AgentConfig
from app.models.agent_invocation_models import AgentInvocationConfig, ContextProfile
from app.agents.shared.context_enrichment_service import context_enrichment_service
from app.agents.shared.context_formatter import ContextFormatter
from app.services.context_usage_tracker import context_usage_tracker
from app.models.project_widgets import (
    ProjectWidgetsConfig,
    ProjectWidgetsResponse,
    WidgetOutputArtifact,
    WidgetFamilyConfig,
    config_to_convex_format
)
from app.convex_toolkit.api.project_widgets_convex import create_project_widgets


logger = logging.getLogger(__name__)


class ProjectWidgetsRunner:
    """Orchestrates the complete project widgets workflow."""
    
    async def generate_and_save_widgets(
        self,
        project_fingerprint: Dict[str, Any],
        project_id: str,
        fingerprint_id: str,
        user_id: str,
        user_preferences: Optional[Dict[str, Any]] = None
    ) -> ProjectWidgetsResponse:
        """
        Complete workflow: Generate widgets using AI agent and save to Convex.
        
        Args:
            project_fingerprint: Complete project fingerprint data
            project_id: ID of the project
            fingerprint_id: ID of the fingerprint
            user_id: ID of the user
            user_preferences: Optional user preferences for customization
            
        Returns:
            ProjectWidgetsResponse with success status and widget data
        """
        try:
            logger.info(f"Starting widget generation and save for project: {project_id}")
            
            # Step 1: Generate widget families AND artifact shells using AI agent
            logger.info("Step 1: Generating widget families and artifact shells with AI agent...")
            generation_result, enrichment_result = await self._generate_widget_families(
                project_fingerprint=project_fingerprint,
                project_id=project_id,
                fingerprint_id=fingerprint_id,
                user_id=user_id,
                user_preferences=user_preferences
            )
            
            widget_families = generation_result.get("widget_families", [])
            artifact_shells = generation_result.get("artifact_shells", [])
            
            logger.info(
                f"Generated {len(widget_families)} families and {len(artifact_shells)} artifact shells"
            )
            
            # Step 2: Save widget families to Convex
            logger.info("Step 2: Saving widget families to Convex...")
            # Convert widget_families list to format expected by create_project_widgets
            widgets_save_data = {
                "project_id": project_id,
                "fingerprint_id": fingerprint_id,
                "user_id": user_id,
                "widgets": widget_families
            }
            widgets_id = await self._save_widgets_to_convex_simple(widgets_save_data)
            
            # Step 3: Save artifact shells to Convex
            if artifact_shells:
                logger.info(f"Step 3: Saving {len(artifact_shells)} artifact shells to Convex...")
                await self._save_artifact_shells(
                    artifact_shells=artifact_shells,
                    project_id=project_id,
                    user_id=user_id
                )
            
            # Step 4: Track context usage (for debugging and analytics)
            if enrichment_result and widgets_id:
                try:
                    await context_usage_tracker.track_context_usage(
                        user_id=user_id,
                        output_type="widget_generation",
                        output_id=widgets_id,
                        enrichment_result=enrichment_result,
                        engagement_score=None
                    )
                    logger.debug(f"[WidgetGeneration] Context usage tracked - widgets: {widgets_id}")
                except Exception as tracking_error:
                    logger.error(
                        f"[WidgetGeneration] Context tracking failed (non-fatal): {str(tracking_error)}",
                        exc_info=True
                    )
            
            logger.info(f"Widget family generation and save completed successfully. Widgets ID: {widgets_id}")
            return ProjectWidgetsResponse(
                success=True,
                widgets_config=None,  # Legacy field, not used in family architecture
                widgets_id=widgets_id,
                metadata={
                    "generated_at": datetime.now().isoformat(),
                    "project_id": project_id,
                    "fingerprint_id": fingerprint_id,
                    "user_id": user_id,
                    "agent_version": "2.0.0-family",
                    "widget_family_count": len(widget_families),
                    "artifact_shell_count": len(artifact_shells)
                }
            )
            
        except Exception as e:
            logger.error(f"Failed to generate and save widgets: {str(e)}")
            logger.error(traceback.format_exc())
            return ProjectWidgetsResponse(
                success=False,
                error=str(e),
                metadata={
                    "generated_at": datetime.now().isoformat(),
                    "project_id": project_id,
                    "fingerprint_id": fingerprint_id,
                    "user_id": user_id,
                    "agent_version": "1.0.0"
                }
            )
    
    async def _generate_widget_families(
            self,
            project_fingerprint: Dict[str, Any],
            project_id: str,
            fingerprint_id: str,
            user_id: str,
            user_preferences: Optional[Dict[str, Any]] = None
        ) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
        """Generate widget families AND artifact shells using the AI agent with enriched context.
        
        Returns both widget families and artifact shells from single LLM call.
        The new family-centric prompt generates both in one structured output.
        
        Returns:
            Tuple of (Dict with 'widget_families' and 'artifact_shells', enrichment_result)
        """
        # Prepare the fingerprint context
        fingerprint_context = self._prepare_widget_context(
            project_fingerprint,
            project_id,
            fingerprint_id,
            user_preferences
        )
        
        # Use the provided user_id
        logger.info(f"[WidgetGeneration] START - project: {project_id} | fingerprint: {fingerprint_id} | user: {user_id}")
        logger.info(f"[WidgetGeneration] Fingerprint context: {len(fingerprint_context)} chars")
        
        # Enrich context with user info, vector search, and shards
        try:
            logger.info(f"[WidgetGeneration] Enriching context for user {user_id}")
            enrichment_result = await context_enrichment_service.enrich_context(
                user_id=user_id,
                user_message=f"Project: {project_fingerprint.get('name', 'Unknown')} - {project_fingerprint.get('description', 'No description')}",
                use_vector_search=True,
                vector_search_limit=5,
                vector_search_threshold=0.3,
                content_types=["note", "cognitive_field", "conversation", "shard", "stardust"],
                include_user_info=True,
                project_id=project_id
            )
            
            # Format enriched context using the service's formatting
            enriched_context = ContextFormatter.format_enriched_context(
                enrichment_result,
                include_vector_context=True,
                include_shard_context=True,
                include_project_items=True
            )
            
            logger.info(
                f"[WidgetGeneration] Context enrichment complete | "
                f"user_info: {enrichment_result['enrichment_metadata']['user_info_fetched']}, "
                f"vector: {enrichment_result['enrichment_metadata']['vector_search_performed']}, "
                f"shards: {enrichment_result['enrichment_metadata']['shard_search_performed']}, "
                f"project_items: {enrichment_result['enrichment_metadata']['project_items_fetched']}, "
                f"enriched_size: {len(enriched_context)} chars"
            )
        except Exception as e:
            logger.error(f"[WidgetGeneration] Context enrichment failed: {str(e)}", exc_info=True)
            enriched_context = ""
        
        # Combine all contexts
        full_context_parts = []
        if enriched_context:
            full_context_parts.append(enriched_context)
        full_context_parts.append("=== PROJECT FINGERPRINT ===")
        full_context_parts.append(fingerprint_context)
        
        full_context = "\n\n".join(full_context_parts)
        
        logger.info(f"[WidgetGeneration] Total context size: {len(full_context)} chars")
        
        # Create agent invocation using factory (following intelligence_agent.py pattern)
        invocation = create_agent_invocation(
            user_id=user_id,
            agent_config=AgentConfig(
                agent_type="project_widgets",
                provider="google",  # Use Gemini for better JSON handling
                model_id="gemini-2.0-flash-exp",  # Fast, respects output_schema
                output_schema=WidgetFamilyConfig,  # CRITICAL: Tell agent to generate families + shells
                additional_context={
                    "project_id": project_id,
                    "fingerprint_id": fingerprint_id,
                }
            ),
            invocation_config=AgentInvocationConfig(
                user_id=user_id,
                telemetry_context={
                    "agentType": "project_widgets",
                    "projectId": project_id,
                    "fingerprintId": fingerprint_id
                }
            )
        )
        
        # Execute agent - JSON format instructions are in prompts/project_widgets/instructions.txt
        logger.info(f"[WidgetGeneration] Executing agent with output_schema={WidgetFamilyConfig.__name__}")
        result = await invocation.execute(
            input=f"Generate widget families and artifact shells for this project:\n\n{full_context}"
        )
        
        logger.info(f"[WidgetGeneration] Agent execution completed. Result type: {type(result.run_output)}")
        
        # Process and validate the result
        family_config = self._process_family_result(result.run_output)
        logger.info(
            f"[WidgetGeneration] SUCCESS - Generated {len(family_config['widget_families'])} families "
            f"and {len(family_config['artifact_shells'])} artifact shells"
        )
        
        return family_config, enrichment_result
    
    async def _save_widgets_to_convex(self, widgets_config: ProjectWidgetsConfig) -> str:
        """Save widgets configuration to Convex."""
        try:
            logger.info(f"Saving widgets to Convex for project {widgets_config.project_id}")
            
            # Convert to Convex-compatible format
            convex_data = config_to_convex_format(widgets_config)
            
            # Add timestamp
            convex_data["generated_at"] = datetime.now().isoformat()
            
            logger.info(f"Prepared Convex data with {len(widgets_config.widgets)} widgets")
            
            # Call Convex API to create/update widgets
            widgets_id = await create_project_widgets(convex_data)
            
            if not widgets_id:
                raise Exception("Convex did not return a widgets ID")
            
            logger.info(f"Successfully saved widgets to Convex with ID: {widgets_id}")
            return widgets_id
            
        except Exception as e:
            logger.error(f"Failed to save widgets to Convex: {str(e)}")
            raise Exception(f"Failed to save widgets: {str(e)}")
    
    def _prepare_widget_context(
        self,
        project_fingerprint: Dict[str, Any],
        project_id: str,
        fingerprint_id: str,
        user_preferences: Optional[Dict[str, Any]]
    ) -> str:
        """Prepare the widget generation context for the agent."""
        
        # Debug: Log the fingerprint data being processed
        logger.info(f"[WIDGET CONTEXT DEBUG] Project ID: {project_id}")
        logger.info(f"[WIDGET CONTEXT DEBUG] Fingerprint ID: {fingerprint_id}")
        logger.info(f"[WIDGET CONTEXT DEBUG] Project name length: {len(project_fingerprint.get('name', ''))} chars")
        logger.info(f"[WIDGET CONTEXT DEBUG] Project domain length: {len(project_fingerprint.get('domain', ''))} chars")
        logger.info(f"[WIDGET CONTEXT DEBUG] Project description length: {len(project_fingerprint.get('description', ''))} chars")
        
        context_parts = []
        
        # Add project information
        context_parts.append(f"PROJECT ID: {project_id}")
        context_parts.append(f"FINGERPRINT ID: {fingerprint_id}")
        context_parts.append(f"PROJECT NAME: {project_fingerprint.get('name', 'Unknown')}")
        context_parts.append(f"PROJECT DESCRIPTION: {project_fingerprint.get('description', 'No description')}")
        context_parts.append("")
        
        # Add project characteristics
        context_parts.append("PROJECT CHARACTERISTICS:")
        context_parts.append(f"- Domain: {project_fingerprint.get('domain', 'Unknown')}")
        context_parts.append(f"- Complexity Level: {project_fingerprint.get('complexity_level', 'Unknown')}")
        context_parts.append(f"- Collaboration Style: {project_fingerprint.get('collaboration_style', 'Unknown')}")
        context_parts.append(f"- Time Horizon: {project_fingerprint.get('time_horizon', 'Unknown')}")
        context_parts.append(f"- Primary Pattern: {project_fingerprint.get('primary_pattern', 'Unknown')}")
        context_parts.append("")
        
        # Add working style
        working_style = project_fingerprint.get('working_style', [])
        if working_style:
            context_parts.append("WORKING STYLE:")
            for style in working_style:
                context_parts.append(f"- {style}")
            context_parts.append("")
        
        # Add intentions
        context_parts.append("PROJECT INTENTIONS:")
        context_parts.append(f"- Core Intention: {project_fingerprint.get('core_intention', 'Not specified')}")
        context_parts.append(f"- Success Vision: {project_fingerprint.get('success_vision', 'Not specified')}")
        context_parts.append(f"- Value Creation: {project_fingerprint.get('value_creation', 'Not specified')}")
        context_parts.append("")
        
        # Add personal growth areas
        personal_growth = project_fingerprint.get('personal_growth', [])
        if personal_growth:
            context_parts.append("PERSONAL GROWTH AREAS:")
            for growth in personal_growth:
                context_parts.append(f"- {growth}")
            context_parts.append("")
        
        # Add timeline information
        context_parts.append("TIMELINE INFORMATION:")
        context_parts.append(f"- Natural Rhythm: {project_fingerprint.get('natural_rhythm', 'Unknown')}")
        context_parts.append(f"- Flexibility Preference: {project_fingerprint.get('flexibility_preference', 'Unknown')}")
        
        key_phases = project_fingerprint.get('key_phases', [])
        if key_phases:
            context_parts.append("- Key Phases:")
            for phase in key_phases:
                context_parts.append(f"  * {phase.get('name', 'Unknown')}: {phase.get('essence', 'No description')}")
        context_parts.append("")
        
        # Add deliverables
        tangible_deliverables = project_fingerprint.get('tangible_deliverables', [])
        if tangible_deliverables:
            context_parts.append("TANGIBLE DELIVERABLES:")
            for deliverable in tangible_deliverables:
                context_parts.append(f"- {deliverable}")
            context_parts.append("")
        
        intangible_benefits = project_fingerprint.get('intangible_benefits', [])
        if intangible_benefits:
            context_parts.append("INTANGIBLE BENEFITS:")
            for benefit in intangible_benefits:
                context_parts.append(f"- {benefit}")
            context_parts.append("")
        
        # Add interface preferences
        context_parts.append("INTERFACE PREFERENCES:")
        context_parts.append(f"- Cognitive Load: {project_fingerprint.get('cognitive_load_preference', 'Unknown')}")
        context_parts.append(f"- Information Density: {project_fingerprint.get('information_density', 'Unknown')}")
        context_parts.append(f"- Feedback Frequency: {project_fingerprint.get('feedback_frequency', 'Unknown')}")
        
        motivation_style = project_fingerprint.get('motivation_style', [])
        if motivation_style:
            context_parts.append("- Motivation Styles:")
            for style in motivation_style:
                context_parts.append(f"  * {style}")
        context_parts.append("")
        
        # Add constraints and dependencies
        user_constraints = project_fingerprint.get('user_constraints', [])
        if user_constraints:
            context_parts.append("USER CONSTRAINTS:")
            for constraint in user_constraints:
                context_parts.append(f"- {constraint}")
            context_parts.append("")
        
        external_dependencies = project_fingerprint.get('external_dependencies', [])
        if external_dependencies:
            context_parts.append("EXTERNAL DEPENDENCIES:")
            for dependency in external_dependencies:
                context_parts.append(f"- {dependency}")
            context_parts.append("")
        
        # Add dynamic dimensions
        dynamic_dimensions = project_fingerprint.get('dynamic_dimensions', [])
        if dynamic_dimensions:
            context_parts.append("DYNAMIC DIMENSIONS:")
            for dimension in dynamic_dimensions:
                context_parts.append(f"- {dimension.get('dimension_name', 'Unknown')}: {dimension.get('dimension_type', 'Unknown')}")
            context_parts.append("")
        
        # Add user preferences if available
        if user_preferences:
            context_parts.append("USER PREFERENCES:")
            for key, value in user_preferences.items():
                context_parts.append(f"- {key}: {value}")
            context_parts.append("")
        
        return "\n".join(context_parts)
    
    def _process_agent_result(self, run_output: Any) -> ProjectWidgetsConfig:
        """Process and validate the agent result (following layer_executor.py pattern)."""
        
        try:
            # Extract content from RunOutput (same pattern as layer_executor.py:154)
            content = run_output.content if hasattr(run_output, 'content') else run_output
            
            # Check if already parsed (Pydantic model) or needs parsing (string)
            if isinstance(content, ProjectWidgetsConfig):
                # Already parsed by Agno via output_schema
                logger.info(f"[WidgetGeneration] ✅ Got structured output directly from LLM")
                config = content
            elif isinstance(content, str):
                # Need to parse JSON string - use robust JSON repair utility
                logger.info(f"[WidgetGeneration] Parsing JSON output ({len(content)} chars)")
                
                # Try Agno's parser first (respects Pydantic validation)
                from agno.utils.string import parse_response_model_str
                config = parse_response_model_str(content, ProjectWidgetsConfig)
                
                # If Agno fails, use robust JSON repair
                if not config:
                    logger.warning(f"[WidgetGeneration] Agno parsing failed, using JSON repair utility")
                    from app.utility.json_repair import repair_and_parse_json
                    
                    parsed_dict, error = repair_and_parse_json(
                        content,
                        context="widget_generation"
                    )
                    
                    if parsed_dict:
                        # Successfully repaired and parsed - validate with Pydantic
                        config = ProjectWidgetsConfig(**parsed_dict)
                        logger.info(f"[WidgetGeneration] ✅ JSON repair successful")
                    else:
                        logger.error(f"[WidgetGeneration] JSON repair failed: {error}")
                        raise ValueError(f"Failed to parse JSON: {error}")
                    
            elif isinstance(content, dict):
                # Dict response - convert to Pydantic
                logger.info(f"[WidgetGeneration] Converting dict to ProjectWidgetsConfig")
                config = ProjectWidgetsConfig(**content)
            else:
                raise ValueError(f"Unexpected content type: {type(content)}")
            
            logger.info(f"[WidgetGeneration] ✅ Successfully parsed {len(config.widgets)} widgets")
            return config
            
        except Exception as e:
            logger.error(f"[WidgetGeneration] Failed to process agent result: {e}", exc_info=True)
            logger.error(f"[WidgetGeneration] Raw content type: {type(content)}")
            if isinstance(content, str):
                logger.error(f"[WidgetGeneration] Content length: {len(content)} chars")
                logger.error(f"[WidgetGeneration] First 1000 chars: {content[:1000]}")
                logger.error(f"[WidgetGeneration] Last 500 chars: {content[-500:]}")
            # Return minimal valid config as fallback
            return ProjectWidgetsConfig(
                project_id="unknown",
                fingerprint_id="unknown",
                user_id="unknown",
                widgets=[]
            )
    
    def _process_family_result(self, run_output: Any) -> Dict[str, Any]:
        """Process and validate widget family result (NEW for family architecture)."""
        
        try:
            # Extract content from RunOutput
            content = run_output.content if hasattr(run_output, 'content') else run_output
            
            # Check if already parsed (Pydantic model) or needs parsing (string)
            if isinstance(content, WidgetFamilyConfig):
                # Already parsed by Agno via output_schema
                logger.info(f"[WidgetGeneration] ✅ Got structured family output directly from LLM")
                # Convert Pydantic models to dicts for storage
                return {
                    "widget_families": [f.model_dump(by_alias=True) for f in content.widget_families],
                    "artifact_shells": [s.model_dump(by_alias=True) for s in content.artifact_shells]
                }
            elif isinstance(content, str):
                # Need to parse JSON string
                logger.info(f"[WidgetGeneration] Parsing family JSON output ({len(content)} chars)")
                
                # Try Agno's parser first
                from agno.utils.string import parse_response_model_str
                config = parse_response_model_str(content, WidgetFamilyConfig)
                
                if config:
                    return {
                        "widget_families": [f.model_dump(by_alias=True) for f in config.widget_families],
                        "artifact_shells": [s.model_dump(by_alias=True) for s in config.artifact_shells]
                    }
                
                # If Agno fails, use robust JSON repair
                logger.warning(f"[WidgetGeneration] Agno parsing failed, using JSON repair utility")
                from app.utility.json_repair import repair_and_parse_json
                
                parsed_dict, error = repair_and_parse_json(
                    content,
                    context="widget_family_generation"
                )
                
                if parsed_dict:
                    # Successfully repaired and parsed - validate with Pydantic
                    config = WidgetFamilyConfig(**parsed_dict)
                    logger.info(f"[WidgetGeneration] ✅ JSON repair successful")
                    return {
                        "widget_families": [f.model_dump(by_alias=True) for f in config.widget_families],
                        "artifact_shells": [s.model_dump(by_alias=True) for s in config.artifact_shells]
                    }
                else:
                    logger.error(f"[WidgetGeneration] JSON repair failed: {error}")
                    raise ValueError(f"Failed to parse JSON: {error}")
                    
            elif isinstance(content, dict):
                # Dict response - validate and convert
                logger.info(f"[WidgetGeneration] Converting dict to WidgetFamilyConfig")
                config = WidgetFamilyConfig(**content)
                return {
                    "widget_families": [f.model_dump(by_alias=True) for f in config.widget_families],
                    "artifact_shells": [s.model_dump(by_alias=True) for s in config.artifact_shells]
                }
            else:
                raise ValueError(f"Unexpected content type: {type(content)}")
            
        except Exception as e:
            logger.error(f"[WidgetGeneration] Failed to process family result: {e}", exc_info=True)
            logger.error(f"[WidgetGeneration] Raw content type: {type(content)}")
            if isinstance(content, str):
                logger.error(f"[WidgetGeneration] Content length: {len(content)} chars")
                logger.error(f"[WidgetGeneration] First 1000 chars: {content[:1000]}")
                logger.error(f"[WidgetGeneration] Last 500 chars: {content[-500:]}")
            # Return empty result as fallback
            return {
                "widget_families": [],
                "artifact_shells": []
            }
    
    async def _save_widgets_to_convex_simple(self, widgets_data: Dict[str, Any]) -> str:
        """Save widget families to Convex (simplified for family architecture)."""
        try:
            project_id = widgets_data["project_id"]
            logger.info(f"Saving widget families to Convex for project {project_id}")
            
            # Prepare payload for Convex
            payload = {
                "projectId": widgets_data["project_id"],
                "fingerprintId": widgets_data["fingerprint_id"],
                "userId": widgets_data["user_id"],
                "widgets": widgets_data["widgets"],  # Already in camelCase from model_dump(by_alias=True)
                "generated_at": datetime.now().isoformat()
            }
            
            logger.info(f"Prepared Convex data with {len(widgets_data['widgets'])} widget families")
            
            # Call Convex API to create/update widgets
            widgets_id = await create_project_widgets(payload)
            
            if not widgets_id:
                raise Exception("Convex did not return a widgets ID")
            
            logger.info(f"Successfully saved widget families to Convex with ID: {widgets_id}")
            return widgets_id
            
        except Exception as e:
            logger.error(f"Failed to save widget families to Convex: {str(e)}")
            raise Exception(f"Failed to save widget families: {str(e)}")
    
    async def _save_artifact_shells(
        self,
        artifact_shells: List[Dict[str, Any]],
        project_id: str,
        user_id: str
    ) -> None:
        """
        Save artifact shells to Convex.
        
        These are EMPTY TEMPLATES (no fake data).
        Marked with is_template=true, version=0.
        """
        from app.convex_toolkit.api.widget_artifacts_convex import save_artifact_shells
        
        try:
            logger.info(f"[WidgetGeneration] Saving {len(artifact_shells)} artifact shells")
            
            response = await save_artifact_shells(
                project_id=project_id,
                user_id=user_id,
                shells=artifact_shells
            )
            
            if response.success:
                logger.info(f"[WidgetGeneration] ✅ Saved artifact shells")
            else:
                logger.error(f"[WidgetGeneration] ❌ Failed to save shells: {response.error}")
                
        except Exception as e:
            logger.error(f"[WidgetGeneration] Error saving shells: {e}", exc_info=True)
    


# Create a global instance for easy access
project_widgets_runner = ProjectWidgetsRunner()


async def generate_and_save_project_widgets(
    project_fingerprint: Dict[str, Any],
    project_id: str,
    fingerprint_id: str,
    user_id: str,
    user_preferences: Optional[Dict[str, Any]] = None
) -> ProjectWidgetsResponse:
    """
    Convenience function to generate and save project widgets.
    
    Args:
        project_fingerprint: Complete project fingerprint data
        project_id: ID of the project
        fingerprint_id: ID of the fingerprint
        user_id: ID of the user
        user_preferences: Optional user preferences for customization
        
    Returns:
        ProjectWidgetsResponse with success status and widget data
    """
    return await project_widgets_runner.generate_and_save_widgets(
        project_fingerprint=project_fingerprint,
        project_id=project_id,
        fingerprint_id=fingerprint_id,
        user_id=user_id,
        user_preferences=user_preferences
    )
