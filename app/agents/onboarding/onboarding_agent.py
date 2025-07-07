""" Production Onboarding Agent - Structured conversation flow with Gemini 2.0 Flash """

import re
import logging
from typing import List, Dict, Optional, Any
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts

logger = logging.getLogger(__name__)

# Load the actual prompt files
prompts = load_prompts(type="onboarding")
INSTRUCTIONS = prompts["instructions"]
DESCRIPTION = prompts["description"]

def clean_response(response: str) -> str:
    """Clean the response from Gemini to remove role prefixes."""
    if not response:
        return ""
    
    # Clean the response
    response = response.strip()
    
    # Remove any role prefixes like "Agent:" or "Assistant:"
    response = re.sub(r'^(Agent|Assistant|AI):\s*', '', response, flags=re.IGNORECASE)
    
    return response

def build_structured_prompt(messages: List[Dict[str, str]]) -> str:
    """Build a structured prompt using User:/Agent: format with actual prompt files."""
    prompt_parts = [DESCRIPTION, "", INSTRUCTIONS, ""]
    
    # Add conversation history with role prefixes
    for msg in messages:
        role = "User" if msg["role"] == "user" else "Agent"
        content = msg["content"]
        prompt_parts.append(f"{role}: {content}")
    
    # Add final Agent: prefix to trigger response
    prompt_parts.append("Agent:")
    
    return "\n".join(prompt_parts)


def generate_onboarding_response(messages: List[Dict[str, str]]) -> str:
    """Generate a structured onboarding response using Gemini Flash."""
    try:
        # Check if user wants to write persona (ONLY for write command)
        if messages and "hey content write my persona" in messages[-1]["content"].lower():
            return "Got it. Generating your persona now. You can also update it later by saying: hey content update persona."
        
        # Filter out trigger commands from the conversation before sending to AI
        filtered_messages = []
        for msg in messages:
            # Skip the initial trigger commands, but keep everything else
            if msg["role"] == "user" and msg["content"].lower().strip() in ["hey content persona", "hey content update persona"]:
                continue
            filtered_messages.append(msg)
        
        # If filtered messages is empty (just the trigger), start fresh with no conversation history
        if not filtered_messages:
            # This is the start of onboarding - let AI ask the first question naturally
            prompt_parts = [DESCRIPTION, "", INSTRUCTIONS, "", "Agent:"]
            prompt = "\n".join(prompt_parts)
        else:
            # Build structured prompt with User:/Agent: formatting (using filtered messages)
            prompt = build_structured_prompt(filtered_messages)
        
        # Get Gemini client and create agent
        client = get_gemini_flash_client()
        agent = Agent(
            name="Onboarding Agent",
            model=Gemini(
                id="gemini-2.0-flash",
                vertexai=True,
                project_id=GOOGLE_PROJECT_ID,
                location=GOOGLE_LOCATION,
                client=client
            ),
            add_datetime_to_instructions=False,
            debug_mode=False
        )
        
        # Generate response
        response = agent.run(prompt)
        
        # Extract content
        if hasattr(response, 'get_content_as_string'):
            raw_response = response.get_content_as_string()
        elif hasattr(response, 'content'):
            raw_response = str(response.content)
        else:
            raw_response = str(response)
        
        # Clean response
        cleaned_response = clean_response(raw_response)
        
        # Log raw response for debugging
        logger.info(f"Raw response: {raw_response}")
        logger.info(f"Clean response: {cleaned_response}")
        
        return cleaned_response
        
    except Exception as e:
        logger.error(f"Error generating onboarding response: {str(e)}")
        return "What would you like to tell me about your content creation journey?"

# Test function for simulation
def test_onboarding_session():
    """Test stub showing how to simulate a 3-message session."""
    messages = [
        {"role": "user", "content": "hey content persona"},
        {"role": "assistant", "content": "Great! Let's build your creator persona together. To start, how long have you been creating content?"},
        {"role": "user", "content": "About 2 years now."}
    ]
    
    response = generate_onboarding_response(messages)
    print(f"Next response: {response}")
    return response

# Legacy compatibility - maintain the same interface
class OnboardingAgent:
    def run(self, conversation_text: str) -> Any:
        """Legacy interface for backward compatibility."""
        # Parse conversation text into messages
        messages = []
        if conversation_text:
            lines = conversation_text.strip().split('\n')
            for line in lines:
                if line.strip():
                    messages.append({"role": "user", "content": line.strip()})
        
        response_text = generate_onboarding_response(messages)
        
        # Return object with get_content_as_string method
        class Response:
            def __init__(self, content):
                self.content = content
            def get_content_as_string(self):
                return self.content
        
        return Response(response_text)

# Create singleton instance
onboarding_agent = OnboardingAgent()
