""" Youtube agent for analyzing YouTube comments and providing helpful insights for content creators

This agent runs an in depth analysis on the comments on any given YouTube video and provides insights for content creators.

It uses a custom tool that provides the comments upon running the agent.

"""

import os
from google import genai
from app.utility.google_credentials import get_credentials
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from agno.agent import Agent
from agno.models.google import Gemini

from app.youtube_toolkit import YoutubeToolkit
from app.utility import (
    load_prompt
)

youtube_toolkit = YoutubeToolkit()

from pydantic import BaseModel
from typing import List

class QuantitativeMetrics(BaseModel):
    comment_section_score: int  # Score from 0 to 100 reflecting overall engagement and discussion health
    comment_section_score_explanation: str  # 2-3 sentence explanation detailing engagement volume, sentiment balance, and thematic diversity

class SentimentAnalysis(BaseModel):
    overall_sentiment: int  # Value from 0 (very negative) to 100 (very positive)
    overall_sentiment_explanation: str  # 2-3 sentence explanation evaluating the emotional tone and feedback balance

class NarrativeTrends(BaseModel):
    key_takeaways: List[str]  # Most frequent insights, praises, criticisms, and recurring themes
    emerging_storylines: List[str]  # Narrative threads and evolving conversation themes
    missed_opportunities: List[str]  # Overlooked topics or suggestions that could enhance content relevance

class EmotionalDynamics(BaseModel):
    common_emotional_reactions: List[str]  # Frequent emotional responses (e.g., excitement, frustration, empathy)
    emotional_intensity_and_fluctuations: str  # Analysis of peaks and valleys in emotional responses
    underlying_viewer_motivations: str  # Hidden psychological drivers behind the comments

class LinguisticPatterns(BaseModel):
    frequent_words_and_phrases: List[str]  # Most common words, phrases, or hashtags that indicate trending topics
    language_nuances: str  # Analysis of slang, humor, and cultural references reflecting community identity
    communication_gaps: str  # Recurring misinterpretations or confusing language indicating where clarity is needed

class HighPriorityFeedbackItem(BaseModel):
    comment: str  # The actual comment text
    explanation: str  # 1-2 sentence explanation why this comment is critical (e.g., potential viral impact, significant feedback)

class PriorityFeedback(BaseModel):
    high_priority_comments: List[HighPriorityFeedbackItem]  # List of comments that require immediate attention
    actionable_critiques: List[str]  # Specific feedback directly suggesting changes or improvements

class ViewerEngagementOpportunities(BaseModel):
    viewer_questions: List[str]  # Comprehensive list of viewer questions for future content (excluding high priority items)
    content_suggestions: List[str]  # Viewer suggestions for content improvements or topic expansions
    community_building_initiatives: List[str]  # Ideas for fostering deeper community engagement and interaction

class StrategicRecommendations(BaseModel):
    response_strategy: str  # Detailed advice on addressing high priority feedback and clarifying misunderstandings
    future_content_roadmap: str  # Recommendations for new content ideas or series based on emerging trends and viewer interests
    community_engagement: str  # Strategies for nurturing a more engaged and loyal community

class CommentAnalysis(BaseModel):
    quantitative_metrics: QuantitativeMetrics
    sentiment_analysis: SentimentAnalysis
    narrative_trends: NarrativeTrends
    emotional_dynamics: EmotionalDynamics
    linguistic_patterns: LinguisticPatterns
    priority_feedback: PriorityFeedback
    viewer_engagement_opportunities: ViewerEngagementOpportunities
    strategic_recommendations: StrategicRecommendations


def load_youtube_prompts():
    """Load the required prompts for the YouTube agent."""
    required_prompts = ['description', 'instructions']
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"youtube_comments/{prompt_name}")
            print(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found in /app/prompts/youtube/")
            raise
    return prompts


def create_youtube_comment_agent(prompts):
    """
    Create a Youtube comment agent with the given prompts.

    Args:
        prompts (dict): A dictionary of prompts to use for the agent

    Returns:
        Agent: A new Youtube comment agent
    """
    # Initialize Gemini Client
    credentials = get_credentials()
    client = genai.Client(
        vertexai=True,
        project=GOOGLE_PROJECT_ID, # Use config value
        location=GOOGLE_LOCATION,  # Use config value
        credentials=credentials
    )

    agent = Agent(
        name="Youtube Comment Agent",
        # Initialize Gemini model directly in the agent constructor
        model=Gemini(
            id="gemini-2.0-flash-exp", # Use the model name directly
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID, # Pass project ID from config
            location=GOOGLE_LOCATION,   # Pass location from config
            client=client            # Pass the initialized client
        ),
        # model=gemini_model, # Use the configured Gemini model - replaced above
        instructions=prompts['instructions'],
        description=prompts['description'],
        response_model=CommentAnalysis,
        parse_response=True,
        debug_mode=True
    )

    return agent

def main():
    # Load prompts and create agent
    prompts = load_youtube_prompts()
    agent = create_youtube_comment_agent(prompts)

    video_url = "https://youtu.be/mepmOKuUxdA"
    test_user_id = "jK1kZhEM1ATjSiF9HPRPoM2Zhdu1"  
    print(f"\nAnalyzing video: {video_url} for user: {test_user_id}")

    # Fetch comments using the updated toolkit method, which requires a user_id
    comments = youtube_toolkit.get_comments(url=video_url, user_id=test_user_id, max_results=50)
    
    captions = youtube_toolkit.get_captions(url=video_url, user_id=test_user_id)
    print(f"\nCaptions: {captions}")

    try:
        agent.run(
            f"Analyze these comments and captions, return json: comments: {comments} and captions {captions}",
            stream=True,

        )

    except Exception as e:
        print(f"Error analyzing video: {str(e)}")


if __name__ == "__main__":
    main()

