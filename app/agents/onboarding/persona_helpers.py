"""Helper functions for handling persona generation and persistence."""

import logging
from typing import Dict, Any, Optional
import json
from datetime import datetime, timezone

from app.agents.onboarding.persona_agent import persona_agent
from app.convex_toolkit.api.users import save_persona
from app.models.persona_models import PersonaModel

logger = logging.getLogger(__name__)

class PersonaHelper:
    """Handles persona generation, validation, and persistence."""
    
    @staticmethod
    async def generate_persona(conversation: str) -> Dict[str, Any]:
        """
        Generate a persona based on the conversation history.
        
        Args:
            conversation: Formatted conversation history
            
        Returns:
            Dictionary containing the generated persona data
            
        Raises:
            ValueError: If persona generation fails
        """
        try:
            # Call persona agent (synchronously)
            response = persona_agent.run(conversation)
            
            # Handle different response types from the agent
            if hasattr(response, 'get_content_as_string'):
                persona_data = response.get_content_as_string()
            elif hasattr(response, 'content'):
                persona_data = str(response.content)
            elif hasattr(response, 'output'):
                persona_data = str(response.output)
            else:
                persona_data = str(response)
            
            # Clean and parse the persona data
            return PersonaHelper._parse_persona_data(persona_data)
            
        except Exception as e:
            logger.error(f"Error generating persona: {str(e)}", exc_info=True)
            raise ValueError(f"Failed to generate persona: {str(e)}")
    
    @staticmethod
    def _parse_persona_data(persona_data: str) -> Dict[str, Any]:
        """Parse and validate raw persona data from the agent."""
        try:
            # Clean up common JSON formatting issues
            if isinstance(persona_data, str):
                persona_data = persona_data.strip()
                if persona_data.startswith('```json'):
                    persona_data = persona_data[7:]  # Remove ```json
                if persona_data.endswith('```'):
                    persona_data = persona_data[:-3]  # Remove trailing ```
                persona_data = json.loads(persona_data)
            
            # Validate against our PersonaModel
            persona = PersonaModel(**persona_data)
            return persona.dict()
            
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in persona data: {persona_data}")
            raise ValueError("Invalid persona data format")
        except Exception as e:
            logger.error(f"Error parsing persona data: {str(e)}")
            raise ValueError(f"Invalid persona data: {str(e)}")
    
    @staticmethod
    async def save_persona(user_id: str, persona_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Save persona data to Convex.
        
        Args:
            user_id: ID of the user the persona belongs to
            persona_data: The persona data to save
            
        Returns:
            Result of the save operation
        """
        logger.info(f"[Persona Save] Starting to save persona for user {user_id}")
        try:
            result = await save_persona(user_id=user_id, persona=persona_data)
            if result and 'success' in result and result['success']:
                logger.info(f"[Persona Save] Successfully saved persona for user {user_id}")
            else:
                error_msg = result.get('message', 'Unknown error') if result else 'No response from server'
                logger.error(f"[Persona Save] Failed to save persona: {error_msg}")
            return result
            
        except Exception as e:
            logger.error(f"[Persona Save] Error saving persona: {str(e)}", exc_info=True)
            return {"success": False, "message": str(e)}
    
    @staticmethod
    def format_persona_response(persona: Dict[str, Any]) -> Dict[str, Any]:
        """Format persona data for the frontend response."""
        return {
            "agent_response": "\n".join([
                "🎭 *Your Content Persona*",
                "",
                "✨ *Content Style*:",
                f"- *Tone*: {persona.get('content_tone', 'N/A')}",
                f"- *Voice*: {persona.get('content_voice', 'N/A')}",
                f"- *Formats*: {', '.join(persona.get('content_formats', []))}",
                "",
                "🎯 *Content Focus*:",
                "*Primary Topics*:",
                "\n".join(f"  • {topic}" for topic in persona.get('primary_topics', [])),
                "",
                "*Secondary Topics*:",
                "\n".join(f"  • {topic}" for topic in persona.get('secondary_topics', [])),
                "",
                "🚀 *Future Goals*:",
                "\n".join(f"  • {goal}" for goal in persona.get('goals', [])),
                "",
                "💡 *Unique Value*:",
                persona.get('unique_value', 'N/A'),
                "",
                "🎯 *Target Audience*:",
                persona.get('audience_type', 'N/A'),
                "",
                "You can now use this persona to guide your content creation. "
                "Let me know if you'd like to adjust anything!"
            ]),
            "status": "complete",
            "metadata": {
                "persona": persona,
                "is_persona_complete": True
            }
        }
