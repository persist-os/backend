from typing import List
from pydantic import BaseModel, Field

class CommentAnalysis(BaseModel):
    """Analysis derived specifically from video comments."""
    commentSectionScore: int = Field(description="Score rating the comment section quality")
    commentSectionScoreExplanation: str = Field(description="Explanation of the comment section score")
    overallSentiment: int = Field(description="Overall sentiment score of comments")
    overallSentimentExplanation: str = Field(description="Explanation of the overall sentiment")
    keyTakeaways: List[str] = Field(default_factory=list, description="Key takeaways from comments")
    commonReactions: List[str] = Field(default_factory=list, description="Common reactions in comments")
    frequentWords: List[str] = Field(default_factory=list, description="Frequently used words in comments")
    highPriority: List[str] = Field(default_factory=list, description="High priority items from comments, e.g., questions needing answers, urgent feedback")
    questions: List[str] = Field(default_factory=list, description="Questions found in comments")

class NarrativeAnalysis(BaseModel):
    """Analysis of the video's storytelling and structure."""
    narrativeScore: int = Field(description="Score rating the narrative quality")
    narrativeScoreExplanation: str = Field(description="Explanation of the narrative score")
    emotionalJourney: str = Field(description="Description of the emotional journey in the video")
    storytellingTechniques: List[str] = Field(default_factory=list, description="Storytelling techniques used")
    psychologicalHooks: List[str] = Field(default_factory=list, description="Psychological hooks used to engage viewers")
    pacingAndFlow: str = Field(description="Analysis of pacing and flow")

class OptimizationRecommendations(BaseModel):
    """Actionable suggestions for improving the video or future content."""
    narrativeImprovements: str = Field(description="Suggestions for narrative improvements")
    engagementEnhancements: str = Field(description="Suggestions for engagement enhancements")
    cognitiveFlowOptimizations: str = Field(description="Suggestions for cognitive flow optimizations")

class CompetitiveEdge(BaseModel):
    """Analysis of the video's unique positioning and potential."""
    uniqueStrengths: List[str] = Field(default_factory=list, description="Unique strengths of the video")
    growthVectors: List[str] = Field(default_factory=list, description="Potential areas for expansion or related content")
    audienceConnection: str = Field(description="How well the video resonates with its target audience")

class SuggestionsForNextVideos(BaseModel):
    """Ideas for subsequent video content based on the analysis."""
    recommendedTopics: List[str] = Field(default_factory=list, description="Recommended topics for future videos")
    potentialTitles: List[str] = Field(default_factory=list, description="Potential titles for future videos")
    contentStyleEnhancements: str = Field(description="Suggestions for content style enhancements")
    audienceTargeting: str = Field(description="Suggestions for audience targeting")
    innovationOpportunities: str = Field(description="Innovation opportunities for content")

class YouTubeAnalysisResponse(BaseModel):
    """Defines the expected structure for the AI's analysis output."""
    mainTopics: List[str] = Field(default_factory=list, description="Main topics covered in the video")
    contentType: str = Field(description="Type of content, e.g., Tutorial, Review, Vlog, Entertainment")
    engagementTriggers: List[str] = Field(default_factory=list, description="Specific elements designed to engage viewers")
    audienceReaction: CommentAnalysis = Field(description="Analysis of audience reaction from comments")
    narrativeAnalysis: NarrativeAnalysis = Field(description="Analysis of the video's narrative structure")
    optimizationRecommendations: OptimizationRecommendations = Field(description="Recommendations for optimization")
    competitiveEdge: CompetitiveEdge = Field(description="Analysis of competitive positioning")
    suggestionsForNextVideos: SuggestionsForNextVideos = Field(description="Suggestions for future video content")
    performanceScore: int = Field(description="Overall performance score based on the analysis (e.g., 1-10)")
    performanceScoreExplanation: str = Field(description="Explanation of the performance score")
