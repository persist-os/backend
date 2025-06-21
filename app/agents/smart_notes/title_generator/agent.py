from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt
import os

class SmartNoteTitleGenerator(Agent):
    """
    Agent specialized in generating concise, meaningful titles for note content.
    Uses content analysis to create titles that capture the essence of the note.
    """
    
    def __init__(self):
        # Load prompts for the title generator
        system_prompt = load_prompt("smart_notes/title_generator/instructions")
        description = load_prompt("smart_notes/title_generator/description")
        
        # Initialize Gemini client
        client = get_gemini_flash_client()
        
        super().__init__(
            name="SmartNoteTitleGenerator",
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

    def generate_title(self, context: str, platform: str = "general") -> str:
        """
        Generate a title for the given note context.
        Args:
            context: The full context string to analyze (should include all relevant note fields)
            platform: The platform context (instagram, youtube, etc.)
        Returns:
            Generated title string
        """
        print("=== [SmartNoteTitleGenerator] generate_title called ===")
        print("Context received by agent:\n", context)
        if not context or len(context.strip()) < 10:
            return "Quick Note"
        try:
            # Format the content properly for the agent
            formatted_input = f"Platform: {platform}\nContent: {context.strip()}"
            response = self.run(formatted_input)
            title = self._extract_title(response)
            # Guarantee non-empty, non-whitespace title
            if not title or not title.strip():
                title = self._fallback_title(context)
            return title
        except Exception as e:
            print(f"Error generating title: {e}")
            return self._fallback_title(context)
    
    def _extract_title(self, response) -> str:
        # If response is a string, use it directly; if it's an object, get the text/content
        if hasattr(response, 'text'):
            title = response.text.strip()
        elif hasattr(response, 'content'):
            title = response.content.strip()
        elif isinstance(response, str):
            title = response.strip()
        else:
            title = str(response).strip()
        # Remove common prefixes/suffixes
        prefixes = ["Title:", "Suggested Title:", "**", "*"]
        suffixes = ["**", "*", "."]
        for prefix in prefixes:
            if title.startswith(prefix):
                title = title[len(prefix):].strip()
        for suffix in suffixes:
            if title.endswith(suffix):
                title = title[:-len(suffix)].strip()
        if len(title) > 60:
            title = title[:57] + "..."
        return title or "Smart Note"
    
    def _fallback_title(self, content: str) -> str:
        """Generate fallback title from content."""
        # Simple extraction of first meaningful line
        lines = [line.strip() for line in content.split('\n') if line.strip()]
        if lines:
            first_line = lines[0][:50]
            return first_line + ("..." if len(lines[0]) > 50 else "")
        return "Smart Note"

# Create agent instance
title_agent = SmartNoteTitleGenerator()
