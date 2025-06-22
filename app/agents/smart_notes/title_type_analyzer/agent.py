from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt
import json
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

class SmartNoteTitleTypeAnalyzer(Agent):
    """
    Unified agent for analyzing note content and generating both:
    - Meaningful titles (30-60 characters)
    - Content type classifications (idea_bank, content_script, etc.)
    
    Combines both operations into a single AI call for efficiency.
    """
    
    def __init__(self):
        # Load prompts for the unified analyzer
        system_prompt = load_prompt("smart_notes/title_type_analyzer/instructions")
        description = load_prompt("smart_notes/title_type_analyzer/description")
        
        # Initialize Gemini client
        client = get_gemini_flash_client()
        
        super().__init__(
            name="SmartNoteTitleTypeAnalyzer",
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

    def analyze_content(self, content: str, platform: str = "general") -> Dict[str, Any]:
        """
        Analyze note content to generate both title and type classification.
        
        Args:
            content: The note content to analyze
            platform: The platform context (e.g., 'instagram', 'youtube', 'general')
            
        Returns:
            Dictionary containing:
            - title: Generated title string
            - type: Classified note type
            - confidence: Confidence score (0-100)
            - reasoning: Explanation for the classification
        """
        logger.info("=== [SmartNoteTitleTypeAnalyzer] analyze_content called ===")
        logger.info(f"Content preview: {content[:100]}...")
        
        try:
            # Prepare the input for the agent
            prompt = f"""
Platform: {platform}
Content: {content}

Analyze this content and provide both a title and type classification as specified in your instructions.
"""
            
            # Run the agent
            response = self.run(prompt)
            
            # Extract and validate the result
            result = self._extract_analysis(response)
            logger.info(f"Analysis result: {result}")
            
            return result
            
        except Exception as e:
            logger.error(f"Error in analyze_content: {e}")
            # Return fallback analysis
            return self._fallback_analysis(content)

    def _extract_analysis(self, response) -> Dict[str, Any]:
        """Extract analysis result from agent response."""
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
            required_fields = ["title", "type", "confidence", "reasoning"]
            if not all(key in result for key in required_fields):
                raise ValueError(f"Missing required fields in analysis result: {required_fields}")
            
            # Validate type is one of the allowed values
            valid_types = [
                "idea_bank", "content_script", "collaboration_note", 
                "analytics_insight", "reflection_journal", "task_checklist"
            ]
            if result["type"] not in valid_types:
                logger.warning(f"Invalid type: {result['type']}, defaulting to idea_bank")
                result["type"] = "idea_bank"
            
            # Ensure confidence is a number between 0-100
            try:
                confidence = int(result["confidence"])
                if confidence < 0 or confidence > 100:
                    raise ValueError(f"Invalid confidence score: {confidence}")
                result["confidence"] = confidence
            except (ValueError, TypeError):
                logger.warning("Invalid confidence score, defaulting to 60")
                result["confidence"] = 60
            
            # Clean and validate title
            title = str(result["title"]).strip()
            if not title or title.lower() in ["untitled note", "content", ""]:
                title = self._generate_fallback_title(result.get("type", "idea_bank"))
            if len(title) > 60:
                title = title[:57] + "..."
            result["title"] = title
            
            # Ensure reasoning is a string
            result["reasoning"] = str(result["reasoning"])
            
            return result
            
        except (json.JSONDecodeError, ValueError, KeyError) as e:
            logger.warning(f"Failed to parse analysis response: {e}")
            logger.warning(f"Raw response: {text}")
            raise e

    def _validate_result(self, result: Dict[str, Any]) -> bool:
        """Validate that the result has all required fields with valid values."""
        if not isinstance(result, dict):
            return False
        
        required_fields = ["title", "type", "confidence", "reasoning"]
        if not all(key in result for key in required_fields):
            return False
        
        # Validate title
        if not result["title"] or not isinstance(result["title"], str):
            return False
        
        # Validate type
        valid_types = [
            "idea_bank", "content_script", "collaboration_note", 
            "analytics_insight", "reflection_journal", "task_checklist"
        ]
        if result["type"] not in valid_types:
            return False
        
        # Validate confidence
        if not isinstance(result["confidence"], int) or not (0 <= result["confidence"] <= 100):
            return False
        
        return True

    def _fallback_analysis(self, content: str) -> Dict[str, Any]:
        """Provide fallback analysis when agent fails."""
        # Simple keyword-based fallback for type
        content_lower = content.lower()
        
        # Determine type using simple keyword matching
        note_type = "idea_bank"  # default
        
        if any(phrase in content_lower for phrase in ["need to", "must", "task", "shoot", "film", "edit", "list"]):
            note_type = "task_checklist"
        elif any(phrase in content_lower for phrase in ["views", "engagement", "performed", "metrics", "analytics"]):
            note_type = "analytics_insight"
        elif any(phrase in content_lower for phrase in ["brand", "collab", "partner", "sponsor", "deal"]):
            note_type = "collaboration_note"
        elif any(phrase in content_lower for phrase in ["script", "outline", "cta", "carousel", "intro"]):
            note_type = "content_script"
        elif any(phrase in content_lower for phrase in ["i feel", "learning", "growth", "mindset", "mental health"]):
            note_type = "reflection_journal"
        
        # Generate fallback title
        title = self._generate_fallback_title_from_content(content)
        
        return {
            "title": title,
            "type": note_type,
            "confidence": 65,
            "reasoning": "Fallback analysis using keyword-based classification due to agent parsing error."
        }

    def _generate_fallback_title_from_content(self, content: str) -> str:
        """Generate a simple fallback title from content."""
        # Take first meaningful line, clean it up
        lines = [line.strip() for line in content.split('\n') if line.strip()]
        if lines:
            first_line = lines[0]
            # Remove common prefixes
            prefixes = ["idea:", "note:", "todo:", "task:"]
            for prefix in prefixes:
                if first_line.lower().startswith(prefix):
                    first_line = first_line[len(prefix):].strip()
            
            # Truncate if too long
            if len(first_line) > 50:
                first_line = first_line[:47] + "..."
            
            # Capitalize first letter
            if first_line:
                first_line = first_line[0].upper() + first_line[1:]
                return first_line
        
        return "Smart Note"

    def _generate_fallback_title(self, note_type: str) -> str:
        """Generate a type-specific fallback title."""
        type_titles = {
            "idea_bank": "New Content Idea",
            "content_script": "Content Plan",
            "collaboration_note": "Partnership Note",
            "analytics_insight": "Performance Review",
            "reflection_journal": "Creative Reflection",
            "task_checklist": "Action Items"
        }
        return type_titles.get(note_type, "Smart Note")

# Create agent instance
title_type_analyzer = SmartNoteTitleTypeAnalyzer() 