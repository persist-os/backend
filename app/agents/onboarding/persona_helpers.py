"""
⚠️ DEPRECATED: PERSONA HELPERS - SCHEDULED FOR REMOVAL

This entire persona helper system has been deprecated and replaced by the crystal system.
These helpers are kept for backwards compatibility only and will be removed in a future version.

TODO: Remove this entire file after confirming no active usage
TODO: Migrate any remaining persona helpers to crystal system
TODO: Update all imports to use crystal helper functions instead

@deprecated Use crystal system helpers instead
"""

import logging
from typing import Dict, Any, Optional, List
import json
from datetime import datetime, timezone

from app.agents.onboarding.persona_agent import persona_agent
from app.models.persona_models import PersonaModel
from app.convex_toolkit.api.persona_convex import create_persona_convex

logger = logging.getLogger(__name__)

class PersonaHelper:
    """Handles persona generation, validation, and persistence."""
    
    @staticmethod
    async def generate_persona(conversation: str, user_id: str, is_update: bool = False, existing_context: Optional[str] = None) -> Dict[str, Any]:
        """
        Generate a persona based on the conversation history and save it to Convex.
        
        Args:
            conversation: Formatted conversation history
            user_id: The user ID to associate the persona with
            is_update: Whether this is updating an existing persona (injects context)
            existing_context: Pre-fetched existing persona context.
        Returns:
            Dictionary containing the generated persona data and Convex API response
        Raises:
            ValueError: If persona generation fails
        """
        try:
            logger.info(f"Generating persona for user {user_id}, is_update={is_update}")
            # If this is an update, fetch existing persona context
            enhanced_conversation = conversation
            if is_update and existing_context:
                enhanced_conversation = f"{existing_context}\n\n{conversation}"
                logger.info(f"Successfully injected existing persona context for user {user_id}")
            elif is_update:
                logger.warning(f"Update mode is on but no existing context was provided for user {user_id}")

            # Call persona agent (synchronously)
            response = persona_agent.run(enhanced_conversation)
            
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
    async def _get_existing_persona_context(user_id: str) -> Optional[str]:
        """
        Fetch existing personas for the user to provide context for updates.
        
        Args:
            user_id: The user ID to fetch personas for
        Returns:
            Formatted string with existing persona context or None
        """
        try:
            # Import here to avoid circular dependencies
            from app.convex_toolkit import ConvexToolkit
            
            logger.info(f"Fetching existing personas for user {user_id} from Convex")
            convex_toolkit = ConvexToolkit()
            
            # Fetch all existing personas for this user
            existing_personas = await convex_toolkit.query("personas.getAllPersonas", {"userId": user_id})
            logger.info(f"Found {len(existing_personas) if existing_personas else 0} existing personas for user {user_id}")
            
            if not existing_personas or len(existing_personas) == 0:
                logger.info(f"No existing personas found for user {user_id}")
                return None
            
            # Format the existing persona context
            context_parts = ["=== EXISTING PERSONA CONTEXT ==="]
            context_parts.append("The user has the following existing persona(s). Use this as context to understand their current brand and content direction when updating:")
            context_parts.append("")
            
            for i, persona in enumerate(existing_personas, 1):
                logger.info(f"Processing persona {i} with ID {persona.get('_id', 'unknown')}")
                context_parts.append(f"--- Persona {i} (Active: {persona.get('isActive', False)}) ---")
                context_parts.append(f"Name: {persona.get('current_name', 'N/A')}")
                context_parts.append(f"Description: {persona.get('current_description', 'N/A')}")
                context_parts.append(f"Experience Level: {persona.get('experience_level', 'N/A')}")
                context_parts.append(f"Content Tone: {persona.get('content_tone', 'N/A')}")
                context_parts.append(f"Content Voice: {persona.get('content_voice', 'N/A')}")
                context_parts.append(f"Primary Topics: {', '.join(persona.get('primary_topics', []))}")
                context_parts.append(f"Goals: {', '.join(persona.get('goals', []))}")
                context_parts.append(f"Unique Value: {persona.get('unique_value', 'N/A')}")
                context_parts.append("")
            
            context_parts.append("=== END EXISTING CONTEXT ===")
            context_parts.append("")
            context_parts.append("Now process the following conversation to update/refine this persona based on the user's new input:")
            context_parts.append("")
            
            result = "\n".join(context_parts)
            logger.info(f"Successfully created persona context with {len(context_parts)} lines")
            return result
            
        except Exception as e:
            logger.error(f"Error fetching existing persona context for user {user_id}: {str(e)}", exc_info=True)
            return None
    
    @staticmethod
    def _parse_persona_data(persona_data: str) -> Dict[str, Any]:
        """Parse and validate raw persona data from the agent, filling missing fields with defaults."""
        try:
            # Clean up common JSON formatting issues
            if isinstance(persona_data, str):
                persona_data = persona_data.strip()
                if persona_data.startswith('```json'):
                    persona_data = persona_data[7:]  # Remove ```json
                if persona_data.endswith('```'):
                    persona_data = persona_data[:-3]  # Remove trailing ```
                persona_data = json.loads(persona_data)

            # Fill missing or empty fields with defaults
            required_fields = {
                'current_name': '',
                'current_description': '',
                'experience_level': 'Beginner',
                'content_formats': [],
                'content_tone': '',
                'content_voice': '',
                'content_pillars': [],
                'unique_value': '',
                'future_name': '',
                'future_description': '',
                'goals': [],
                'desired_impact': '',
                'primary_topics': [],
                'secondary_topics': [],
                'tone_descriptors': [],
                'style_descriptors': [],
                'audience_type': '',
                'engagement_style': [],
            }
            autofilled = []
            for key, default in required_fields.items():
                if key not in persona_data or persona_data[key] in [None, '', [], {}]:
                    persona_data[key] = default
                    autofilled.append(key)
            if autofilled:
                logger.warning(f"Persona data missing or empty for fields: {autofilled}. Auto-filled with defaults.")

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
                "*Your Content Persona*",
                "",
                "*Content Style*:",
                f"- *Tone*: {persona.get('content_tone', 'N/A')}",
                f"- *Voice*: {persona.get('content_voice', 'N/A')}",
                f"- *Formats*: {', '.join(persona.get('content_formats', []))}",
                "",
                "*Content Focus*:",
                "*Primary Topics*:",
                "\n".join(f"  • {topic}" for topic in persona.get('primary_topics', [])),
                "",
                "*Secondary Topics*:",
                "\n".join(f"  • {topic}" for topic in persona.get('secondary_topics', [])),
                "",
                "*Future Goals*:",
                "\n".join(f"  • {goal}" for goal in persona.get('goals', [])),
                "",
                " *Unique Value*:",
                persona.get('unique_value', 'N/A'),
                "",
                " *Target Audience*:",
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
            
            # Trigger persona welcome email after successful creation
            if response.get("success"):
                try:
                    from app.routes.user_email_hooks import trigger_persona_welcome_email_sync
                    email_result = trigger_persona_welcome_email_sync(user_id, payload)
                    logger.info(f"Persona welcome email triggered for user {user_id}: {email_result}")
                except Exception as email_error:
                    logger.error(f"Failed to trigger persona welcome email for user {user_id}: {email_error}")
                    # Don't fail the persona creation if email fails
            
            return response
        except Exception as e:
            logger.error(f"Failed to save persona to Convex: {str(e)}", exc_info=True)
            return {"success": False, "error": str(e)}
