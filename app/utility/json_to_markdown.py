"""
JSON to Markdown Conversion Utility

This module provides functionality to convert structured JSON data (e.g., YouTube metadata, 
insights, post history) into readable markdown format. The output is designed to be 
lightweight, human-readable, and usable in both AI prompt construction and UI display.
"""

import json
from typing import Any, Dict, List, Optional, Union, Set
from datetime import datetime
import re

class MarkdownConverter:
    """Converts JSON data to readable markdown format with configurable options."""
    
    def __init__(self, 
                 exclude_fields: Optional[Set[str]] = None,
                 max_list_items: int = 10,
                 max_text_length: int = 500,
                 include_timestamps: bool = True,
                 compact_mode: bool = False):
        """
        Initialize the markdown converter with configuration options.
        
        Args:
            exclude_fields: Set of field names to exclude from output
            max_list_items: Maximum number of items to show in lists
            max_text_length: Maximum length for text fields before truncation
            include_timestamps: Whether to include timestamp fields
            compact_mode: Whether to use compact formatting (fewer headers, less spacing)
        """
        self.exclude_fields = exclude_fields or {
            '_id', '_creationTime', 'creationTime', 'id', '__v', 
            'token', 'apiKey', 'password', 'secret', 'key'
        }
        self.max_list_items = max_list_items
        self.max_text_length = max_text_length
        self.include_timestamps = include_timestamps
        self.compact_mode = compact_mode
    
    def convert(self, data: Union[Dict, List, Any], title: Optional[str] = None) -> str:
        """
        Convert JSON data to markdown format.
        
        Args:
            data: The data to convert (dict, list, or primitive)
            title: Optional title for the markdown document
            
        Returns:
            Formatted markdown string
        """
        if data is None:
            return "No data available"
            
        markdown_parts = []
        
        if title:
            markdown_parts.append(f"# {title}\n")
        
        if isinstance(data, dict):
            markdown_parts.append(self._convert_dict(data))
        elif isinstance(data, list):
            markdown_parts.append(self._convert_list(data))
        else:
            markdown_parts.append(str(data))
        
        return "\n".join(markdown_parts).strip()
    
    def _convert_dict(self, data: Dict[str, Any], level: int = 1) -> str:
        """Convert a dictionary to markdown."""
        parts = []
        
        # Handle specific data types with custom formatting
        if self._is_youtube_metadata(data):
            return self._format_youtube_metadata(data)
        elif self._is_social_account(data):
            return self._format_social_account(data)
        elif self._is_analysis_response(data):
            return self._format_analysis_response(data)
        
        # General dictionary handling
        for key, value in data.items():
            if self._should_exclude_field(key, value):
                continue
                
            formatted_key = self._format_key(key)
            formatted_value = self._format_value(value, level + 1)
            
            if self.compact_mode:
                parts.append(f"**{formatted_key}:** {formatted_value}")
            else:
                header_level = "#" * min(level + 1, 6)
                parts.append(f"{header_level} {formatted_key}\n{formatted_value}")
        
        return "\n\n".join(parts) if not self.compact_mode else "\n".join(parts)
    
    def _convert_list(self, data: List[Any], level: int = 1) -> str:
        """Convert a list to markdown."""
        if not data:
            return "No items"
        
        # Limit the number of items displayed
        items_to_show = data[:self.max_list_items]
        truncated = len(data) > self.max_list_items
        
        parts = []
        for i, item in enumerate(items_to_show, 1):
            formatted_item = self._format_value(item, level + 1)
            if isinstance(item, dict):
                parts.append(f"{i}. {formatted_item}")
            else:
                parts.append(f"- {formatted_item}")
        
        if truncated:
            parts.append(f"... and {len(data) - self.max_list_items} more items")
        
        return "\n".join(parts)
    
    def _format_value(self, value: Any, level: int = 1) -> str:
        """Format a value based on its type."""
        if value is None:
            return "N/A"
        elif isinstance(value, bool):
            return "✅ Yes" if value else "❌ No"
        elif isinstance(value, (int, float)):
            return self._format_number(value)
        elif isinstance(value, str):
            return self._format_string(value)
        elif isinstance(value, dict):
            return self._convert_dict(value, level)
        elif isinstance(value, list):
            return self._convert_list(value, level)
        else:
            return str(value)
    
    def _format_number(self, num: Union[int, float]) -> str:
        """Format numbers with appropriate units and formatting."""
        if isinstance(num, float) and num.is_integer():
            num = int(num)
        
        # Handle timestamps
        if isinstance(num, int) and len(str(num)) >= 10:
            try:
                # Try to parse as Unix timestamp (seconds or milliseconds)
                timestamp = num if num < 1e12 else num / 1000
                dt = datetime.fromtimestamp(timestamp)
                return dt.strftime("%Y-%m-%d %H:%M:%S")
            except (ValueError, OSError):
                pass
        
        # Format large numbers with units
        if num >= 1_000_000:
            return f"{num / 1_000_000:.1f}M"
        elif num >= 1_000:
            return f"{num / 1_000:.1f}K"
        else:
            return str(num)
    
    def _format_string(self, text: str) -> str:
        """Format strings with length limits and cleanup."""
        # Clean up the text
        text = text.strip()
        
        # Handle URLs
        if text.startswith(('http://', 'https://')):
            return f"[Link]({text})"
        
        # Truncate long text
        if len(text) > self.max_text_length:
            text = text[:self.max_text_length - 3] + "..."
        
        # Handle multi-line text
        if '\n' in text:
            return f"\n```\n{text}\n```"
        
        return text
    
    def _format_key(self, key: str) -> str:
        """Format dictionary keys to be more readable."""
        # Convert camelCase and snake_case to Title Case
        key = re.sub(r'([a-z])([A-Z])', r'\1 \2', key)
        key = key.replace('_', ' ').replace('-', ' ')
        return key.title()
    
    def _should_exclude_field(self, key: str, value: Any) -> bool:
        """Determine if a field should be excluded from output."""
        if key.lower() in {field.lower() for field in self.exclude_fields}:
            return True
        
        if not self.include_timestamps and 'time' in key.lower():
            return True
        
        # Exclude empty values
        if value is None or value == "" or value == []:
            return True
        
        return False
    
    def _is_youtube_metadata(self, data: Dict) -> bool:
        """Check if data represents YouTube metadata."""
        youtube_fields = {'title', 'views', 'likes', 'videoId', 'channelTitle', 'publishedAt'}
        return any(field in data for field in youtube_fields)
    
    def _is_social_account(self, data: Dict) -> bool:
        """Check if data represents a social media account."""
        social_fields = {'platform', 'username', 'followers', 'posts', 'engagement'}
        return any(field in data for field in social_fields)
    
    def _is_analysis_response(self, data: Dict) -> bool:
        """Check if data represents an analysis response."""
        analysis_fields = {'performanceScore', 'mainTopics', 'contentType', 'audienceReaction'}
        return any(field in data for field in analysis_fields)
    
    def _format_youtube_metadata(self, data: Dict) -> str:
        """Custom formatting for YouTube metadata."""
        parts = []
        
        if 'title' in data:
            parts.append(f"**📺 Title:** {data['title']}")
        
        stats = []
        if 'viewCount' in data or 'views' in data:
            views = data.get('viewCount', data.get('views', 0))
            stats.append(f"👀 {self._format_number(views)} views")
        
        if 'likeCount' in data or 'likes' in data:
            likes = data.get('likeCount', data.get('likes', 0))
            stats.append(f"👍 {self._format_number(likes)} likes")
        
        if 'commentCount' in data or 'comments' in data:
            comments = data.get('commentCount', data.get('comments', 0))
            stats.append(f"💬 {self._format_number(comments)} comments")
        
        if stats:
            parts.append(" | ".join(stats))
        
        if 'channelTitle' in data:
            parts.append(f"**📺 Channel:** {data['channelTitle']}")
        
        if 'publishedAt' in data:
            parts.append(f"**📅 Published:** {data['publishedAt']}")
        
        # Add other fields
        for key, value in data.items():
            if key not in {'title', 'viewCount', 'views', 'likeCount', 'likes', 
                          'commentCount', 'comments', 'channelTitle', 'publishedAt'}:
                if not self._should_exclude_field(key, value):
                    formatted_key = self._format_key(key)
                    formatted_value = self._format_value(value)
                    parts.append(f"**{formatted_key}:** {formatted_value}")
        
        return "\n".join(parts)
    
    def _format_social_account(self, data: Dict) -> str:
        """Custom formatting for social media accounts."""
        parts = []
        
        if 'platform' in data and 'username' in data:
            platform = data['platform'].title()
            username = data['username']
            parts.append(f"**📱 {platform}:** @{username}")
        
        stats = []
        if 'followers' in data:
            stats.append(f"👥 {self._format_number(data['followers'])} followers")
        
        if 'posts' in data:
            stats.append(f"📝 {self._format_number(data['posts'])} posts")
        
        if 'engagement' in data:
            engagement = data['engagement']
            if isinstance(engagement, (int, float)):
                stats.append(f"📊 {engagement:.1f}% engagement")
        
        if stats:
            parts.append(" | ".join(stats))
        
        if 'bio' in data:
            parts.append(f"**📖 Bio:** {self._format_string(data['bio'])}")
        
        return "\n".join(parts)
    
    def _format_analysis_response(self, data: Dict) -> str:
        """Custom formatting for analysis responses."""
        parts = []
        
        if 'performanceScore' in data:
            score = data['performanceScore']
            parts.append(f"**🎯 Performance Score:** {score}/10")
        
        if 'contentType' in data:
            parts.append(f"**📋 Content Type:** {data['contentType']}")
        
        if 'mainTopics' in data and isinstance(data['mainTopics'], list):
            topics = ", ".join(data['mainTopics'][:5])  # Limit to first 5 topics
            parts.append(f"**🏷️ Main Topics:** {topics}")
        
        # Handle nested analysis sections
        for key, value in data.items():
            if key not in {'performanceScore', 'contentType', 'mainTopics'}:
                if not self._should_exclude_field(key, value):
                    formatted_key = self._format_key(key)
                    if isinstance(value, dict):
                        formatted_value = self._convert_dict(value, 2)
                        parts.append(f"**{formatted_key}:**\n{formatted_value}")
                    else:
                        formatted_value = self._format_value(value)
                        parts.append(f"**{formatted_key}:** {formatted_value}")
        
        return "\n\n".join(parts)


