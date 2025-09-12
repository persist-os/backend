"""
Project Widgets Agent Runner and Orchestration Logic.

Handles the execution of widget generation based on project fingerprints,
including widget configuration, layout design, and theme selection.
"""

import logging
import traceback
from typing import Dict, Any, Optional, List
from datetime import datetime

from agno.agent import Agent
from app.agents.project_widgets.agent import (
    project_widgets_agent,
    ProjectWidgetsResponse
)


logger = logging.getLogger(__name__)


class ProjectWidgetsRunner:
    """Orchestrates the project widgets generation process."""
    
    def __init__(self):
        self.agent = project_widgets_agent
    
    async def generate_widgets(
        self, 
        project_fingerprint: Dict[str, Any],
        project_id: str,
        fingerprint_id: str,
        user_preferences: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Generate personalized widgets based on project fingerprint.
        
        Args:
            project_fingerprint: Complete project fingerprint data
            project_id: ID of the project
            fingerprint_id: ID of the fingerprint
            user_preferences: Optional user preferences for customization
            
        Returns:
            Dict containing the generated widgets and metadata
        """
        try:
            logger.info(f"Starting widget generation for project: {project_id}")
            
            # Prepare the widget generation context
            widget_context = self._prepare_widget_context(
                project_fingerprint,
                project_id,
                fingerprint_id,
                user_preferences
            )
            
            # Execute the agent
            logger.info("Executing project widgets agent...")
            logger.info(f"Agent context: project_id={project_id}, fingerprint_id={fingerprint_id}")
            logger.info(f"Widget context length: {len(widget_context)} characters")
            
            # Execute the agent (handle both sync and async RunOutput)
            logger.info("Executing project widgets agent...")
            maybe_result = self.agent.run(
                input=f"Generate personalized widgets for this project fingerprint:\n\n{widget_context}",
                context={
                    "project_id": project_id,
                    "fingerprint_id": fingerprint_id
                }
            )
            try:
                import inspect
                result = await maybe_result if inspect.isawaitable(maybe_result) else maybe_result
            except TypeError:
                # Fallback if library returns non-awaitable RunOutput
                result = maybe_result
            
            logger.info(f"Agent execution completed. Result type: {type(result)}")
            
            # Process and validate the result
            logger.info(f"Processing agent result: {type(result)}")
            widgets_data = self._process_agent_result(result)
            logger.info(f"Processed widgets data keys: {list(widgets_data.keys()) if isinstance(widgets_data, dict) else 'Not a dict'}")
            
            logger.info("Project widgets generation completed successfully")
            return {
                "success": True,
                "widgets": widgets_data,
                "metadata": {
                    "generated_at": datetime.now().isoformat(),
                    "project_id": project_id,
                    "fingerprint_id": fingerprint_id,
                    "agent_version": "1.0.0",
                    "widget_count": len(widgets_data.get("widgets", []))
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to generate project widgets: {str(e)}")
            logger.error(traceback.format_exc())
            return {
                "success": False,
                "error": str(e),
                "metadata": {
                    "generated_at": datetime.now().isoformat(),
                    "project_id": project_id,
                    "fingerprint_id": fingerprint_id,
                    "agent_version": "1.0.0"
                }
            }
    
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
        logger.info(f"[WIDGET CONTEXT DEBUG] Project name: {project_fingerprint.get('name', 'Unknown')}")
        logger.info(f"[WIDGET CONTEXT DEBUG] Project domain: {project_fingerprint.get('domain', 'Unknown')}")
        logger.info(f"[WIDGET CONTEXT DEBUG] Project description: {project_fingerprint.get('description', 'No description')}")
        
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
    
    def _process_agent_result(self, result: Any) -> Dict[str, Any]:
        """Process and validate the agent result following Agno v2.0 patterns."""
        
        # Handle Agno v2.0 RunOutput object
        if hasattr(result, 'content') and hasattr(result, 'metadata'):
            # This is a RunOutput object from Agno v2.0
            logger.info(f"Processing Agno v2.0 RunOutput: content type={type(result.content)}")
            
            if isinstance(result.content, ProjectWidgetsResponse):
                widgets_data = result.content.dict()
            elif isinstance(result.content, dict):
                widgets_data = result.content
            else:
                # Try to parse JSON if it's a string
                try:
                    import json
                    if isinstance(result.content, str):
                        widgets_data = json.loads(result.content)
                    else:
                        widgets_data = result.content
                except (json.JSONDecodeError, TypeError):
                    widgets_data = {"project_id": "unknown", "fingerprint_id": "unknown", "categories": [], "widgets": []}
        elif isinstance(result, ProjectWidgetsResponse):
            # Direct Pydantic model
            widgets_data = result.dict()
        elif isinstance(result, dict):
            widgets_data = result
        else:
            # Fallback for unknown types
            logger.warning(f"Unexpected result type: {type(result)}, using defaults")
            widgets_data = {
                "project_id": "unknown",
                "fingerprint_id": "unknown",
                "categories": [],
                "widgets": [],
                "layout_type": "grid",
                "global_theme": "clean"
            }
        
        # Ensure categories are properly formatted as dicts for Convex
        if 'categories' in widgets_data and widgets_data['categories']:
            formatted_categories = []
            for category in widgets_data['categories']:
                if isinstance(category, dict):
                    formatted_categories.append(category)
                else:
                    # Convert Pydantic model to dict
                    formatted_categories.append(category.dict())
            widgets_data['categories'] = formatted_categories
        
        # Validate required fields
        required_fields = [
            'project_id', 'fingerprint_id', 'categories', 'widgets', 'layout_type', 'global_theme'
        ]
        
        for field in required_fields:
            if field not in widgets_data:
                raise ValueError(f"Missing required field: {field}")
        
        # Ensure widgets list is properly formatted
        if 'widgets' in widgets_data and not isinstance(widgets_data['widgets'], list):
            widgets_data['widgets'] = []
        
        # Validate each widget
        for widget in widgets_data.get('widgets', []):
            if not isinstance(widget, dict):
                continue
            
            # Ensure required widget fields
            widget_required_fields = [
                'widget_id', 'widget_type', 'title', 'description', 'category', 'priority', 'size', 'theme'
            ]
            
            for field in widget_required_fields:
                if field not in widget:
                    raise ValueError(f"Missing required widget field: {field}")
        
        return widgets_data


# Create a global instance for easy access
project_widgets_runner = ProjectWidgetsRunner()


async def generate_project_widgets(
    project_fingerprint: Dict[str, Any],
    project_id: str,
    fingerprint_id: str,
    user_preferences: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Convenience function to generate project widgets.
    
    Args:
        project_fingerprint: Complete project fingerprint data
        project_id: ID of the project
        fingerprint_id: ID of the fingerprint
        user_preferences: Optional user preferences for customization
        
    Returns:
        Dict containing the generated widgets and metadata
    """
    return await project_widgets_runner.generate_widgets(
        project_fingerprint=project_fingerprint,
        project_id=project_id,
        fingerprint_id=fingerprint_id,
        user_preferences=user_preferences
    )
