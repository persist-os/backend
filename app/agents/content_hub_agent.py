"""
Content Hub Agent

Generates cross-platform remix insights by analyzing user data from Instagram, YouTube, and Gmail sources.
"""

import logging
from typing import List, Optional, Dict, Any
import json
import traceback

from pydantic import BaseModel, Field, ValidationError
from agno.agent import Agent
from agno.models.google import Gemini
from app.utility.util_functions import load_prompt
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.json_to_markdown import json_to_markdown

# Convex Toolkit functions
from app.convex_toolkit.api.content_hub_convex import (
    get_content_hub_data_bundle,
    save_content_hub_insight
)

logger = logging.getLogger(__name__)


class CrossPlatformInsight(BaseModel):
    remix_insight: str = Field(..., description="The core insight driving this remix opportunity.")

    youtube_hook: str = Field(..., description="A native hook for YouTube content.")
    youtube_format: str = Field(..., description="The suggested YouTube format for this remix.")
    youtube_cta: str = Field(..., description="A call-to-action for YouTube.")

    instagram_hook: str = Field(..., description="A native hook for Instagram content.")
    instagram_format: str = Field(..., description="The suggested Instagram format for this remix.")
    instagram_cta: str = Field(..., description="A call-to-action for Instagram.")

    gmail_hook: str = Field(..., description="A native hook for Gmail content.")
    gmail_format: str = Field(..., description="The suggested Gmail format for this remix.")
    gmail_cta: str = Field(..., description="A call-to-action for Gmail.")

    smartnote_summary: str = Field(..., description="A concise summary that can be saved as a Smart Note.")
    conversation_starter: str = Field(..., description="An opening line to start a new content thread or chat.")


class CrossPlatformInsightResponse(BaseModel):
    """Response model for content hub insights"""
    status: str = "success"
    insight: Optional[CrossPlatformInsight] = None
    error: Optional[str] = None
    connected_platforms: List[str] = []
    minimum_platforms_met: bool = False


