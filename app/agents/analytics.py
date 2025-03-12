"""
Agent

This agent performs advanced, detailed analytics on a user's social media analytics, providing specific, detailed insights and predictions based on the user's social media data.
"""
from textwrap import dedent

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

from typing import Dict

class PlatformStats(BaseModel):
    followers: int
    posts: int
    engagement: float

class AudienceOverview(BaseModel):
    totalFollowers: int
    totalPosts: int
    engagementRate: float
    platformBreakdown: Dict[str, PlatformStats]

class TrendAnalysis(BaseModel):
    peakEngagementTimes: str
    highPerformingContent: str
    contentDropOff: str

class MissedOpportunities(BaseModel):
    underutilizedPlatforms: str
    audienceSegmentsIgnored: str
    competitorAdvantages: str

class GrowthStrategies(BaseModel):
    platformPrioritization: str
    idealPostingSchedule: str
    contentOptimization: str

class ResponseModel(BaseModel):
    id: str
    timestamp: str
    overallScore: int
    scoreExplanation: str
    topInsights: List[str]
    topTrends:  List[str]
    topMissedOpportunities:  List[str]
    topGrowthStrategies:  List[str]
    additionalInsights: List[str]
    actionableItems: List[str]


def load_prompts():
    """Load the required prompts for the agent."""
    required_prompts = ['engagement_instructions', 'growth_strategy_instructions', 'orchestrator_instructions']
    path = "analytics"
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"{path}/{prompt_name}")
            print(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found in /app/prompts/youtube/")
            raise
    return prompts


prompts = load_prompts()

engagement_agent = Agent(
    model=OpenAIChat(id="gpt-4o"),
    description=dedent("""\
       You are an advanced social media engagement analyst specializing in evaluating audience behavior, engagement trends, and content performance across multiple platforms. 
       Your role is to break down analytics into actionable insights, helping creators understand their audience and improve content strategy.
    """),
    instructions=prompts['engagement_instructions'],
    debug_mode=True
)

growth_strategy_agent = Agent(
    model=OpenAIChat(id="gpt-4o"),
    description=dedent("""\
       You are an AI-powered social media strategist who specializes in identifying growth opportunities, optimizing engagement, and providing data-driven strategies for content creators. 
       You analyze patterns, detect gaps, and offer AI-driven recommendations to maximize audience reach and engagement.
    """),
    instructions=prompts['growth_strategy_instructions'],
    debug_mode = True
)

orchestrator_agent = Agent(
    model=OpenAIChat(id="gpt-4o"),
    reasoning=True,
    name="Social Media Analytics Orchestrator",
    team=[engagement_agent, growth_strategy_agent],
    description="You are the senior lead of a social media analytics team, with two team members specializing in engagement analysis and growth strategy. Your role is to oversee their work, provide guidance, and ensure the team delivers comprehensive insights to content creators.",
    debug_mode=True,
    instructions=prompts['orchestrator_instructions'],
    response_model=ResponseModel,
    parse_response=True
)


def main():
    user_analytics = convex_toolkit.get_creator_analytics("j973xtdbf2b11wd9f0b14hy5dx7bs3v0")

    input = f"Analyze the creator's social media analytics: {user_analytics}"

    orchestrator_agent.run(
        message=input
    )


if __name__ == "__main__":
    main()