# Convenience functions for common use cases
def json_to_markdown(data: Union[Dict, List, Any], 
                    title: Optional[str] = None,
                    **kwargs) -> str:
    """
    Convert JSON data to markdown format with default settings.
    
    Args:
        data: The data to convert
        title: Optional title for the markdown document
        **kwargs: Additional configuration options for MarkdownConverter
        
    Returns:
        Formatted markdown string
    """
    converter = MarkdownConverter(**kwargs)
    return converter.convert(data, title)

def youtube_to_markdown(youtube_data: Dict, **kwargs) -> str:
    """
    Convert YouTube metadata to markdown format.
    
    Args:
        youtube_data: YouTube video data dictionary
        **kwargs: Additional configuration options
        
    Returns:
        Formatted markdown string
    """
    converter = MarkdownConverter(compact_mode=True, **kwargs)
    return converter.convert(youtube_data)

def insights_to_markdown(insights_data: Dict, **kwargs) -> str:
    """
    Convert insights/analysis data to markdown format.
    
    Args:
        insights_data: Analysis or insights data dictionary
        **kwargs: Additional configuration options
        
    Returns:
        Formatted markdown string
    """
    converter = MarkdownConverter(
        exclude_fields={'_id', '_creationTime', 'rawData'},
        compact_mode=False,
        **kwargs
    )
    return converter.convert(insights_data, title="Content Analysis Insights")

