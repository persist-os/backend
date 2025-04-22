"""
Agent

This agent performs advanced, detailed analytics on a user's social media analytics, providing specific, detailed insights and predictions based on the user's social media data.
"""

import os
from google import genai
from app.utility.google_credentials import get_credentials
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from agno.agent import Agent
from agno.models.google import Gemini


from app.utility import load_prompt
from typing import List, Optional
from app.youtube_toolkit import YoutubeToolkit
from pydantic import BaseModel
from app.convex_toolkit import ConvexToolkit

from pydantic import BaseModel, Field
from typing import List, Optional


convex_toolkit = ConvexToolkit()
youtube_comment_toolkit = YoutubeToolkit()


from pydantic import BaseModel
from typing import List

class EngagementAnalysis(BaseModel):
    summary: str  # In-depth analysis of engagement patterns and trends
    average_engagement: str  # e.g., "85%"
    monthly_growth: str      # e.g., "+12%"
    interaction_rate: str    # e.g., "90%"

class InterestCategory(BaseModel):
    category: str
    value: int
    trend: str
    subCategories: List[str]
    brandAffinity: List[str]
    contentTypes: List[str]
    recommendations: List[str]

class ContentPreference(BaseModel):
    type: str
    percentage: int
    growth: str

class BehavioralTrait(BaseModel):
    trait: str
    value: str
    percentage: int

class PsychographicInsights(BaseModel):
    contentPreferences: List[ContentPreference]
    behavioralTraits: List[BehavioralTrait]

class AgeGroup(BaseModel):
    name: str
    value: int

class Location(BaseModel):
    name: str
    value: int

class Gender(BaseModel):
    name: str
    value: int

class Device(BaseModel):
    name: str
    value: int

class Demographics(BaseModel):
    ageGroups: List[AgeGroup]
    locations: List[Location]
    gender: List[Gender]
    devices: List[Device]

class EmailDetail(BaseModel):
    subject: str
    from_email: str
    date: str

class VideoDetail(BaseModel):
    title: str
    views: str
    engagement: str

class SourceDetails(BaseModel):
    emails: List[EmailDetail]
    videos: List[VideoDetail]

class Metrics(BaseModel):
    coreAudience: str
    engagementRate: str
    audienceMatch: str
    topRegion: str

class AudienceAnalysisResponse(BaseModel):
    engagementAnalysis: EngagementAnalysis
    audienceInterests: List[InterestCategory]
    psychographicInsights: PsychographicInsights
    demographics: Demographics
    sourceDetails: SourceDetails
    metrics: Metrics


class videoLinks(BaseModel):
    link_1: str
    link_2: str
    link_3: str
    link_4: str
    link_5: str

def load_prompts():
    """Load the required prompts for the agent."""
    required_prompts = ['description', 'instructions']
    path = "audience"
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"{path}/{prompt_name}")
            print(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found in /app/prompts/youtube/")
            raise
    return prompts


# Initialize Gemini Client (assuming it's needed for both agents)
credentials = get_credentials()
client = genai.Client(
    vertexai=True,
    project=GOOGLE_PROJECT_ID, # Use config value
    location=GOOGLE_LOCATION,  # Use config value
    credentials=credentials
)



def create_agent(prompts, user_info, user_analytics):
    """
    Create a new agent

    Returns:
        Agent: A new agent
    """
    # Note: 'youtube_agent' is referenced below but not defined in the provided snippet.
    # This might be an existing issue or incomplete code.
    agent = Agent(
        name="Audience Agent",
        model=Gemini( 
            id="gemini-2.0-flash-exp", 
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client 
        ),
        instructions=prompts['instructions'],
        description=prompts['description'],
        response_model=AudienceAnalysisResponse,
        parse_response=True,
        debug_mode=True
    )

    return agent


def main():
    # Load prompts and create agent
    prompts = load_prompts()

    agent = create_agent(prompts, None, None)

    try:
        agent.run(
            message=message,
            stream=True,
        )

    except Exception as e:
        print(f"Error analyzing data: {str(e)}")


if __name__ == "__main__":
    main()
