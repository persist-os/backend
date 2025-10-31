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
from app.agents.project_widgets.agent import project_widgets_agent
from app.agents.agent_factory import create_agent_invocation, AgentConfig
from app.models.agent_invocation_models import AgentInvocationConfig, ContextProfile
from app.agents.shared.context_enrichment_service import context_enrichment_service
from app.agents.shared.context_formatter import ContextFormatter
from app.services.context_usage_tracker import context_usage_tracker
from app.models.project_widgets import (
    ProjectWidgetsConfig,
    ProjectWidgetsResponse,
    config_to_convex_format
)
from app.convex_toolkit.api.project_widgets_convex import create_project_widgets


logger = logging.getLogger(__name__)


class ProjectWidgetsRunner:
    """Orchestrates the complete project widgets workflow."""
    
    def __init__(self):
        self.agent = project_widgets_agent
    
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
            
            # Step 1: Generate widgets using AI agent
            logger.info("Step 1: Generating widgets with AI agent...")
            widgets_config, enrichment_result = await self._generate_widgets(
                project_fingerprint=project_fingerprint,
                project_id=project_id,
                fingerprint_id=fingerprint_id,
                user_id=user_id,
                user_preferences=user_preferences
            )
            
            # Step 2: Add user_id and ensure project/fingerprint IDs are correct
            logger.info("Step 2: Setting user_id and validating IDs...")
            widgets_config.user_id = user_id
            widgets_config.project_id = project_id  # Ensure correct project ID
            widgets_config.fingerprint_id = fingerprint_id  # Ensure correct fingerprint ID
            
            # Step 3: Save to Convex
            logger.info("Step 3: Saving widgets to Convex...")
            widgets_id = await self._save_widgets_to_convex(widgets_config)
            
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
            
            logger.info(f"Widget generation and save completed successfully. Widgets ID: {widgets_id}")
            return ProjectWidgetsResponse(
                success=True,
                widgets_config=widgets_config,
                widgets_id=widgets_id,
                metadata={
                    "generated_at": datetime.now().isoformat(),
                    "project_id": project_id,
                    "fingerprint_id": fingerprint_id,
                    "user_id": user_id,
                    "agent_version": "1.0.0",
                    "widget_count": len(widgets_config.widgets)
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
    
    async def _generate_widgets(
            self,
            project_fingerprint: Dict[str, Any],
            project_id: str,
            fingerprint_id: str,
            user_id: str,
            user_preferences: Optional[Dict[str, Any]] = None
        ) -> Tuple[ProjectWidgetsConfig, Optional[Dict[str, Any]]]:
        """Generate widgets using the AI agent with enriched context.
        
        Returns:
            Tuple of (ProjectWidgetsConfig, enrichment_result)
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
        
        # Combine fingerprint context with enriched context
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
                output_schema=ProjectWidgetsConfig,  # CRITICAL: Tell agent to generate structured output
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
        logger.info(f"[WidgetGeneration] Executing agent with output_schema={ProjectWidgetsConfig.__name__}")
        result = await invocation.execute(
            input=f"Generate personalized widgets for this project using the enriched context below:\n\n{full_context}"
        )
        
        logger.info(f"[WidgetGeneration] Agent execution completed. Result type: {type(result.run_output)}")
        
        # Process and validate the result
        widgets_config = self._process_agent_result(result.run_output)
        logger.info(f"[WidgetGeneration] SUCCESS - Generated {len(widgets_config.widgets)} widgets")
        
        return widgets_config, enrichment_result
    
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
            
            # Validate orchestration metadata
            self._validate_orchestration_metadata(config)
            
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
    
    def _validate_orchestration_metadata(self, config: ProjectWidgetsConfig) -> None:
        """Validate widget orchestration metadata for consistency."""
        if not config.widgets:
            return
        
        widget_ids = {w.widget_id for w in config.widgets}
        workflow_stages = ["gathering", "analysis", "synthesis", "tracking", "reporting"]
        
        for widget in config.widgets:
            # Validate dependency hints reference valid widgets
            if widget.dependency_hints:
                if widget.dependency_hints.should_run_after:
                    for dep_id in widget.dependency_hints.should_run_after:
                        if dep_id not in widget_ids:
                            logger.warning(
                                f"Widget '{widget.widget_id}' dependency '{dep_id}' not found in widget set"
                            )
                
                if widget.dependency_hints.should_run_before:
                    for dep_id in widget.dependency_hints.should_run_before:
                        if dep_id not in widget_ids:
                            logger.warning(
                                f"Widget '{widget.widget_id}' dependency '{dep_id}' not found in widget set"
                            )
            
            # Validate workflow stage
            if widget.workflow_stage and widget.workflow_stage not in workflow_stages:
                logger.warning(
                    f"Widget '{widget.widget_id}' has invalid workflow stage '{widget.workflow_stage}'"
                )
            
            # Log orchestration info for debugging
            if widget.workflow_stage or widget.dependency_hints:
                logger.info(
                    f"Widget '{widget.widget_id}' orchestration: "
                    f"stage={widget.workflow_stage}, "
                    f"deps_after={len(widget.dependency_hints.should_run_after or [])}, "
                    f"deps_before={len(widget.dependency_hints.should_run_before or [])}"
                )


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
