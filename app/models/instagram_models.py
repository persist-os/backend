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
        """Format the analysis for easy reading."""
        # Format content themes
        themes = "\n".join([f"• {theme}" for theme in self.content_themes])
        
        # Format engagement patterns with clear sections
        patterns = []
        for k, v in self.engagement_patterns.items():
            patterns.append(f"{k.title()}:")
            # Split long descriptions into multiple lines
            if isinstance(v, str):
                sentences = v.split(". ")
                for sentence in sentences:
                    if sentence.strip():
                        patterns.append(f"  • {sentence.strip()}.")
            else:
                patterns.append(f"  • {v}")
            patterns.append("")  # Add blank line between sections
        
        # Format key phrases and hashtags
        phrases = []
        hashtags = []
        for phrase in self.key_phrases:
            if phrase.startswith("#"):
                hashtags.append(phrase)
            elif phrase.startswith("@"):
                phrases.append(f"{phrase} (mention)")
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
        
        # Combine all sections
        return f"""
Content Themes
{themes}

Engagement Patterns
{chr(10).join(patterns)}

Key Phrases
{chr(10).join([f"• {p}" for p in phrases])}

Hashtags:
{", ".join(hashtags)}

Summary
{chr(10).join(formatted_summary)}
"""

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