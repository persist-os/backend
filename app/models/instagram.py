from typing import List, Dict, Any
from pydantic import BaseModel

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
    key_phrases: List[str]
    summary: str