def load_prompts() -> Dict[str, str]:
    """Load the required prompts for the content hub agent."""
    required_prompts = ['description', 'instructions']
    path = "content-hub-insights"
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"{path}/{prompt_name}")
            logger.info(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            logger.error(f"Required prompt file '{prompt_name}' not found in /app/prompts/{path}/")
            raise
    return prompts


def create_agent(prompts: Dict[str, str]) -> Agent:
    client = get_gemini_flash_client()
    model = Gemini(
        id="gemini-2.0-flash",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    )
    return Agent(
        name="Content Hub Agent",
        model=model,
        instructions=prompts['instructions'],
        description=prompts['description'],
        response_model=CrossPlatformInsight,
        parse_response=True,
        debug_mode=True
    )


async def _get_platform_data(user_id: str) -> Dict[str, Any]:
    """
    Fetch Instagram, YouTube, and Gmail data for Content Hub agent using the enhanced data bundle.
    """
    try:
        logger.info(f"Fetching enhanced content hub data bundle for user {user_id}")
        
        # Use the enhanced content hub data bundle to get all platform data with analysis
        result = await get_content_hub_data_bundle(user_id)
        
        if result.get("success"):
            # Extract the actual data from the wrapped response
            response_data = result.get("data", {})
            data_bundle = response_data.get("data", {}) if "data" in response_data else response_data
            
            logger.info(f"Successfully received enhanced data bundle for user {user_id}. Data keys: {list(data_bundle.keys()) if data_bundle else 'No data'}")
            
            # Add debug logging to see what's in the enhanced data bundle
            logger.info(f"Enhanced data bundle contents for user {user_id}:")
            logger.info(f"  - connectedPlatforms: {data_bundle.get('connectedPlatforms', 'NOT FOUND')}")
            logger.info(f"  - platformCount: {data_bundle.get('platformCount', 'NOT FOUND')}")
            logger.info(f"  - instagramConnected: {data_bundle.get('instagramConnected', 'NOT FOUND')}")
            logger.info(f"  - youtubeConnected: {data_bundle.get('youtubeConnected', 'NOT FOUND')}")
            logger.info(f"  - gmailConnected: {data_bundle.get('gmailConnected', 'NOT FOUND')}")
            logger.info(f"  - minimumPlatformsConnected: {data_bundle.get('minimumPlatformsConnected', 'NOT FOUND')}")
            
            # Log detailed platform data
            instagram_data = data_bundle.get("instagram", {})
            youtube_data = data_bundle.get("youtube", {})
            gmail_data = data_bundle.get("gmail", {})
            
            logger.info(f"  - Instagram: {len(instagram_data.get('posts', []))} posts, analysis: {bool(instagram_data.get('analysis'))}")
            logger.info(f"  - YouTube: {len(youtube_data.get('videos', []))} videos, analysis: {bool(youtube_data.get('analysis'))}")
            logger.info(f"  - Gmail: {len(gmail_data.get('threads', []))} threads, analysis: {bool(gmail_data.get('analysis'))}")
            
            # Check if minimum platforms are connected (at least 2)
            if not data_bundle.get("minimumPlatformsConnected", False):
                connected_platforms = data_bundle.get("connectedPlatforms", [])
                logger.warning(f"User {user_id} needs at least 2 platforms connected. Currently connected: {connected_platforms}")
                return {
                    "user_id": user_id,
                    "error": f"Need at least 2 platforms connected. Currently connected: {', '.join(connected_platforms) if connected_platforms else 'none'}",
                    "connected_platforms": connected_platforms,
                    "minimum_platforms_met": False,
                    "instagram": {"posts": [], "analysis": None, "connected": False},
                    "youtube": {"videos": [], "analysis": None, "connected": False},
                    "gmail": {"threads": [], "analysis": None, "connected": False}
                }
            
            # Structure the enhanced data for the agent
            platform_data = {
                "user_id": user_id,
                "instagram": {
                    "posts": instagram_data.get("posts", []),
                    "analysis": instagram_data.get("analysis"),
                    "connected": instagram_data.get("connected", False)
                },
                "youtube": {
                    "videos": youtube_data.get("videos", []),
                    "analysis": youtube_data.get("analysis"),
                    "connected": youtube_data.get("connected", False)
                },
                "gmail": {
                    "threads": gmail_data.get("threads", []),
                    "analysis": gmail_data.get("analysis"),
                    "connected": gmail_data.get("connected", False)
                },
                "connected_platforms": data_bundle.get("connectedPlatforms", []),
                "minimum_platforms_met": data_bundle.get("minimumPlatformsConnected", False),
                "sources_used": data_bundle.get("connectedPlatforms", [])
            }
            
            logger.info(f"Successfully processed enhanced data for user {user_id}. Connected platforms: {platform_data['connected_platforms']}")
            return platform_data
        else:
            error_msg = result.get("error", "Failed to get enhanced content hub data bundle")
            logger.error(f"Error from enhanced content hub data bundle: {error_msg}")
            raise Exception(error_msg)
        
    except Exception as e:
        logger.error(f"Error fetching enhanced platform data for user {user_id}: {str(e)}")
        return {
            "user_id": user_id, 
            "sources_used": [], 
            "error": str(e),
            "connected_platforms": [],
            "minimum_platforms_met": False,
            "instagram": {"posts": [], "analysis": None, "connected": False},
            "youtube": {"videos": [], "analysis": None, "connected": False},
            "gmail": {"threads": [], "analysis": None, "connected": False}
        }


class ContentHubRequest(BaseModel):
    """Request model for content hub insights"""
    user_id: str


async def generate_content_hub_insight(request: ContentHubRequest) -> CrossPlatformInsightResponse:
    """
    Generate cross-platform remix insights for a user based on their Instagram, YouTube, and Gmail data.
    """
    try:
        platform_data = await _get_platform_data(request.user_id)
        
        # Convert platform_data to markdown for agent context
        platform_data_markdown = json_to_markdown(platform_data, title="Content Hub Data")
        
        prompts = load_prompts()
        agent = create_agent(prompts)
        
        # Check if minimum platforms are connected before proceeding
        if not platform_data.get("minimum_platforms_met", False):
            return CrossPlatformInsightResponse(
                status="error",
                insight=None,
                error=platform_data.get("error", "Need at least 2 platforms connected to generate content hub insights")
            )
        
        # Explicitly instruct the model to output JSON, and provide the schema
        schema_str = (
            '{\n'
            '  "remix_insight": string,\n'
            '  "youtube_hook": string,\n'
            '  "youtube_format": string,\n'
            '  "youtube_cta": string,\n'
            '  "instagram_hook": string,\n'
            '  "instagram_format": string,\n'
            '  "instagram_cta": string,\n'
            '  "gmail_hook": string,\n'
            '  "gmail_format": string,\n'
            '  "gmail_cta": string,\n'
            '  "smartnote_summary": string,\n'
            '  "conversation_starter": string\n'
            '}'
        )
        
        user_message = (
            f"=== BEGIN ENHANCED PLATFORM DATA MARKDOWN ===\n{platform_data_markdown}\n=== END ENHANCED PLATFORM DATA MARKDOWN ===\n\n"
            "CONTEXT: You are analyzing data for a CONTENT CREATOR who wants to maximize their reach and engagement "
            "across platforms. Your insights will help them:\n"
            "• Identify high-performing content themes that can be repurposed strategically\n"
            "• Create platform-specific content that feels native to each audience\n"
            "• Build stronger audience relationships through cross-platform storytelling\n"
            "• Discover monetization and collaboration opportunities\n\n"
            "PLATFORM DATA BREAKDOWN:\n"
            "• INSTAGRAM: Recent posts with engagement metrics, audience reactions, and content themes\n"
            "• YOUTUBE: Recent videos with performance data, viewer behavior, and channel insights\n"
            "• GMAIL: Email communication patterns, professional interactions, and collaboration signals\n\n"
            "TASK: Generate ONE strategic cross-platform remix insight that:\n"
            "1. IDENTIFIES a specific content theme, format, or audience behavior pattern from the data\n"
            "2. EXPLAINS why this pattern represents a growth or monetization opportunity\n"
            "3. PROVIDES three platform-specific action plans that leverage this insight\n\n"
            "For each platform action plan, ensure:\n"
            "• HOOK: Creates immediate interest and feels native to the platform\n"
            "• FORMAT: Matches platform best practices and audience expectations\n"
            "• CTA: Drives meaningful engagement, follows, or business outcomes\n\n"
            f"FOCUS: Prioritize insights for the {len(platform_data.get('connected_platforms', []))} connected platforms: "
            f"{', '.join(platform_data.get('connected_platforms', []))}. "
            "Base your recommendations on actual performance data, engagement patterns, and content themes "
            "present in the data - avoid generic advice.\n\n"
            "IMPORTANT: You will receive context as markdown, but your response MUST be a valid JSON object matching the following schema. Do NOT include any explanation, markdown, or text outside the JSON. Respond ONLY with the JSON object.\n"
            f"SCHEMA:\n{schema_str}\n"
        )
        
        try:
            logger.info(f"Agent user_message: {user_message[:1000]}... [truncated]")
            response = agent.run(user_message)
        except Exception as e:
            logger.error(f"Exception during agent.run: {e}")
            logger.error(f"User message that caused error: {user_message[:1000]}... [truncated]")
            logger.error(traceback.format_exc())
            return CrossPlatformInsightResponse(
                status="error",
                insight=None,
                error=f"Exception during agent.run: {e}"
            )
        
        if hasattr(response, 'text'):
            response_text = response.text
        elif hasattr(response, 'get_content_as_string'):
            response_text = response.get_content_as_string()
        else:
            response_text = str(response)
        
        logger.info(f"Agent response text: {response_text}")
        
        # Try to parse the response as JSON
        try:
            insight = CrossPlatformInsight.parse_raw(response_text)
        except ValidationError as ve:
            logger.error(f"Validation error parsing agent response: {ve}")
            return CrossPlatformInsightResponse(
                status="error",
                insight=None,
                error=f"Validation error parsing agent response: {ve}"
            )
        except Exception as e:
            logger.error(f"Error parsing agent response as JSON: {e}")
            return CrossPlatformInsightResponse(
                status="error",
                insight=None,
                error=f"Error parsing agent response as JSON: {e}"
            )
        
        return CrossPlatformInsightResponse(
            status="success",
            insight=insight
        )
        
    except Exception as e:
        logger.error(f"Error generating content hub insight: {str(e)}")
        logger.error(traceback.format_exc())
        return CrossPlatformInsightResponse(
            status="error",
            insight=None,
            error=str(e)
        )
