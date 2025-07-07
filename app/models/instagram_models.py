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

class MediaDataAnalysis(BaseModel):
    """Model for Instagram media data analysis results"""
    content_type: str
    engagement_metrics: Dict[str, Any]
    performance_insights: List[str]
    recommendations: List[str]
    summary: str
    content_themes: List[str] = Field(default_factory=list)
    engagement_patterns: Dict[str, Any] = Field(default_factory=dict)
    key_phrases: List[str] = Field(default_factory=list)

    model_config = {
        "extra": "allow",  # Allow extra fields to prevent validation errors
    }

    def format_for_display(self) -> str:
        """Format the analysis for easy reading with content creator focus."""
        # Format performance metrics
        metrics = []
        if self.engagement_metrics:
            for key, value in self.engagement_metrics.items():
                if value:
                    metrics.append(f"• {key.replace('_', ' ').title()}: {value}")
        
        # Format performance insights
        insights = "\n".join([f"• {insight}" for insight in self.performance_insights])
        
        # Format recommendations
        recommendations = "\n".join([f"• {rec}" for rec in self.recommendations])
        
        # Format content themes
        themes = "\n".join([f"• {theme}" for theme in self.content_themes])
        
        # Format engagement patterns
        patterns = []
        for k, v in self.engagement_patterns.items():
            if v:
                patterns.append(f"• {k.replace('_', ' ').title()}: {v}")
        
        # Format key phrases and hashtags
        phrases = []
        hashtags = []
        mentions = []
        for phrase in self.key_phrases:
            if phrase.startswith("#"):
                hashtags.append(phrase)
            elif phrase.startswith("@"):
                mentions.append(phrase)
            else:
                phrases.append(f'"{phrase}"')
        
        # Format summary with proper paragraph breaks
        summary_paragraphs = self.summary.split(". ")
        formatted_summary = []
        current_paragraph = []
        
        for sentence in summary_paragraphs:
            current_paragraph.append(sentence.strip())
            if len(current_paragraph) >= 2:  # Create paragraphs of 2-3 sentences
                formatted_summary.append(". ".join(current_paragraph) + ".")
                current_paragraph = []
        
        if current_paragraph:  # Add any remaining sentences
            formatted_summary.append(". ".join(current_paragraph) + ".")
        
        # Combine all sections with clear headers
        sections = []
        
        if metrics:
            sections.append(f"📊 Performance Metrics\n{chr(10).join(metrics)}")
        
        if insights:
            sections.append(f"💡 Key Insights\n{insights}")
        
        if recommendations:
            sections.append(f"🚀 Action Steps\n{recommendations}")
        
        if themes:
            sections.append(f"🎯 Content Themes\n{themes}")
        
        if patterns:
            sections.append(f"📈 Engagement Patterns\n{chr(10).join(patterns)}")
        
        if phrases or hashtags or mentions:
            content_elements = []
            if phrases:
                content_elements.append(f"Key Phrases: {', '.join(phrases)}")
            if mentions:
                content_elements.append(f"Mentions: {', '.join(mentions)}")
            if hashtags:
                content_elements.append(f"Hashtags: {', '.join(hashtags)}")
            sections.append(f"🏷️ Content Elements\n{chr(10).join(content_elements)}")
        
        if formatted_summary:
            sections.append(f"📝 Summary\n{chr(10).join(formatted_summary)}")
        
        return f"\n{chr(10).join(sections)}\n"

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