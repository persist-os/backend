from typing import List, Dict, Any, Union, Optional
from pydantic import BaseModel, Field
from datetime import datetime

class CommentAnalysis(BaseModel):
    """Model for Instagram comment analysis results"""
    sentiment_patterns: List[str]
    common_themes: List[str]
    engagement_patterns: Dict[str, Any]
    key_phrases: List[str]
    summary: str

    model_config = {
        "extra": "allow",  # Allow extra fields to prevent validation errors
    }

class UserDataAnalysis(BaseModel):
    """Model for Instagram user data analysis results"""
    profile_summary: str
    engagement_insights: List[str]
    recommendations: List[str]
    summary: str

class AudienceInsight(BaseModel):
    """Model for audience-specific insights"""
    primary_audience: str = Field(description="Main audience segment (e.g., 'Women 18-24')")
    engagement_rate: str = Field(description="Engagement rate percentage")
    top_performing_demographics: List[str] = Field(description="Top performing demographic segments")
    audience_alignment: str = Field(description="How well the post aligns with target audience")
    growth_opportunities: List[str] = Field(description="Audience growth opportunities")

class ContentPerformance(BaseModel):
    """Model for content performance metrics"""
    engagement_rate: str = Field(description="Overall engagement rate")
    save_rate: str = Field(description="Save rate percentage")
    share_rate: str = Field(description="Share rate percentage")
    comment_quality: str = Field(description="Quality of comments (high/medium/low)")
    viral_potential: str = Field(description="Viral potential assessment")
    reach_efficiency: str = Field(description="How efficiently the post reached its audience")

class PersonaAlignment(BaseModel):
    """Model for persona-specific analysis"""
    content_pillar_alignment: str = Field(description="How well the post aligns with content pillars")
    tone_consistency: str = Field(description="Consistency with creator's tone")
    goal_progression: str = Field(description="How the post moves toward creator goals")
    unique_value_showcase: str = Field(description="How well the post showcases unique value")
    audience_connection: str = Field(description="Connection with target audience")

class ActionableInsight(BaseModel):
    """Model for actionable insights"""
    insight_type: str = Field(description="Type of insight (performance, audience, content, strategy)")
    title: str = Field(description="Short, catchy title for the insight")
    description: str = Field(description="Detailed description of the insight")
    impact: str = Field(description="Potential impact (high/medium/low)")
    action_steps: List[str] = Field(description="Specific action steps to implement")
    expected_outcome: str = Field(description="Expected outcome of implementing the insight")

class ContentStrategy(BaseModel):
    """Model for content strategy recommendations"""
    content_themes: List[str] = Field(description="Recommended content themes")
    posting_timing: str = Field(description="Optimal posting timing insights")
    caption_strategies: List[str] = Field(description="Caption strategy recommendations")
    visual_elements: List[str] = Field(description="Visual element recommendations")
    hashtag_strategy: str = Field(description="Hashtag strategy recommendations")

class MediaDataAnalysis(BaseModel):
    """Enhanced model for Instagram media data analysis results"""
    # Core Performance Metrics
    content_type: str = Field(description="Type of content (post, reel, carousel, story)")
    performance_metrics: ContentPerformance = Field(description="Detailed performance metrics")
    
    # Audience Analysis
    audience_insights: AudienceInsight = Field(description="Audience-specific insights")
    
    # Persona Alignment (when persona data is available)
    persona_alignment: Optional[PersonaAlignment] = Field(default=None, description="Persona alignment analysis")
    
    # Content Strategy
    content_strategy: ContentStrategy = Field(description="Content strategy recommendations")
    
    # Actionable Insights
    top_insights: List[ActionableInsight] = Field(description="Top actionable insights")
    
    # Engagement Analysis
    engagement_patterns: Dict[str, Any] = Field(default_factory=dict, description="Detailed engagement patterns")
    key_phrases: List[str] = Field(default_factory=list, description="Key phrases and hashtags")
    
    # Summary
    summary: str = Field(description="Overall analysis summary")
    creator_recommendations: List[str] = Field(description="Specific recommendations for the creator")
    
    # Context Data (for reference)
    post_context: Dict[str, Any] = Field(default_factory=dict, description="Post context data")
    audience_context: Dict[str, Any] = Field(default_factory=dict, description="Audience context data")

    model_config = {
        "extra": "allow",  # Allow extra fields to prevent validation errors
    }

    def format_for_display(self) -> str:
        """Format the analysis for easy reading with content creator focus."""
        sections = []
        
        # Performance Overview
        if self.performance_metrics:
            sections.append(f"📊 Performance Overview\n"
                          f"• Engagement Rate: {self.performance_metrics.engagement_rate}\n"
                          f"• Save Rate: {self.performance_metrics.save_rate}\n"
                          f"• Share Rate: {self.performance_metrics.share_rate}\n"
                          f"• Viral Potential: {self.performance_metrics.viral_potential}")
        
        # Audience Insights
        if self.audience_insights:
            sections.append(f"👥 Audience Insights\n"
                          f"• Primary Audience: {self.audience_insights.primary_audience}\n"
                          f"• Top Demographics: {', '.join(self.audience_insights.top_performing_demographics)}\n"
                          f"• Audience Alignment: {self.audience_insights.audience_alignment}")
        
        # Persona Alignment
        if self.persona_alignment:
            sections.append(f"🎯 Persona Alignment\n"
                          f"• Content Pillar Alignment: {self.persona_alignment.content_pillar_alignment}\n"
                          f"• Tone Consistency: {self.persona_alignment.tone_consistency}\n"
                          f"• Goal Progression: {self.persona_alignment.goal_progression}")
        
        # Top Insights
        if self.top_insights:
            insights_text = "\n".join([
                f"💡 {insight.title}\n   {insight.description}\n   Impact: {insight.impact}"
                for insight in self.top_insights[:3]  # Show top 3 insights
            ])
            sections.append(f"🚀 Top Insights\n{insights_text}")
        
        # Content Strategy
        if self.content_strategy:
            sections.append(f"📝 Content Strategy\n"
                          f"• Recommended Themes: {', '.join(self.content_strategy.content_themes)}\n"
                          f"• Optimal Timing: {self.content_strategy.posting_timing}\n"
                          f"• Caption Strategies: {', '.join(self.content_strategy.caption_strategies)}")
        
        # Creator Recommendations
        if self.creator_recommendations:
            recs_text = "\n".join([f"• {rec}" for rec in self.creator_recommendations])
            sections.append(f"🎯 Creator Recommendations\n{recs_text}")
        
        # Summary
        if self.summary:
            sections.append(f"📋 Summary\n{self.summary}")
        
        return f"\n{chr(10).join(sections)}\n"

    def get_priority_insights(self) -> List[ActionableInsight]:
        """Get the highest priority insights for the creator."""
        return sorted(self.top_insights, key=lambda x: x.impact == "high", reverse=True)[:3]

    def get_audience_summary(self) -> str:
        """Get a concise audience summary."""
        if not self.audience_insights:
            return "No audience data available"
        
        return f"Primary audience: {self.audience_insights.primary_audience} " \
               f"with {self.audience_insights.engagement_rate} engagement rate"

    def get_content_recommendations(self) -> List[str]:
        """Get content-specific recommendations."""
        recommendations = []
        
        if self.content_strategy:
            recommendations.extend(self.content_strategy.content_themes)
            recommendations.extend(self.content_strategy.caption_strategies)
        
        recommendations.extend(self.creator_recommendations)
        return recommendations[:5]  # Return top 5 recommendations

