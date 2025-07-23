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


def calculate_statistical_metrics(post_data: Dict[str, Any]) -> Dict[str, Any]:
    """Calculate only statistical/mathematical metrics from post data. Let AI agent assess quality/efficiency."""
    insights = post_data.get("insights", {})
    
    # Extract raw metrics
    likes = insights.get("likes", 0)
    comments = insights.get("comments", 0)
    shares = insights.get("shares", 0)
    saved = insights.get("saved", 0)
    reach = insights.get("reach", 0)
    views = insights.get("views", 0)
    impressions = insights.get("impressions", 0)
    
    # Calculate statistical rates (mathematical only, no qualitative assessment)
    total_engagement = likes + comments + shares + saved
    engagement_rate = (total_engagement / reach * 100) if reach > 0 else 0
    save_rate = (saved / reach * 100) if reach > 0 else 0
    share_rate = (shares / reach * 100) if reach > 0 else 0
    comment_rate = (comments / reach * 100) if reach > 0 else 0
    like_rate = (likes / reach * 100) if reach > 0 else 0
    
    # Additional statistical metrics
    reach_to_impressions_ratio = (reach / impressions * 100) if impressions > 0 else 0
    comment_count = len(post_data.get("comments", []))
    
    return {
        "raw_metrics": {
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "saved": saved,
            "reach": reach,
            "views": views,
            "impressions": impressions,
            "comment_count": comment_count,
            "total_engagement": total_engagement
        },
        "calculated_rates": {
            "engagement_rate": round(engagement_rate, 2),
            "save_rate": round(save_rate, 2),
            "share_rate": round(share_rate, 2),
            "comment_rate": round(comment_rate, 2),
            "like_rate": round(like_rate, 2),
            "reach_to_impressions_ratio": round(reach_to_impressions_ratio, 2)
        }
    }


