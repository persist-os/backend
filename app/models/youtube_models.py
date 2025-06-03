from typing import List
from pydantic import BaseModel, Field

class YouTubeAnalysisResponse(BaseModel):
    """Flat response model for Gemini compatibility. All lists are primitive types, all nested objects are flattened."""
    # Main topics and content type
    mainTopics: List[str] = Field(default_factory=list, description="Main topics covered in the video")
    contentType: str = Field(description="Type of content, e.g., Tutorial, Review, Vlog, Entertainment")
    engagementTriggers: List[str] = Field(default_factory=list, description="Specific elements designed to engage viewers")
    performanceScore: int = Field(description="Overall score based on the analysis (e.g., 1-10)")
    performanceScoreExplanation: str = Field(description="Explanation of the performance score")

    # CommentAnalysis fields (flattened)
    commentSectionScore: int = Field(description="Score rating the comment section quality")
    commentSectionScoreExplanation: str = Field(description="Explanation of the comment section score")
    overallSentiment: int = Field(description="Overall sentiment score of comments")
    overallSentimentExplanation: str = Field(description="Explanation of the overall sentiment")
    comment_keyTakeaways: List[str] = Field(default_factory=list, description="Key takeaways from comments")
    comment_commonReactions: List[str] = Field(default_factory=list, description="Common reactions in comments")
    comment_frequentWords: List[str] = Field(default_factory=list, description="Frequently used words in comments")
    comment_highPriority: List[str] = Field(default_factory=list, description="High priority items from comments, e.g., questions needing answers, urgent feedback")
    comment_questions: List[str] = Field(default_factory=list, description="Questions found in comments")

    # NarrativeAnalysis fields (flattened)
    narrativeScore: int = Field(description="Score rating the narrative quality")
    narrativeScoreExplanation: str = Field(description="Explanation of the narrative score")
    emotionalJourney: str = Field(description="Description of the emotional journey in the video")
    narrative_storytellingTechniques: List[str] = Field(default_factory=list, description="Storytelling techniques used")
    narrative_psychologicalHooks: List[str] = Field(default_factory=list, description="Psychological hooks used to engage viewers")
    pacingAndFlow: str = Field(description="Analysis of pacing and flow")

    # OptimizationRecommendations fields (flattened)
    narrativeImprovements: str = Field(description="Suggestions for narrative improvements")
    engagementEnhancements: str = Field(description="Suggestions for engagement enhancements")
    cognitiveFlowOptimizations: str = Field(description="Suggestions for cognitive flow optimizations")

    # CompetitiveEdge fields (flattened)
    uniqueStrengths: List[str] = Field(default_factory=list, description="Unique strengths of the video")
    growthVectors: List[str] = Field(default_factory=list, description="Potential areas for expansion or related content")
    audienceConnection: str = Field(description="How well the video resonates with its target audience")

    # SuggestionsForNextVideos fields (flattened)
    recommendedTopics: List[str] = Field(default_factory=list, description="Recommended topics for future videos")
    potentialTitles: List[str] = Field(default_factory=list, description="Potential titles for future videos")
    contentStyleEnhancements: str = Field(description="Suggestions for content style enhancements")
    audienceTargeting: str = Field(description="Suggestions for audience targeting")
    innovationOpportunities: str = Field(description="Innovation opportunities for content")