class MediaDistribution(BaseModel):
    """Model for media type distribution percentages"""
    regular_post: Optional[str] = None
    carousel: Optional[str] = None
    reel: Optional[str] = None
    story: Optional[str] = None

class InstagramActivity(BaseModel):
    last_post: Dict[str, Any] = Field(
        description="Information about the most recent post",
        default_factory=lambda: {
            "date": None,
            "type": None,
            "time_ago": None
        }
    )
    posting_frequency: Dict[str, Any] = Field(
        description="Information about posting frequency",
        default_factory=lambda: {
            "average_days_between_posts": None,
            "has_recent_posts": False,
            "total_posts_last_7_days": 0
        }
    )
    media_distribution: MediaDistribution = Field(
        description="Percentage distribution of different media types as strings with % symbol",
        default_factory=MediaDistribution
    )

    model_config = {
        "extra": "allow",  # Allow extra fields to prevent validation errors
    }

    def format_for_display(self) -> str:
        """Format the activity analysis for easy reading."""
        # Format last post information
        last_post = []
        if self.last_post["date"]:
            last_post.append(f"Last Post: {self.last_post['time_ago']}")
            last_post.append(f"Type: {self.last_post['type']}")
        else:
            last_post.append("No posts found")
        
        # Format posting frequency
        frequency = []
        if self.posting_frequency["average_days_between_posts"]:
            frequency.append(f"Average posting frequency: Every {self.posting_frequency['average_days_between_posts']} days")
        frequency.append(f"Posts in last 7 days: {self.posting_frequency['total_posts_last_7_days']}")
        
        # Format media distribution
        distribution = []
        for media_type, percentage in self.media_distribution.dict().items():
            if percentage:
                distribution.append(f"{media_type}: {percentage}")
        
        # Combine all sections
        return f"""
Recent Activity
{chr(10).join([f"• {item}" for item in last_post])}

Posting Frequency
{chr(10).join([f"• {item}" for item in frequency])}

Content Distribution
{chr(10).join([f"• {item}" for item in distribution])}
"""

# Batch Analysis Models
class RelatedItem(BaseModel):
    """A single related item with label and value."""
    label: str = Field(..., description="The label for this item")
    value: str = Field(..., description="The value for this item")


class InsightCardData(BaseModel):
    """Data structure for insight cards in the UI."""
    platform: str = Field(default="instagram", description="The platform this insight is for")
    title: str = Field(..., description="The main title of the insight")
    impact: str = Field(..., description="The impact level of the insight (e.g., 'Impact: high')")
    highlightColor: str = Field(default="bg-heycontent-light-yellow", description="Background color for the insight card")
    whyNow: List[str] = Field(..., description="List of reasons why this insight is relevant now")
    actionSteps: List[str] = Field(..., description="List of actionable steps to implement the insight")
    expectedOutcome: str = Field(..., description="The expected outcome of implementing the action steps")
    outcomeColor: str = Field(default="bg-heycontent-light-green", description="Background color for the outcome section")
    sourceDetails: List[str] = Field(..., description="List of details about the source of the insight")
    relatedItems: List[RelatedItem] = Field(default=[], description="List of related items with labels and values")


class BatchAnalysisResponse(BaseModel):
    """Response model for batch analysis containing insights in card format."""
    insights: List[InsightCardData] = Field(..., description="List of insights formatted for the UI cards")