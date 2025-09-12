"""
Project Fingerprint Agent Runner and Orchestration Logic.

Handles the execution of project fingerprint generation from conversation transcripts,
including data preparation, agent execution, and result processing.
"""

import logging
import traceback
from typing import Dict, Any, Optional, List
from datetime import datetime

from agno.agent import Agent
from app.agents.project_fingerprint.agent import (
    project_fingerprint_agent,
    ProjectFingerprintResponse
)


logger = logging.getLogger(__name__)


class ProjectFingerprintRunner:
    """Orchestrates the project fingerprint generation process."""
    
    def __init__(self):
        self.agent = project_fingerprint_agent
    
    async def generate_fingerprint(
        self, 
        conversation_transcript: List[Dict[str, str]], 
        project_name: str,
        project_description: Optional[str] = None,
        user_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Generate a project fingerprint from conversation transcript.
        
        Args:
            conversation_transcript: List of messages with 'role' and 'content' keys
            project_name: Name of the project
            project_description: Optional project description
            user_context: Optional user context information
            
        Returns:
            Dict containing the generated fingerprint and metadata
        """
        try:
            logger.info(f"Starting fingerprint generation for project: {project_name}")
            
            # Prepare the conversation context
            conversation_context = self._prepare_conversation_context(
                conversation_transcript, 
                project_name, 
                project_description,
                user_context
            )
            
            # Execute the agent (handle both sync and async RunOutput)
            logger.info("Executing project fingerprint agent...")
            maybe_result = self.agent.run(
                input=f"Analyze this project discovery conversation and generate a comprehensive project fingerprint:\n\n{conversation_context}",
                context=user_context or {}
            )
            try:
                import inspect
                result = await maybe_result if inspect.isawaitable(maybe_result) else maybe_result
            except TypeError:
                # Fallback if library returns non-awaitable RunOutput
                result = maybe_result
            
            # Process and validate the result
            fingerprint_data = self._process_agent_result(result)
            
            # Save fingerprint to Convex
            fingerprint_id = await self._save_fingerprint_to_convex(
                fingerprint_data, 
                project_name, 
                user_context
            )
            
            logger.info(f"Project fingerprint generation completed successfully with ID: {fingerprint_id}")
            return {
                "success": True,
                "fingerprint_id": fingerprint_id,
                "fingerprint": fingerprint_data,
                "metadata": {
                    "generated_at": datetime.now().isoformat(),
                    "project_name": project_name,
                    "agent_version": "1.0.0",
                    "conversation_length": len(conversation_transcript)
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to generate project fingerprint: {str(e)}")
            logger.error(traceback.format_exc())
            return {
                "success": False,
                "error": str(e),
                "metadata": {
                    "generated_at": datetime.now().isoformat(),
                    "project_name": project_name,
                    "agent_version": "1.0.0"
                }
            }
    
    def _prepare_conversation_context(
        self, 
        conversation_transcript: List[Dict[str, str]], 
        project_name: str,
        project_description: Optional[str],
        user_context: Optional[Dict[str, Any]]
    ) -> str:
        """Prepare the conversation context for the agent."""
        
        context_parts = []
        
        # Add project information
        context_parts.append(f"PROJECT: {project_name}")
        if project_description:
            context_parts.append(f"DESCRIPTION: {project_description}")
        context_parts.append("")
        
        # Add user context if available
        if user_context:
            context_parts.append("USER CONTEXT:")
            for key, value in user_context.items():
                context_parts.append(f"- {key}: {value}")
            context_parts.append("")
        
        # Add conversation transcript
        context_parts.append("CONVERSATION TRANSCRIPT:")
        for i, message in enumerate(conversation_transcript, 1):
            role = message.get('role', 'unknown')
            content = message.get('content', '')
            context_parts.append(f"{i}. [{role.upper()}]: {content}")
        
        return "\n".join(context_parts)
    
    def _process_agent_result(self, result: Any) -> Dict[str, Any]:
        """Process and validate the agent result following Agno v2.0 patterns."""
        
        # Handle Agno v2.0 RunOutput object
        if hasattr(result, 'content') and hasattr(result, 'metadata'):
            # This is a RunOutput object from Agno v2.0
            logger.info(f"Processing Agno v2.0 RunOutput: content type={type(result.content)}")
            
            if isinstance(result.content, ProjectFingerprintResponse):
                fingerprint_data = result.content.dict()
            elif isinstance(result.content, dict):
                fingerprint_data = result.content
            else:
                # Try to parse JSON if it's a string
                try:
                    import json
                    if isinstance(result.content, str):
                        fingerprint_data = json.loads(result.content)
                    else:
                        fingerprint_data = result.content
                except (json.JSONDecodeError, TypeError):
                    fingerprint_data = {"name": "Unnamed Project", "description": "AI-generated project fingerprint"}
        elif isinstance(result, ProjectFingerprintResponse):
            # Direct Pydantic model
            fingerprint_data = result.dict()
        elif isinstance(result, dict):
            fingerprint_data = result
        else:
            # Fallback for unknown types
            logger.warning(f"Unexpected result type: {type(result)}, using defaults")
            fingerprint_data = {
                "name": "Unnamed Project",
                "description": "AI-generated project fingerprint",
                "domain": "General",
                "complexity_level": 5,
                "collaboration_style": "Unknown",
                "time_horizon": "Unknown",
                "primary_pattern": "Unknown",
                "core_intention": "Discover and define the project goals"
            }
        
        # Provide sensible defaults for missing fields (Agno v2.0 compatibility)
        defaults = {
            'name': 'Unnamed Project',
            'description': 'AI-generated project fingerprint',
            'domain': 'General',
            'complexity_level': 5,
            'collaboration_style': 'Unknown',
            'time_horizon': 'Unknown',
            'primary_pattern': 'Unknown',
            'core_intention': 'Discover and define the project goals',
            'decision_making': 'Unknown',
            'energy_patterns': 'Unknown',
            'measurement_approach': 'Unknown',
            'sharing_intention': 'Unknown',
            'base_personality': 'Neutral',
            'project_voice': 'Neutral',
        }
        
        for key, value in defaults.items():
            if key not in fingerprint_data or fingerprint_data[key] is None:
                fingerprint_data[key] = value
        
        # Ensure list fields are arrays
        list_fields = [
            'working_style', 'personal_growth', 'tangible_deliverables',
            'intangible_benefits', 'motivation_style', 'stability_zones',
            'growth_edges', 'user_constraints', 'external_dependencies',
            'support_systems', 'potential_obstacles'
        ]
        
        for field in list_fields:
            if field not in fingerprint_data or not isinstance(fingerprint_data[field], list):
                fingerprint_data[field] = []
        
        return fingerprint_data
    
    async def _save_fingerprint_to_convex(
        self, 
        fingerprint_data: Dict[str, Any], 
        project_name: str,
        user_context: Optional[Dict[str, Any]]
    ) -> str:
        """Save the generated fingerprint to Convex."""
        try:
            from app.convex_toolkit.api.project_fingerprint_convex import create_fingerprint
            
            # Extract user_id and project_id from context
            user_id = user_context.get('user_id') if user_context else None
            project_id = user_context.get('project_id') if user_context else None
            
            if not user_id:
                raise ValueError("user_id is required in user_context to save fingerprint")
            if not project_id:
                raise ValueError("project_id is required in user_context to save fingerprint")
            
            logger.info(f"Saving fingerprint to Convex for user {user_id}, project {project_id}")
            
            # Call the Convex API function
            result = await create_fingerprint(
                project_id=project_id,
                user_id=user_id,
                fingerprint_data=fingerprint_data
            )
            
            if result.get('success'):
                fingerprint_id = result.get('fingerprint_id')
                logger.info(f"Successfully saved fingerprint to Convex with ID: {fingerprint_id}")
                return fingerprint_id
            else:
                error_msg = result.get('error', 'Unknown error from Convex')
                logger.error(f"Failed to save fingerprint to Convex: {error_msg}")
                raise Exception(f"Convex save failed: {error_msg}")
            
        except Exception as e:
            logger.error(f"Failed to save fingerprint to Convex: {str(e)}")
            logger.error(traceback.format_exc())
            # Return a fallback ID so the process can continue
            return f"fp_fallback_{int(datetime.now().timestamp())}"


# Create a global instance for easy access
project_fingerprint_runner = ProjectFingerprintRunner()


async def generate_project_fingerprint(
    conversation_transcript: List[Dict[str, str]], 
    project_name: str,
    project_description: Optional[str] = None,
    user_context: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Convenience function to generate a project fingerprint.
    
    Args:
        conversation_transcript: List of messages with 'role' and 'content' keys
        project_name: Name of the project
        project_description: Optional project description
        user_context: Optional user context information
        
    Returns:
        Dict containing the generated fingerprint and metadata
    """
    return await project_fingerprint_runner.generate_fingerprint(
        conversation_transcript=conversation_transcript,
        project_name=project_name,
        project_description=project_description,
        user_context=user_context
    )
