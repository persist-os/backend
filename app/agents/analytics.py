"""
Agent

This agent performs advanced, detailed analytics on a user's social media analytics, providing specific, detailed insights and predictions based on the user's social media data.
"""
from textwrap import dedent
from typing import Dict, Any, Union, Optional, List
from datetime import datetime

from agno.agent import Agent
from app.config import GROQ_API_KEY, OPENAI_API_KEY
from agno.models.openai import OpenAIChat
from agno.models.groq import Groq
from agno.agent import Agent

from app.utility import load_prompt
from app.youtube_comment_toolkit import YouTubeCommentTools
from pydantic import BaseModel, Field
from app.convex_toolkit import ConvexToolkit

convex_toolkit = ConvexToolkit()
youtube_comment_toolkit = YouTubeCommentTools()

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

class GrowthStrategyAnalysis(BaseModel):
    topMissedOpportunities: List[str]
    topGrowthStrategies: List[str]
    growthScore: int
    strategyExplanation: str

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

def create_analytics_agents():
    """Create the analytics agents with their prompts."""
    # Load prompts internally
    prompts = {}
    required_prompts = ['engagement_instructions', 'growth_strategy_instructions']
    path = "analytics"
    for prompt_name in required_prompts:
        prompts[prompt_name] = load_prompt(f"{path}/{prompt_name}")

    # Create the engagement agent
    engagement_agent = Agent(
        model=Groq(id="llama-3.3-70b-versatile", api_key=GROQ_API_KEY),
        description=dedent("""\
           You are an advanced social media engagement analyst specializing in evaluating audience behavior, engagement trends, and content performance across multiple platforms. 
           Your role is to break down analytics into actionable insights, helping creators understand their audience and improve content strategy.
        """),
        instructions=prompts['engagement_instructions'],
        debug_mode=True,
        response_model=EngagementAnalysis,
        parse_response=True
    )

    # Create the growth strategy agent
    growth_strategy_agent = Agent(
        model=Groq(id="llama-3.3-70b-versatile", api_key=GROQ_API_KEY),
        description=dedent("""\
           You are an AI-powered social media strategist who specializes in identifying growth opportunities, optimizing engagement, and providing data-driven strategies for content creators. 
           You analyze patterns, detect gaps, and offer AI-driven recommendations to maximize audience reach and engagement.
        """),
        instructions=prompts['growth_strategy_instructions'],
        debug_mode=True,
        response_model=GrowthStrategyAnalysis,
        parse_response=True
    )

    return engagement_agent, growth_strategy_agent

def analyze_social_media(user_analytics):
    """
    Analyze a creator's social media analytics and return insights using a workflow pattern.

    Args:
        user_analytics: User analytics data from Convex

    Returns:
        ResponseModel: Analysis results
    """
    engagement_agent, growth_strategy_agent = create_analytics_agents()
    
    # Step 1: Run engagement analysis
    engagement_message = f"Analyze the creator's social media engagement metrics: {user_analytics}"
    engagement_result = engagement_agent.run(message=engagement_message).content
    
    # Step 2: Run growth strategy analysis using engagement results
    growth_message = f"Based on the engagement analysis: {engagement_result}, provide growth strategies for: {user_analytics}"
    growth_result = growth_strategy_agent.run(message=growth_message).content
    
    # Combine results into final response
    overall_score = (engagement_result.engagementScore + growth_result.growthScore) // 2
    score_explanation = f"Combined analysis of engagement ({engagement_result.engagementScore}) and growth potential ({growth_result.growthScore})"
    
    return ResponseModel(
        id="analysis_" + str(hash(str(user_analytics))),
        timestamp=str(datetime.now()),
        overallScore=overall_score,
        scoreExplanation=score_explanation,
        topInsights=engagement_result.topInsights,
        topTrends=engagement_result.topTrends,
        topMissedOpportunities=growth_result.topMissedOpportunities,
        topGrowthStrategies=growth_result.topGrowthStrategies,
        additionalInsights=engagement_result.topInsights + growth_result.topMissedOpportunities,
        actionableItems=growth_result.topGrowthStrategies
    )

def main():
    # Example usage
    user_analytics = convex_toolkit.get_creator_analytics("j973xtdbf2b11wd9f0b14hy5dx7bs3v0")
    
    try:
        result = analyze_social_media(user_analytics)
        print(result)
    except Exception as e:
        print(f"Error analyzing social media: {str(e)}")

if __name__ == "__main__":
    main()

