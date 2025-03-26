"""
Agent

This agent performs advanced, detailed analytics on a user's social media analytics, providing specific, detailed insights and predictions based on the user's social media data.
"""

from agno.agent import Agent
from app.config import GROQ_API_KEY, OPENAI_API_KEY, OPENAI_API_BASE
from agno.models.azure import AzureOpenAI
from agno.models.groq import Groq
from agno.agent import Agent
from agno.tools.crawl4ai import Crawl4aiTools

from app.utility import load_prompt
from typing import List, Optional
from app.youtube_comment_toolkit import YouTubeCommentTools
from pydantic import BaseModel
from app.convex_toolkit import ConvexToolkit

from pydantic import BaseModel, Field
from typing import List, Optional

from youtube import youtube_agent

convex_toolkit = ConvexToolkit()
youtube_comment_toolkit = YouTubeCommentTools()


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


link_finder = Agent(
    name="Link Finder",
    model=AzureOpenAI(
        id="gpt-4o-mini",
        api_key=OPENAI_API_KEY
    ),
    instructions="Find the correct links to the given username's most recent 5 Youtube Videos. Do not leave Youtube. Do not find any other information. Solely focus on returning links to valid Youtube videos please.",
    description="This agent finds the correct links to the given username's most recent 5 Youtube Videos",
    response_model=videoLinks,
    parse_response=True,
    tools=[Crawl4aiTools()]
)

def create_agent(prompts, user_info, user_analytics):
    """
    Create a new agent

    Returns:
        Agent: A new agent
    """
    agent = Agent(
        name="Audience Agent",
        model=AzureOpenAI(
            id="gpt-4o",
            api_key=OPENAI_API_KEY,
            azure_endpoint=OPENAI_API_BASE
        ),
        team=[link_finder, youtube_agent],
        instructions=prompts['instructions'],
        description=prompts['description'],
        response_model=AudienceAnalysisResponse,
        parse_response=True,
        structured_outputs=True,
        debug_mode=True
    )

    return agent


def main():
    # Load prompts and create agent
    prompts = load_prompts()

    agent = create_agent(prompts, None, None)

    message = f"Do an audience demographic analysis of TinaKitten on Youtube"

    try:
        agent.run(
            message=message,
            stream=True,
        )

    except Exception as e:
        print(f"Error analyzing data: {str(e)}")


if __name__ == "__main__":
    main()
