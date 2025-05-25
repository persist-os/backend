from typing import List, Dict, Any, Union
from pydantic import BaseModel, Field

class CommentAnalysis(BaseModel):
    sentiment_patterns: List[str]
    common_themes: List[str]
    engagement_patterns: Dict[str, Any]
    key_phrases: List[str]
    summary: str

class UserDataAnalysis(BaseModel):
    profile_summary: str
    engagement_insights: List[str]
    recommendations: List[str]
    summary: str

class MediaDataAnalysis(BaseModel):
    content_themes: List[str]
    engagement_patterns: Dict[str, Any]
    key_phrases: Union[List[str], Dict[str, List[str]]] = Field(
        description="List of key phrases or dictionary with categorized phrases"
    )
    summary: str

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