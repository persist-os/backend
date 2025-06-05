"""Helper functions for handling persona generation and persistence."""

import logging
from typing import Dict, Any, Optional
import json
from datetime import datetime, timezone

from app.agents.onboarding.persona_agent import persona_agent
from app.models.persona_models import PersonaModel
from app.convex_toolkit.api.persona_convex import create_persona_convex

logger = logging.getLogger(__name__)

class PersonaHelper:
    """Handles persona generation, validation, and persistence."""
    
    @staticmethod
    async def generate_persona(conversation: str, user_id: str) -> Dict[str, Any]:
        """
        Generate a persona based on the conversation history and save it to Convex.
        
        Args:
            conversation: Formatted conversation history
            user_id: The user ID to associate the persona with
        Returns:
            Dictionary containing the generated persona data and Convex API response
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
            parsed_persona = PersonaHelper._parse_persona_data(persona_data)
            # Save to Convex
            convex_response = await PersonaHelper.save_persona_to_convex(user_id, parsed_persona)
            # Return both persona and convex response
            return {
                "persona": parsed_persona,
                "convex_response": convex_response
            }
            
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

    @staticmethod
    async def save_persona_to_convex(user_id: str, persona: Dict[str, Any]) -> Dict[str, Any]:
        """
        Save a persona to Convex, filling in any missing fields with placeholders or defaults.
        Args:
            user_id (str): The user ID
            persona (Dict[str, Any]): Persona data (may be incomplete)
        Returns:
            Dict[str, Any]: API response from Convex
        """
        def get_str(key):
            return str(persona.get(key, "N/A"))
        def get_list(key):
            val = persona.get(key)
            return val if isinstance(val, list) else []

        payload = {
            "user_id": user_id,
            "current_name": get_str("current_name"),
            "current_description": get_str("current_description"),
            "experience_level": get_str("experience_level"),
            "content_formats": get_list("content_formats"),
            "content_tone": get_str("content_tone"),
            "content_voice": get_str("content_voice"),
            "content_pillars": get_list("content_pillars"),
            "unique_value": get_str("unique_value"),
            "future_name": get_str("future_name"),
            "future_description": get_str("future_description"),
            "goals": get_list("goals"),
            "desired_impact": get_str("desired_impact"),
            "primary_topics": get_list("primary_topics"),
            "secondary_topics": get_list("secondary_topics"),
            "tone_descriptors": get_list("tone_descriptors"),
            "style_descriptors": get_list("style_descriptors"),
            "audience_type": get_str("audience_type"),
            "engagement_style": get_list("engagement_style"),
        }
        try:
            response = await create_persona_convex(**payload)
            logger.info(f"Saved persona to Convex for user {user_id}: {response}")
            return response
        except Exception as e:
            logger.error(f"Failed to save persona to Convex: {str(e)}", exc_info=True)
            return {"success": False, "error": str(e)}
