""" Youtube agent for analyzing YouTube videos and providing insights.

This agent analyzes Youtube videos and provides insights.

It uses the built in Agno tools for Youtube transcripts and a custom tool for getting Youtube comments.

The agent uses the OpenAI GPT-4 model for generating responses (Cannot be used with lower models, gets confused).

"""

from app.utility import (
    load_prompt
)
from agno.models.groq import Groq
from app.config import GROQ_API_KEY, OPENAI_API_KEY
from agno.agent import Agent
from agno.models.openai import OpenAIChat
from agno.tools.youtube import YouTubeTools
from agno.models.openai import OpenAIChat

from typing import List, Optional
from app.youtube_comment_toolkit import YouTubeCommentTools
from pydantic import BaseModel

class CommentAnalysis(BaseModel):
    commentSectionScore: int
    commentSectionScoreExplanation: str
    overallSentiment: int
    overallSentimentExplanation: str
    keyTakeaways: List[str]
    commonReactions: List[str]
    frequentWords: List[str]
    highPriority: List[str]
    questions: List[str]

class NarrativeAnalysis(BaseModel):
    narrativeScore: int
    narrativeScoreExplanation: str
    emotionalJourney: str
    storytellingTechniques: List[str]
    psychologicalHooks: List[str]
    pacingAndFlow: str

class OptimizationRecommendations(BaseModel):
    narrativeImprovements: str
    engagementEnhancements: str
    cognitiveFlowOptimizations: str

class CompetitiveEdge(BaseModel):
    uniqueStrengths: List[str]
    growthVectors: List[str]
    audienceConnection: str

class SuggestionsForNextVideos(BaseModel):
    recommendedTopics: List[str]
    potentialTitles: List[str]
    contentStyleEnhancements: str
    audienceTargeting: str
    innovationOpportunities: str

class YouTubeAnalysisResponse(BaseModel):
    mainTopics: List[str]
    contentType: str
    engagementTriggers: List[str]
    audienceReaction: CommentAnalysis
    narrativeAnalysis: NarrativeAnalysis
    optimizationRecommendations: OptimizationRecommendations
    competitiveEdge: CompetitiveEdge
    suggestionsForNextVideos: SuggestionsForNextVideos
    performanceScore: int
    performanceScoreExplanation: str


def load_youtube_prompts():
    """Load the required prompts for the YouTube agent."""
    required_prompts = ['description', 'instructions']
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"youtube/{prompt_name}")
            print(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found in /app/prompts/youtube/")
            raise
    return prompts


def create_youtube_agent(prompts):
    """Create and configure the YouTube agent."""
    return Agent(
        name="YouTube Agent",
        model=OpenAIChat(
            id="gpt-4o",
            api_key=OPENAI_API_KEY
        ),
        tools=[YouTubeTools(), YouTubeCommentTools()],
        show_tool_calls=True,
        description=prompts['description'],
        instructions=prompts['instructions'],
        add_datetime_to_instructions=True,
        response_model=YouTubeAnalysisResponse,
        parse_response=True,
        structured_outputs=True,
        debug_mode=True
    )


def main():
    # Load prompts and create agent
    prompts = load_youtube_prompts()
    agent = create_youtube_agent(prompts)

    video_url = "https://youtu.be/UIVADiGfwWc"
    print(f"\nAnalyzing video: {video_url}")

    try:
        # Use the agent to analyze with streaming
        agent.run(
            f"Analyze this video: {video_url}",
            stream=True
        )

    except Exception as e:
        print(f"Error analyzing video: {str(e)}")


if __name__ == "__main__":
    main()
