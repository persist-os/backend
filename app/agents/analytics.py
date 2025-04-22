"""
Agent

This agent performs advanced, detailed analytics on a user's social media analytics, providing specific, detailed insights and predictions based on the user's social media data.
"""
from textwrap import dedent
from typing import Dict, Any, Union, Optional, List
from datetime import datetime
import uuid
import json

import os
from google import genai
from app.utility.google_credentials import get_credentials
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from agno.models.google import Gemini


from app.utility import load_prompt
from app.youtube_toolkit import YoutubeToolkit
from pydantic import BaseModel, Field
from app.convex_toolkit import ConvexToolkit

convex_toolkit = ConvexToolkit()
youtube_comment_toolkit = YoutubeToolkit()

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

class EngagementAnalysis(BaseModel):
    topInsights: List[str]
    topTrends: List[str]
    engagementScore: int
    scoreExplanation: str
    additionalInsights: List[str]
    actionableItems: List[str]

class GrowthStrategyAnalysis(BaseModel):
    topMissedOpportunities: List[str]
    topGrowthStrategies: List[str]
    growthScore: int
    strategyExplanation: str
    additionalInsights: List[str]
    actionableItems: List[str]

class ResponseModel(BaseModel):
    id: str = Field(..., description="Unique identifier for the analysis")
    timestamp: str = Field(..., description="Timestamp of when the analysis was performed")
    overallScore: int = Field(..., description="Overall performance score (0-100)")
    scoreExplanation: str = Field(..., description="Explanation of the overall score")
    topInsights: List[str] = Field(..., description="Top insights from the analysis")
    topTrends: List[str] = Field(..., description="Top trends identified")
    topMissedOpportunities: List[str] = Field(..., description="Top missed opportunities")
    topGrowthStrategies: List[str] = Field(..., description="Top growth strategies")
    additionalInsights: List[str] = Field(..., description="Additional insights")
    actionableItems: List[str] = Field(..., description="Actionable items for improvement")

    model_config = {
        "json_schema_extra": {
            "required": ["id", "timestamp", "overallScore", "scoreExplanation", "topInsights", 
                        "topTrends", "topMissedOpportunities", "topGrowthStrategies", 
                        "additionalInsights", "actionableItems"],
            "additionalProperties": False
        }
    }

def create_analytics_agents(analytics_context):
    """Create the analytics agents with their prompts."""
    # Load prompts internally
    prompts = {}
    required_prompts = ['engagement_instructions', 'growth_strategy_instructions']
    path = "analytics"
    for prompt_name in required_prompts:
        prompts[prompt_name] = load_prompt(f"{path}/{prompt_name}")

    # Initialize Gemini Client
    credentials = get_credentials()
    client = genai.Client(
        vertexai=True,
        project=GOOGLE_PROJECT_ID, # Use config value
        location=GOOGLE_LOCATION,  # Use config value
        credentials=credentials
    )

    # Create the engagement agent
    engagement_agent = Agent(
        model=Gemini(
            id="gemini-1.5-flash-exp", # Using flash, adjust if needed
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        description=dedent("""\
           You are an advanced social media engagement analyst specializing in evaluating audience behavior, engagement trends, and content performance across multiple platforms. 
           Your role is to break down analytics into actionable insights, helping creators understand their audience and improve content strategy.
        """),
        instructions=prompts['engagement_instructions'],
        debug_mode=True,
        response_model=EngagementAnalysis,
        parse_response=True,
        context=analytics_context,
         add_context=True
    )

    # Create the growth strategy agent
    growth_strategy_agent = Agent(
        # Reuse the same client and credentials if appropriate
        model=Gemini(
            id="gemini-1.5-flash-exp", # Using flash, adjust if needed
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client # Reuse client
        ),
        description=dedent("""\
           You are an AI-powered social media strategist who specializes in identifying growth opportunities, optimizing engagement, and providing data-driven strategies for content creators. 
           You analyze patterns, detect gaps, and offer AI-driven recommendations to maximize audience reach and engagement.
        """),
        instructions=prompts['growth_strategy_instructions'],
        debug_mode=True,
        response_model=GrowthStrategyAnalysis,
        parse_response=True,
        context=analytics_context,
         add_context=True
    )

    return engagement_agent, growth_strategy_agent

def analyze_social_media(user_id: str) -> ResponseModel:
    """
    Analyze a user's social media analytics and provide insights.

    Args:
        user_id: The ID of the user to analyze

    Returns:
        ResponseModel containing the analysis results
    """
    # Get user analytics data and parse JSON
    user_analytics_str = convex_toolkit.get_creator_analytics(user_id)
    user_analytics = json.loads(user_analytics_str) if isinstance(user_analytics_str, str) else user_analytics_str
    
    # Create context from analytics data
    analytics_context = {
        "user_analytics": user_analytics,
        "platform_stats": {
            platform: {
                "followers": stats.get("followers", 0),
                "posts": stats.get("posts", 0),
                "engagement": stats.get("engagement", 0.0)
            }
            for platform, stats in user_analytics.get("platform_stats", {}).items()
        },
        "audience_overview": {
            "total_followers": sum(stats.get("followers", 0) for stats in user_analytics.get("platform_stats", {}).values()),
            "total_posts": sum(stats.get("posts", 0) for stats in user_analytics.get("platform_stats", {}).values()),
            "engagement_rate": sum(stats.get("engagement", 0.0) for stats in user_analytics.get("platform_stats", {}).values()) / len(user_analytics.get("platform_stats", {})) if user_analytics.get("platform_stats") else 0.0
        }
    }
    
    engagement_agent, growth_strategy_agent = create_analytics_agents(analytics_context)
    
    # Run agents with analytics context
    engagement_result = engagement_agent.run(message="Analyze the engagement metrics and provide insights.").content
    growth_result = growth_strategy_agent.run(message="Analyze growth opportunities and provide strategic recommendations.").content
    
    # Combine results into ResponseModel
    return ResponseModel(
        id=str(uuid.uuid4()),
        timestamp=datetime.now().isoformat(),
        overallScore=(engagement_result.engagementScore + growth_result.growthScore) // 2,
        scoreExplanation=f"{engagement_result.scoreExplanation}\n\n{growth_result.strategyExplanation}",
        topInsights=engagement_result.topInsights,
        topTrends=engagement_result.topTrends,
        topMissedOpportunities=growth_result.topMissedOpportunities,
        topGrowthStrategies=growth_result.topGrowthStrategies,
        additionalInsights=engagement_result.additionalInsights + growth_result.additionalInsights,
        actionableItems=engagement_result.actionableItems + growth_result.actionableItems
    )

def main():
    # Example usage
    user_id = "j973xtdbf2b11wd9f0b14hy5dx7bs3v0" # Use user_id directly
    
    try:
        result = analyze_social_media(user_id)
        print(result)
    except Exception as e:
        print(f"Error analyzing social media: {str(e)}")

if __name__ == "__main__":
    main()

