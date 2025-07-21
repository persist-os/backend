"""
Enhanced Instagram Post Analysis Agent

This module provides comprehensive functionality to analyze Instagram posts using the Gemini model.
It processes post data, account demographics, and persona data to generate actionable insights for creators.
"""

import json
from typing import Dict, Any, Optional
from app.models.instagram_models import MediaDataAnalysis, ContentPerformance, AudienceInsight, PersonaAlignment, ActionableInsight, ContentStrategy
from .utils.agent_utils import create_instagram_agent, clean_response_data, extract_json_from_response, get_agent_response_content
from app.convex_toolkit.api.insta_convex import get_instagram_account
from app.agents.chat_engine.user_info_fetcher import get_user_info


# Create and configure the Instagram post analysis agent
instagram_post_agent = create_instagram_agent(
    name="Enhanced Instagram Post Analysis Agent",
    prompt_key="instagram_posts",
    parse_response=False,  # Disable automatic parsing
    debug_mode=False
)


def extract_demographics_summary(account_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extract and summarize key demographics data from Instagram account.
    Focuses on the most relevant data to avoid token overflow.
    """
    if not account_data:
        return {}
    
    summary = {
        "profile_data": {},
        "demographics": {}
    }
    
    # Extract profile data
    profile_data = account_data.get("profileData", {})
    if profile_data:
        summary["profile_data"] = {
            "username": profile_data.get("username"),
            "name": profile_data.get("name"),
            "biography": profile_data.get("biography", "")[:200],  # Limit bio length
            "followers_count": profile_data.get("followers_count"),
            "media_count": profile_data.get("media_count"),
            "account_type": profile_data.get("account_type")
        }
    
    # Extract key demographics (top 5 for each category to avoid token overflow)
    demographics = {}
    
    # Age breakdown - get top 3 age groups
    age_breakdown = account_data.get("age_breakdown", [])
    if age_breakdown:
        for breakdown in age_breakdown:
            if breakdown.get("metric") == "follower_demographics":
                values = breakdown.get("values", [])
                # Sort by value and take top 3
                sorted_values = sorted(values, key=lambda x: x.get("value", 0), reverse=True)[:3]
                demographics["age_breakdown"] = sorted_values
                break
    
    # Gender breakdown
    gender_breakdown = account_data.get("gender_breakdown", [])
    if gender_breakdown:
        for breakdown in gender_breakdown:
            if breakdown.get("metric") == "follower_demographics":
                demographics["gender_breakdown"] = breakdown.get("values", [])
                break
    
    # Country breakdown - get top 5 countries
    country_breakdown = account_data.get("country_breakdown", [])
    if country_breakdown:
        for breakdown in country_breakdown:
            if breakdown.get("metric") == "follower_demographics":
                values = breakdown.get("values", [])
                sorted_values = sorted(values, key=lambda x: x.get("value", 0), reverse=True)[:5]
                demographics["country_breakdown"] = sorted_values
                break
    
    # City breakdown - get top 5 cities
    city_breakdown = account_data.get("city_breakdown", [])
    if city_breakdown:
        for breakdown in city_breakdown:
            if breakdown.get("metric") == "follower_demographics":
                values = breakdown.get("values", [])
                sorted_values = sorted(values, key=lambda x: x.get("value", 0), reverse=True)[:5]
                demographics["city_breakdown"] = sorted_values
                break
    
    summary["demographics"] = demographics
    return summary


def calculate_performance_metrics(post_data: Dict[str, Any]) -> ContentPerformance:
    """Calculate performance metrics from post data."""
    insights = post_data.get("insights", {})
    
    # Extract metrics
    likes = insights.get("likes", 0)
    comments = insights.get("comments", 0)
    shares = insights.get("shares", 0)
    saved = insights.get("saved", 0)
    reach = insights.get("reach", 0)
    views = insights.get("views", 0)
    
    # Calculate rates
    total_engagement = likes + comments + shares + saved
    engagement_rate = (total_engagement / reach * 100) if reach > 0 else 0
    save_rate = (saved / reach * 100) if reach > 0 else 0
    share_rate = (shares / reach * 100) if reach > 0 else 0
    
    # Assess comment quality (simple heuristic)
    comment_count = len(post_data.get("comments", []))
    comment_quality = "high" if comment_count > 10 else "medium" if comment_count > 5 else "low"
    
    # Assess viral potential
    viral_potential = "high" if share_rate > 2 else "medium" if share_rate > 0.5 else "low"
    
    # Assess reach efficiency
    reach_efficiency = "high" if reach > 1000 else "medium" if reach > 500 else "low"
    
    return ContentPerformance(
        engagement_rate=f"{engagement_rate:.1f}%",
        save_rate=f"{save_rate:.1f}%",
        share_rate=f"{share_rate:.1f}%",
        comment_quality=comment_quality,
        viral_potential=viral_potential,
        reach_efficiency=reach_efficiency
    )


async def analyze_instagram_post(
    post_data: Dict[str, Any], 
    media_type: Optional[str] = None, 
    persona_data: Optional[Dict[str, Any]] = None,
    user_id: Optional[str] = None
) -> MediaDataAnalysis:
    """
    Enhanced analysis of an Instagram post using comprehensive data.
    
    Args:
        post_data: Dictionary containing all post information (caption, comments, insights, etc.)
        media_type: The media type of the post (optional, for prompt clarity)
        persona_data: User's persona data for personalized analysis (optional)
        user_id: User ID to fetch additional Instagram account data (optional)
        
    Returns:
        MediaDataAnalysis: Comprehensive analysis of the Instagram post
    """
    
    # Fetch Instagram account data if user_id is provided
    account_data = None
    if user_id:
        try:
            account_response = await get_instagram_account(user_id)
            if account_response.get("success"):
                account_data = account_response.get("data", {}).get("account", {})
        except Exception as e:
            print(f"Warning: Could not fetch Instagram account data: {e}")
    
    # Extract demographics summary
    demographics_summary = extract_demographics_summary(account_data) if account_data else {}
    
    # Calculate performance metrics
    performance_metrics = calculate_performance_metrics(post_data)
    
    # Prepare the input for the agent
    agent_input = f"""Analyze this Instagram post comprehensively and provide actionable insights for content creators.

POST DATA:
{json.dumps(post_data, indent=2)}

MEDIA TYPE: {media_type}

{f"INSTAGRAM ACCOUNT DEMOGRAPHICS: {json.dumps(demographics_summary, indent=2)}" if demographics_summary else ""}

{f"CREATOR PERSONA: {json.dumps(persona_data, indent=2)}" if persona_data else ""}

Please provide your analysis in JSON format with these required fields:

{{
    "content_type": "Type of content (post, reel, carousel, story)",
    "audience_insights": {{
        "primary_audience": "Main audience segment (e.g., 'Women 18-24')",
        "engagement_rate": "Engagement rate percentage",
        "top_performing_demographics": ["Top performing demographic segments"],
        "audience_alignment": "How well the post aligns with target audience",
        "growth_opportunities": ["Audience growth opportunities"]
    }},
    "persona_alignment": {{
        "content_pillar_alignment": "How well the post aligns with content pillars",
        "tone_consistency": "Consistency with creator's tone",
        "goal_progression": "How the post moves toward creator goals",
        "unique_value_showcase": "How well the post showcases unique value",
        "audience_connection": "Connection with target audience"
    }},
    "content_strategy": {{
        "content_themes": ["Recommended content themes"],
        "posting_timing": "Optimal posting timing insights",
        "caption_strategies": ["Caption strategy recommendations"],
        "visual_elements": ["Visual element recommendations"],
        "hashtag_strategy": "Hashtag strategy recommendations"
    }},
    "top_insights": [
        {{
            "insight_type": "Type of insight (performance, audience, content, strategy)",
            "title": "Short, catchy title for the insight",
            "description": "Detailed description of the insight",
            "impact": "Potential impact (high/medium/low)",
            "action_steps": ["Specific action steps to implement"],
            "expected_outcome": "Expected outcome of implementing the insight"
        }}
    ],
    "engagement_patterns": {{"pattern_name": "description of what happened and why"}},
    "key_phrases": ["@mentions", "#hashtags", "key phrases"],
    "summary": "Overall analysis summary",
    "creator_recommendations": ["Specific recommendations for the creator"]
}}

Focus on providing actionable insights that help creators:
1. Understand their audience better
2. Improve their content strategy
3. Align with their creator persona
4. Grow their following effectively

Format the response as a clean JSON object without markdown formatting."""
    
    try:
        # Run the agent with the formatted input
        response = instagram_post_agent.run(agent_input, stream=False)
        
        # Get the response content as string
        response_text = get_agent_response_content(response)
        
        # Parse the JSON response
        response_data = extract_json_from_response(response_text)
        
        # Clean the response data to remove additionalProperties
        cleaned_data = clean_response_data(response_data) if response_data else {}
        
        # Ensure all required fields are present with proper defaults
        default_data = {
            "content_type": "unknown",
            "audience_insights": {
                "primary_audience": "Unknown",
                "engagement_rate": "0%",
                "top_performing_demographics": [],
                "audience_alignment": "Unknown",
                "growth_opportunities": []
            },
            "content_strategy": {
                "content_themes": [],
                "posting_timing": "Unknown",
                "caption_strategies": [],
                "visual_elements": [],
                "hashtag_strategy": "Unknown"
            },
            "top_insights": [],
            "engagement_patterns": {},
            "key_phrases": [],
            "summary": "Analysis completed",
            "creator_recommendations": []
        }
        
        # Merge cleaned data with defaults
        final_data = {**default_data, **cleaned_data}
        
        # Create nested objects
        audience_insights = AudienceInsight(**final_data.get("audience_insights", {}))
        content_strategy = ContentStrategy(**final_data.get("content_strategy", {}))
        
        # Create persona alignment if persona data was provided
        persona_alignment = None
        if persona_data and "persona_alignment" in final_data:
            persona_alignment = PersonaAlignment(**final_data["persona_alignment"])
        
        # Create actionable insights
        top_insights = []
        for insight_data in final_data.get("top_insights", []):
            try:
                top_insights.append(ActionableInsight(**insight_data))
            except Exception as e:
                print(f"Warning: Could not parse insight: {e}")
        
        # Create and return MediaDataAnalysis instance
        return MediaDataAnalysis(
            content_type=final_data.get("content_type", "unknown"),
            performance_metrics=performance_metrics,
            audience_insights=audience_insights,
            persona_alignment=persona_alignment,
            content_strategy=content_strategy,
            top_insights=top_insights,
            engagement_patterns=final_data.get("engagement_patterns", {}),
            key_phrases=final_data.get("key_phrases", []),
            summary=final_data.get("summary", "Analysis completed"),
            creator_recommendations=final_data.get("creator_recommendations", []),
            post_context=post_data,
            audience_context=demographics_summary
        )
        
    except Exception as e:
        # If anything fails, return a basic response
        print(f"Error in Instagram post analysis: {e}")
        return MediaDataAnalysis(
            content_type="error",
            performance_metrics=ContentPerformance(
                engagement_rate="0%",
                save_rate="0%",
                share_rate="0%",
                comment_quality="low",
                viral_potential="low",
                reach_efficiency="low"
            ),
            audience_insights=AudienceInsight(
                primary_audience="Unknown",
                engagement_rate="0%",
                top_performing_demographics=[],
                audience_alignment="Unknown",
                growth_opportunities=[]
            ),
            content_strategy=ContentStrategy(
                content_themes=[],
                posting_timing="Unknown",
                caption_strategies=[],
                visual_elements=[],
                hashtag_strategy="Unknown"
            ),
            top_insights=[ActionableInsight(
                insight_type="error",
                title="Analysis Error",
                description=f"Error occurred during analysis: {str(e)}",
                impact="low",
                action_steps=["Please try again"],
                expected_outcome="Successful analysis"
            )],
            summary=f"Error occurred during analysis: {str(e)}",
            creator_recommendations=["Please try again"]
        )