def clean_analysis_insights(insights_data: Dict) -> str:
    """
    Convert analysis insights to clean, user-friendly markdown format.
    Removes technical metadata and formats for optimal readability.
    Uses ~~~ as line break delimiter for frontend processing.
    
    Args:
        insights_data: Analysis or insights data dictionary
        
    Returns:
        Clean, user-friendly markdown string with ~~~ delimiters
    """
    parts = []
    
    # Helper function to check if a value is meaningful
    def has_meaningful_value(value):
        if value is None or value == "" or value == [] or value == {}:
            return False
        if isinstance(value, str) and value.lower() in ['n/a', 'no data', 'not available', '0']:
            return False
        if isinstance(value, (int, float)) and value == 0:
            return False
        return True
    
    # Helper function to format score properly
    def format_score(score):
        if isinstance(score, str):
            # Handle malformed scores like "60/10"
            if '/' in score:
                parts = score.split('/')
                try:
                    num = int(parts[0])
                    # Normalize to 0-100 scale
                    if num > 100:
                        num = min(num, 100)
                    return f"{num}/100"
                except:
                    return score
        elif isinstance(score, (int, float)):
            return f"{min(int(score), 100)}/100"
        return str(score)
    
    # Performance Overview
    parts.append("## 📊 Performance Overview~~~")
    
    if 'performanceScore' in insights_data:
        score = format_score(insights_data['performanceScore'])
        parts.append(f"**Overall Score:** {score}~~~")
    
    if 'contentType' in insights_data and has_meaningful_value(insights_data['contentType']):
        parts.append(f"**Content Type:** {insights_data['contentType']}~~~")
    
    if 'mainTopics' in insights_data and has_meaningful_value(insights_data['mainTopics']):
        if isinstance(insights_data['mainTopics'], list):
            topics = ", ".join(insights_data['mainTopics'][:5])
            parts.append(f"**Main Topics:** {topics}~~~")
        else:
            parts.append(f"**Main Topics:** {insights_data['mainTopics']}~~~")
    
    # Audience Engagement
    audience_section = []
    if 'audienceReaction' in insights_data:
        audience_data = insights_data['audienceReaction']
        if isinstance(audience_data, dict):
            if 'overallSentiment' in audience_data and has_meaningful_value(audience_data['overallSentiment']):
                sentiment = audience_data['overallSentiment']
                if sentiment != 0 and sentiment != "0":
                    audience_section.append(f"**Overall Sentiment:** {sentiment}~~~")
            
            if 'keyTakeaways' in audience_data and has_meaningful_value(audience_data['keyTakeaways']):
                takeaways = audience_data['keyTakeaways']
                if isinstance(takeaways, list):
                    audience_section.append("**Key Takeaways:**~~~")
                    for takeaway in takeaways[:3]:  # Limit to top 3
                        audience_section.append(f"- {takeaway}~~~")
                else:
                    audience_section.append(f"**Key Takeaways:** {takeaways}~~~")
    
    if audience_section:
        parts.append("~~~## 👥 Audience Insights~~~")
        parts.extend(audience_section)
    
    # Content Analysis
    narrative_section = []
    if 'narrativeAnalysis' in insights_data:
        narrative_data = insights_data['narrativeAnalysis']
        if isinstance(narrative_data, dict):
            if 'narrativeScore' in narrative_data and has_meaningful_value(narrative_data['narrativeScore']):
                score = format_score(narrative_data['narrativeScore'])
                narrative_section.append(f"**Narrative Score:** {score}~~~")
            
            if 'emotionalJourney' in narrative_data and has_meaningful_value(narrative_data['emotionalJourney']):
                narrative_section.append(f"**Emotional Journey:** {narrative_data['emotionalJourney']}~~~")
            
            if 'pacingAndFlow' in narrative_data and has_meaningful_value(narrative_data['pacingAndFlow']):
                narrative_section.append(f"**Pacing & Flow:** {narrative_data['pacingAndFlow']}~~~")
    
    if narrative_section:
        parts.append("~~~## 🎬 Content Analysis~~~")
        parts.extend(narrative_section)
    
    # Optimization Recommendations
    recommendations_section = []
    if 'optimizationRecommendations' in insights_data:
        rec_data = insights_data['optimizationRecommendations']
        if isinstance(rec_data, dict):
            if 'narrativeImprovements' in rec_data and has_meaningful_value(rec_data['narrativeImprovements']):
                recommendations_section.append(f"**Narrative Improvements:** {rec_data['narrativeImprovements']}~~~")
            
            if 'engagementEnhancements' in rec_data and has_meaningful_value(rec_data['engagementEnhancements']):
                recommendations_section.append(f"**Engagement Ideas:** {rec_data['engagementEnhancements']}~~~")
            
            if 'cognitiveFlowOptimizations' in rec_data and has_meaningful_value(rec_data['cognitiveFlowOptimizations']):
                recommendations_section.append(f"**Flow Optimization:** {rec_data['cognitiveFlowOptimizations']}~~~")
    
    if recommendations_section:
        parts.append("~~~## 💡 Recommendations~~~")
        parts.extend(recommendations_section)
    
    # Growth Opportunities
    growth_section = []
    if 'competitiveEdge' in insights_data:
        comp_data = insights_data['competitiveEdge']
        if isinstance(comp_data, dict):
            if 'uniqueStrengths' in comp_data and has_meaningful_value(comp_data['uniqueStrengths']):
                strengths = comp_data['uniqueStrengths']
                if isinstance(strengths, list):
                    strengths_text = ", ".join(strengths)
                    growth_section.append(f"**Unique Strengths:** {strengths_text}~~~")
                else:
                    growth_section.append(f"**Unique Strengths:** {strengths}~~~")
            
            if 'growthVectors' in comp_data and has_meaningful_value(comp_data['growthVectors']):
                vectors = comp_data['growthVectors']
                if isinstance(vectors, list):
                    vectors_text = ", ".join(vectors)
                    growth_section.append(f"**Growth Opportunities:** {vectors_text}~~~")
                else:
                    growth_section.append(f"**Growth Opportunities:** {vectors}~~~")
    
    if 'suggestionsForNextVideos' in insights_data:
        next_videos = insights_data['suggestionsForNextVideos']
        if isinstance(next_videos, dict):
            if 'recommendedTopics' in next_videos and has_meaningful_value(next_videos['recommendedTopics']):
                topics = next_videos['recommendedTopics']
                if isinstance(topics, list):
                    growth_section.append("**Content Ideas:**~~~")
                    for topic in topics[:3]:  # Limit to top 3
                        growth_section.append(f"- {topic}~~~")
                else:
                    growth_section.append(f"**Content Ideas:** {topics}~~~")
    
    if growth_section:
        parts.append("~~~## 🚀 Growth Opportunities~~~")
        parts.extend(growth_section)
    
    # Engagement Triggers (if available and meaningful)
    if 'engagementTriggers' in insights_data and has_meaningful_value(insights_data['engagementTriggers']):
        parts.append("~~~## ⚡ Engagement Highlights~~~")
        triggers = insights_data['engagementTriggers']
        if isinstance(triggers, list):
            for trigger in triggers[:3]:  # Limit to top 3
                parts.append(f"- {trigger}~~~")
        else:
            parts.append(f"{triggers}~~~")
    
    # If no meaningful content was found, provide a basic analysis
    if len(parts) <= 1:  # Only title
        parts.append("Analysis completed, but limited data available for detailed insights.~~~")
        parts.append("~~~Try analyzing content with more engagement data for richer insights.~~~")
    
    # Join with empty strings since we're adding ~~~ explicitly
    result = "".join(parts)
    
    # Clean up any double delimiters and ensure proper spacing
    result = result.replace("~~~~~~~~~", "~~~~~~")
    result = result.strip()
    
    return result

def user_context_to_markdown(user_data: Dict, **kwargs) -> str:
    """
    Convert user/creator context data to markdown format for prompt injection.
    
    Args:
        user_data: User or creator data dictionary
        **kwargs: Additional configuration options
        
    Returns:
        Formatted markdown string
    """
    converter = MarkdownConverter(
        exclude_fields={'apiKey', 'password', 'secret', 'token', '_id'},
        compact_mode=True,
        include_timestamps=False,
        **kwargs
    )
    return converter.convert(user_data, title="User Context") 