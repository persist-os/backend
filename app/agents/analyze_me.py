"""
Analyze me agent

This agent takes in the user's information and analyzes it to provide insights and recommendations.
"""

import os
from google import genai
from app.utility.google_credentials import get_credentials
# Assuming GOOGLE_PROJECT_ID and GOOGLE_LOCATION are defined in app.config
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


class CreatorInfo(BaseModel):
    id: str = Field(..., description="Unique identifier for the creator")
    name: str = Field(..., description="Name of the content creator")
    email: str = Field(..., description="Email of the content creator")


class BestPerformingContent(BaseModel):
    type: str = Field(..., description="Type of content that performs best (e.g., Reels, Stories, TikTok Challenges)")
    average_engagement_rate: float = Field(..., description="Average engagement rate for best-performing content")
    example_posts: List[str] = Field(..., description="List of example high-performing posts")


class GrowthAnalysis(BaseModel):
    follower_growth_rate: float = Field(..., description="Percentage growth in followers over time")
    growth_opportunities: List[str] = Field(..., description="Potential strategies for further growth")


class EngagementAnalysis(BaseModel):
    average_likes: int = Field(..., description="Average number of likes per post")
    average_comments: int = Field(..., description="Average number of comments per post")
    peak_engagement_times: List[str] = Field(..., description="Best times to post for maximum engagement")


class MonetizationPotential(BaseModel):
    suitability_for_sponsorships: str = Field(..., description="Assessment of whether the creator is ready for sponsorships")
    suggested_brands: List[str] = Field(..., description="Brands that would be a good fit for partnerships")
    best_monetization_strategy: str = Field(..., description="Recommended monetization strategy based on performance")


class PlatformData(BaseModel):
    platform_name: str = Field(..., description="Name of the social media platform (Instagram, TikTok, etc.)")
    username: str = Field(..., description="Username on the platform")
    bio: str = Field(..., description="Profile bio of the creator")
    followers: int = Field(..., description="Number of followers on the platform")
    posts: int = Field(..., description="Total number of posts made")
    engagement_rate: float = Field(..., description="Engagement rate as a decimal (e.g., 0.12 for 12%)")
    best_performing_content: BestPerformingContent
    growth_analysis: GrowthAnalysis
    engagement_analysis: EngagementAnalysis
    monetization_potential: MonetizationPotential
    actionable_recommendations: List[str] = Field(..., description="Specific recommendations for improving content and growth")


class CrossPlatformAnalysis(BaseModel):
    best_performing_platform: str = Field(..., description="Which platform performs best overall")
    recommendation_for_primary_focus: str = Field(..., description="Where the creator should focus their efforts")
    posting_consistency_analysis: str = Field(..., description="Evaluation of whether posting is frequent and consistent enough")
    collaboration_opportunities: List[str] = Field(..., description="Potential influencers or brands to collaborate with")


class Predictions(BaseModel):
    short_term_growth_estimate: str = Field(..., description="Estimated short-term growth based on trends")
    long_term_growth_estimate: str = Field(..., description="Estimated long-term growth trajectory")
    engagement_trends_prediction: str = Field(..., description="Expected changes in engagement patterns over time")


class Summary(BaseModel):
    general_analysis: str = Field(..., description="Overall analysis of the creator's social media performance")
    key_strengths: List[str] = Field(..., description="Strengths that the creator should capitalize on")
    key_weaknesses: List[str] = Field(..., description="Areas where improvement is needed")


class AnalyzeMeResponse(BaseModel):
    creator: CreatorInfo
    summary: Summary
    platforms: List[PlatformData]
    cross_platform_analysis: CrossPlatformAnalysis
    predictions: Predictions


def create_analyze_me_agent(user_info):
    """
    Create an Analyze Me agent.

    Args:
        user_info: User information from Convex

    Returns:
        Agent: A new Analyze Me agent
    """
    # Load prompts internally
    prompts = {}
    required_prompts = ['description', 'instructions']
    for prompt_name in required_prompts:
        prompts[prompt_name] = load_prompt(f"analyze_me/{prompt_name}")

    # Create context from user data
    context = {
        "user_info": user_info
    }

    # Initialize Gemini Client
    credentials = get_credentials()
    client = genai.Client(
        vertexai=True,
        project=GOOGLE_PROJECT_ID, # Use config value
        location=GOOGLE_LOCATION,  # Use config value
        credentials=credentials
    )

    agent = Agent(
        name="Analyze Me Agent",
        model=Gemini(
            id="gemini-2.0-flash-exp", # Using flash for potential cost/speed benefits, adjust if needed
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID, # Pass project ID from config
            location=GOOGLE_LOCATION,   # Pass location from config
            client=client            # Pass the initialized client
        ),
        instructions=prompts['instructions'],
        description=prompts['description'],
        response_model=AnalyzeMeResponse,
        parse_response=True,
        debug_mode=True,
        context=context,
        add_context=True
    )

    return agent

def analyze_creator(user_id: str) -> AnalyzeMeResponse:
    """
    Analyze a creator's data and provide insights.

    Args:
        user_id: The ID of the creator to analyze

    Returns:
        AnalyzeMeResponse containing the analysis results
    """
    user_info = convex_toolkit.get_user_by_id(user_id)
    
    agent = create_analyze_me_agent(user_info)
    result = agent.run(message="Analyze the creator's data and provide insights.").content
    return result

def main():
    # Example usage
    user_id = "j973xtdbf2b11wd9f0b14hy5dx7bs3v0"
    
    try:
        result = analyze_creator(user_id)
        print(result)
    except Exception as e:
        print(f"Error analyzing creator: {str(e)}")

if __name__ == "__main__":
    main()

