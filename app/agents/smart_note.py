"""
Agent

This agent
"""

from agno.agent import Agent
from app.config import GROQ_API_KEY, OPENAI_API_KEY
from agno.models.openai import OpenAIChat
from agno.models.groq import Groq
from agno.agent import Agent

from app.utility import load_prompt
from typing import List, Optional
from app.youtube_comment_toolkit import YouTubeCommentTools
from pydantic import BaseModel
from app.convex_toolkit import ConvexToolkit

from pydantic import BaseModel, Field
from typing import List, Optional

convex_toolkit = ConvexToolkit()
youtube_comment_toolkit = YouTubeCommentTools()

from pydantic import BaseModel
from typing import List, Optional, Dict

class NoteAnalysis(BaseModel):
    coreIdea: str
    engagementBoost: str
    recommendedFormats: List[str]
    monetizationIdeas: Optional[List[str]]
    seoKeywords: Optional[List[str]]
    optimizedNote: str

class SmartNotesResponse(BaseModel):
    status: str
    originalNote: str
    analysis: NoteAnalysis

def load_prompts():
    """Load the required prompts for the agent."""
    required_prompts = ['description', 'instructions']
    path = "smart_note"
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"{path}/{prompt_name}")
            print(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found in /app/prompts/youtube/")
            raise
    return prompts


def create_agent(prompts):
    """
    Create a new smart note agent

    Returns:
        Agent: A new agent
    """
    agent = Agent(
        name="Smart Note Agent",
        model=Groq(id="llama-3.3-70b-versatile"),
        instructions=prompts['instructions'],
        description=prompts['description'],
        response_model=SmartNotesResponse,
        parse_response=True,
        structured_outputs=True,
        debug_mode=True
    )

    return agent


def main():
    # Load prompts and create agent
    prompts = load_prompts()
    # user_info = convex_toolkit.get_creator_by_id("j973xtdbf2b11wd9f0b14hy5dx7bs3v0")
    # user_analytics = convex_toolkit.get_creator_analytics("j973xtdbf2b11wd9f0b14hy5dx7bs3v0")
    agent = create_agent(prompts)
    sample_note = "Just saw a post about how Gen Z is bringing back digital cameras. Thinking of making a video on why nostalgia marketing works so well—like how brands keep re-releasing old products (flip phones, wired headphones, vintage fashion) and why people love it. Might include examples like how Polaroid made a comeback or why brands like Nokia and Motorola are reintroducing ‘retro’ tech. I feel like there's a deeper psychological angle to explore—are people just craving simplicity, or is there something about our current era that makes nostalgia so powerful? Could also tie it into social media trends, like how ‘low-quality’ aesthetics are trending. Need a good hook for this, though—maybe something about why Gen Z is obsessed with the past?"

    message = f"{sample_note}"

    try:
        agent.run(
            message=message,
            stream=True,
        )

    except Exception as e:
        print(f"Error analyzing video: {str(e)}")


if __name__ == "__main__":
    main()