def sanitize_agent_output(data: dict) -> dict:
    """
    Ensure all expected list fields are lists, not strings or None.
    """
    list_fields = [
        ("audience_insights", "top_performing_demographics"),
        ("audience_insights", "growth_opportunities"),
        ("content_strategy", "content_themes"),
        ("content_strategy", "caption_strategies"),
        ("content_strategy", "visual_elements"),
        ("top_insights",),
        ("key_phrases",),
        ("creator_recommendations",),
    ]
    for path in list_fields:
        d = data
        for key in path[:-1]:
            d = d.get(key, {})
        last_key = path[-1]
        value = d.get(last_key)
        if not isinstance(value, list):
            if value is None or value == "" or value == "Unknown" or value == "Cannot be determined":
                d[last_key] = []
            else:
                d[last_key] = [value]
    return data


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
    
    # Calculate statistical metrics (no hardcoded qualitative assessments)
    statistical_metrics = calculate_statistical_metrics(post_data)
    
    # Prepare the input for the agent
    agent_input = f"""Analyze this Instagram post comprehensively and provide actionable insights for content creators.

POST DATA:
{json.dumps(post_data, indent=2)}

STATISTICAL METRICS:
{json.dumps(statistical_metrics, indent=2)}

MEDIA TYPE: {media_type}

{f"INSTAGRAM ACCOUNT DEMOGRAPHICS: {json.dumps(demographics_summary, indent=2)}" if demographics_summary else ""}

{f"CREATOR PERSONA: {json.dumps(persona_data, indent=2)}" if persona_data else ""}

Based on the statistical metrics provided, assess the performance contextually considering:
- Account size and follower count
- Content type and niche
- Historical performance patterns (if available in demographics)
- Industry benchmarks for similar creators

Please provide your analysis in JSON format with these required fields:

{{
    "content_type": "Type of content (post, reel, carousel, story)",
    "performance_assessment": {{
        "engagement_rate_assessment": "Assessment of engagement rate (excellent/good/average/poor) with context",
        "save_rate_assessment": "Assessment of save rate with reasoning",
        "share_rate_assessment": "Assessment of share rate and viral potential",
        "comment_quality_assessment": "Assessment of comment engagement quality and depth",
        "reach_efficiency_assessment": "Assessment of how efficiently the post reached its audience",
        "overall_performance": "Overall performance assessment with context"
    }},
    "audience_insights": {{
        "primary_audience": "Main audience segment (e.g., 'Women 18-24')",
        "engagement_rate": "Engagement rate percentage from metrics",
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
        
        # Sanitize agent output before validation
        cleaned_data = sanitize_agent_output(cleaned_data)
        
        # Ensure all required fields are present with proper defaults
        default_data = {
            "content_type": "unknown",
            "performance_assessment": {
                "engagement_rate_assessment": "Unable to assess",
                "save_rate_assessment": "Unable to assess",
                "share_rate_assessment": "Unable to assess",
                "comment_quality_assessment": "Unable to assess",
                "reach_efficiency_assessment": "Unable to assess",
                "overall_performance": "Unable to assess"
            },
            "audience_insights": {
                "primary_audience": "Unknown",
                "engagement_rate": f"{statistical_metrics['calculated_rates']['engagement_rate']}%",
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
        
        # Create performance metrics based on agent assessment and statistical data
        performance_assessment = final_data.get("performance_assessment", {})
        performance_metrics = ContentPerformance(
            engagement_rate=f"{statistical_metrics['calculated_rates']['engagement_rate']}%",
            save_rate=f"{statistical_metrics['calculated_rates']['save_rate']}%",
            share_rate=f"{statistical_metrics['calculated_rates']['share_rate']}%",
            comment_quality=performance_assessment.get("comment_quality_assessment", "Unable to assess"),
            viral_potential=performance_assessment.get("share_rate_assessment", "Unable to assess"),
            reach_efficiency=performance_assessment.get("reach_efficiency_assessment", "Unable to assess")
        )
        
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
        # Fallback: Always return a useful, actionable analysis
        try:
            error_statistical_metrics = calculate_statistical_metrics(post_data)
        except:
            error_statistical_metrics = {
                "calculated_rates": {
                    "engagement_rate": 0,
                    "save_rate": 0,
                    "share_rate": 0
                }
            }
        # Fallback recommendations
        fallback_recommendations = [
            "Add captions and hashtags to your posts to provide context and improve discoverability.",
            "Engage with your audience by responding to comments and encouraging interaction.",
            "Post consistently and experiment with different content formats (Reels, Stories, Carousels)."
        ]
        fallback_top_insights = [
            ActionableInsight(
                insight_type="content",
                title="Add a Caption",
                description="Posts with captions perform better. Always add a caption to provide context and encourage engagement.",
                impact="high",
                action_steps=["Write a caption for every post."],
                expected_outcome="Higher engagement and reach."
            ),
            ActionableInsight(
                insight_type="strategy",
                title="Use Hashtags",
                description="Relevant hashtags help your content get discovered by new audiences.",
                impact="medium",
                action_steps=["Use 5-10 relevant hashtags per post."],
                expected_outcome="Increased reach and discoverability."
            ),
            ActionableInsight(
                insight_type="audience",
                title="Engage with Your Audience",
                description="Responding to comments and encouraging interaction builds community and loyalty.",
                impact="medium",
                action_steps=["Reply to comments and ask questions in your captions."],
                expected_outcome="Stronger audience connection and more engagement."
            )
        ]
        return MediaDataAnalysis(
            content_type=post_data.get("media_type", "unknown"),
            performance_metrics=ContentPerformance(
                engagement_rate=f"{error_statistical_metrics['calculated_rates']['engagement_rate']}%",
                save_rate=f"{error_statistical_metrics['calculated_rates']['save_rate']}%",
                share_rate=f"{error_statistical_metrics['calculated_rates']['share_rate']}%",
                comment_quality="No comments to assess.",
                viral_potential="Low (no shares or engagement).",
                reach_efficiency="Low (minimal reach)."
            ),
            audience_insights=AudienceInsight(
                primary_audience="Not enough data yet.",
                engagement_rate=f"{error_statistical_metrics['calculated_rates']['engagement_rate']}%",
                top_performing_demographics=[],
                audience_alignment="Not enough data yet.",
                growth_opportunities=[
                    "Add a caption to every post.",
                    "Use relevant hashtags.",
                    "Engage with your audience in comments."
                ]
            ),
            content_strategy=ContentStrategy(
                content_themes=[],
                posting_timing="Try posting at different times and track engagement.",
                caption_strategies=["Always include a call to action."],
                visual_elements=[],
                hashtag_strategy="Use 5-10 relevant hashtags."
            ),
            top_insights=fallback_top_insights,
            engagement_patterns={},
            key_phrases=[],
            summary="Not enough data for a full analysis, but here are some tips to get started.",
            creator_recommendations=fallback_recommendations,
            post_context=post_data,
            audience_context=demographics_summary if 'demographics_summary' in locals() else {}
        )
