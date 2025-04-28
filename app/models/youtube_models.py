from typing import List
from pydantic import BaseModel

class CommentAnalysis(BaseModel):
    """Analysis derived specifically from video comments."""
    commentSectionScore: int
    commentSectionScoreExplanation: str
    overallSentiment: int
    overallSentimentExplanation: str
    keyTakeaways: List[str]
    commonReactions: List[str]
    frequentWords: List[str]
    highPriority: List[str] # e.g., questions needing answers, urgent feedback
    questions: List[str]

class NarrativeAnalysis(BaseModel):
    """Analysis of the video's storytelling and structure."""
    narrativeScore: int
    narrativeScoreExplanation: str
    emotionalJourney: str
    storytellingTechniques: List[str]
    psychologicalHooks: List[str]
    pacingAndFlow: str

class OptimizationRecommendations(BaseModel):
    """Actionable suggestions for improving the video or future content."""
    narrativeImprovements: str
    engagementEnhancements: str
    cognitiveFlowOptimizations: str

class CompetitiveEdge(BaseModel):
    """Analysis of the video's unique positioning and potential."""
    uniqueStrengths: List[str]
    growthVectors: List[str] # Potential areas for expansion or related content
    audienceConnection: str # How well the video resonates with its target audience

class SuggestionsForNextVideos(BaseModel):
    """Ideas for subsequent video content based on the analysis."""
    recommendedTopics: List[str]
    potentialTitles: List[str]
    contentStyleEnhancements: str
    audienceTargeting: str
    innovationOpportunities: str

class YouTubeAnalysisResponse(BaseModel):
    """Defines the expected structure for the AI's analysis output."""
    mainTopics: List[str]
    contentType: str # e.g., Tutorial, Review, Vlog, Entertainment
    engagementTriggers: List[str] # Specific elements designed to engage viewers
    audienceReaction: CommentAnalysis
    narrativeAnalysis: NarrativeAnalysis
    optimizationRecommendations: OptimizationRecommendations
    competitiveEdge: CompetitiveEdge
    suggestionsForNextVideos: SuggestionsForNextVideos
    performanceScore: int # Overall score based on the analysis (e.g., 1-10)
    performanceScoreExplanation: str
