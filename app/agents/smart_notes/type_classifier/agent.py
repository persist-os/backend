from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt
import json
import logging

logger = logging.getLogger(__name__)

class SmartNoteTypeClassifier(Agent):
    """
    Agent specialized in classifying content creator notes into one of six types:
    idea_bank, content_script, collaboration_note, analytics_insight, 
    reflection_journal, task_checklist
    """
    
    def __init__(self):
        # Load prompts for the type classifier
        system_prompt = load_prompt("smart_notes/type_classifier/instructions")
        description = load_prompt("smart_notes/type_classifier/description")
        
        # Initialize Gemini client
        client = get_gemini_flash_client()
        
        super().__init__(
            name="SmartNoteTypeClassifier",
            model=Gemini(
                id="gemini-2.0-flash",
                vertexai=True,
                project_id=GOOGLE_PROJECT_ID,
                location=GOOGLE_LOCATION,
                client=client
            ),
            description=description,
            instructions=system_prompt,
            add_datetime_to_instructions=True,
            debug_mode=True
        )

    def classify_type(self, content: str, platform: str = "general") -> dict:
        """
        Classify the note content into one of the six types.
        
        Args:
            content: The note content to analyze
            platform: The platform context (instagram, youtube, etc.)
            
        Returns:
            Dictionary with type, confidence, and reasoning
        """
        logger.info(f"=== [SmartNoteTypeClassifier] classify_type called ===")
        logger.info(f"Content preview: {content[:100]}...")
        
        if not content or len(content.strip()) < 5:
            return {
                "type": "idea_bank",
                "confidence": 60,
                "reasoning": "Content too short for reliable classification, defaulting to idea_bank."
            }
        
        try:
            # Build context for the agent
            context = f"""
Platform: {platform}
Content: {content.strip()}

Instructions:
Classify this note content into one of the six types. Return only a JSON object with type, confidence, and reasoning.
"""
            
            # Run the agent
            response = self.run(context)
            result = self._extract_classification(response)
            
            # Validate and apply confidence threshold
            if result["confidence"] < 80:
                logger.info(f"Low confidence ({result['confidence']}%), defaulting to idea_bank")
                return {
                    "type": "idea_bank", 
                    "confidence": result["confidence"],
                    "reasoning": f"Low confidence classification. Original: {result['type']} ({result['confidence']}%). Defaulting to idea_bank."
                }
            
            logger.info(f"Classification result: {result}")
            return result
            
        except Exception as e:
            logger.error(f"Error in type classification: {e}")
            return self._fallback_classification(content)
    
    def _extract_classification(self, response) -> dict:
        """Extract classification result from agent response."""
        # Get text content from response
        if hasattr(response, 'text'):
            text = response.text.strip()
        elif hasattr(response, 'content'):
            text = response.content.strip()
        elif isinstance(response, str):
            text = response.strip()
        else:
            text = str(response).strip()
        
        # Clean up the response to extract JSON
        text = text.strip()
        if text.startswith('```json'):
            text = text[7:]
        if text.endswith('```'):
            text = text[:-3]
        text = text.strip()
        
        try:
            # Parse JSON response
            result = json.loads(text)
            
            # Validate required fields
            if not all(key in result for key in ["type", "confidence", "reasoning"]):
                raise ValueError("Missing required fields in classification result")
            
            # Validate type is one of the allowed values
            valid_types = [
                "idea_bank", "content_script", "collaboration_note", 
                "analytics_insight", "reflection_journal", "task_checklist"
            ]
            if result["type"] not in valid_types:
                raise ValueError(f"Invalid type: {result['type']}")
            
            # Ensure confidence is a number between 0-100
            confidence = int(result["confidence"])
            if confidence < 0 or confidence > 100:
                raise ValueError(f"Invalid confidence score: {confidence}")
            
            return {
                "type": result["type"],
                "confidence": confidence,
                "reasoning": str(result["reasoning"])
            }
            
        except (json.JSONDecodeError, ValueError, KeyError) as e:
            logger.warning(f"Failed to parse classification response: {e}")
            logger.warning(f"Raw response: {text}")
            raise e
    
    def _fallback_classification(self, content: str) -> dict:
        """Provide fallback classification when agent fails."""
        # Simple keyword-based fallback
        content_lower = content.lower()
        
        # Task checklist indicators
        if any(phrase in content_lower for phrase in ["need to", "must", "task", "shoot", "film", "edit", "list"]):
            return {
                "type": "task_checklist",
                "confidence": 70,
                "reasoning": "Fallback classification based on task-oriented keywords."
            }
        
        # Analytics indicators
        if any(phrase in content_lower for phrase in ["views", "engagement", "performed", "metrics", "analytics"]):
            return {
                "type": "analytics_insight",
                "confidence": 70,
                "reasoning": "Fallback classification based on analytics keywords."
            }
        
        # Collaboration indicators
        if any(phrase in content_lower for phrase in ["brand", "collab", "partner", "sponsor", "deal"]):
            return {
                "type": "collaboration_note",
                "confidence": 70,
                "reasoning": "Fallback classification based on collaboration keywords."
            }
        
        # Content script indicators
        if any(phrase in content_lower for phrase in ["script", "outline", "cta", "carousel", "intro"]):
            return {
                "type": "content_script",
                "confidence": 70,
                "reasoning": "Fallback classification based on structured content keywords."
            }
        
        # Reflection indicators
        if any(phrase in content_lower for phrase in ["i feel", "learning", "growth", "mindset", "mental health"]):
            return {
                "type": "reflection_journal",
                "confidence": 70,
                "reasoning": "Fallback classification based on reflective keywords."
            }
        
        # Default to idea_bank
        return {
            "type": "idea_bank",
            "confidence": 60,
            "reasoning": "Fallback classification - unable to determine specific type, defaulting to idea_bank."
        }

# Create agent instance
type_classifier_agent = SmartNoteTypeClassifier() 