import json
import asyncio
import os
import sys
import re
from typing import Dict, Any, List
import httpx

# Add the backend directory to the Python path
backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.append(backend_dir)

from google import genai
from agno.agent import Agent
from agno.models.google import Gemini
from app.utility.google_credentials import get_credentials
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from pydantic import BaseModel

class CommentAnalysis(BaseModel):
    """Model for comment analysis results."""
    sentiment_patterns: List[str]
    common_themes: List[str]
    engagement_patterns: Dict[str, Any]
    key_phrases: List[str]
    summary: str

class UserDataAnalysis(BaseModel):
    """Model for user data analysis results."""
    profile_summary: str
    engagement_insights: List[str]
    recommendations: List[str]
    summary: str

class SimpleInstagramAgent:
    """A simple agent for analyzing Instagram data."""
    def __init__(self):
        credentials = get_credentials()
        client = genai.Client(
            vertexai=True,
            project=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            credentials=credentials
        )
        self.gemini = Gemini(
            id="gemini-2.0-flash-exp",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        )
        self.agent = Agent(
            name="Instagram Analysis Agent",
            model=self.gemini,
            instructions="You are an expert at analyzing Instagram user and comment data for insights.",
            description="Analyzes Instagram user profile, media, and comments for insights.",
            debug_mode=False
        )

    def analyze_user(self, user_data, user_media):
        prompt = f"""
Analyze the following Instagram user profile and their media posts. Provide insights on:
- User's style, interests, and engagement
- Notable patterns in their posts
- Suggestions for content or engagement improvement

User Profile:
{json.dumps(user_data, indent=2)}

User Media:
{json.dumps(user_media, indent=2)}
"""
        response = self.agent.run(prompt)
        return response.content

    def analyze_comments(self, comments):
        prompt = f"""
Analyze the following Instagram comments. Provide insights on:
- Sentiment patterns
- Common themes
- Engagement patterns
- Key phrases
- Overall summary

Comments:
{json.dumps(comments, indent=2)}
"""
        response = self.agent.run(prompt)
        return response.content

async def fetch_instagram_user_data(access_token: str) -> (Dict[str, Any], List[Dict[str, Any]]):
    """Fetch user data and media from Instagram Graph API using a long-lived access token."""
    async with httpx.AsyncClient() as client:
        # Get user profile
        user_response = await client.get(
            "https://graph.instagram.com/me",
            params={
                "fields": "id,username,account_type,profile_picture_url,followers_count,follows_count,media_count",
                "access_token": access_token
            }
        )
        user_response.raise_for_status()
        user_data = user_response.json()

        # Get user media
        media_response = await client.get(
            "https://graph.instagram.com/me/media",
            params={
                "fields": "id,caption,media_type,media_url,permalink,thumbnail_url,username",
                "access_token": access_token
            }
        )
        media_response.raise_for_status()
        media_data = media_response.json().get("data", [])

    return user_data, media_data

def load_comments_file() -> List[Dict[str, Any]]:
    """Load comments from ig_comments.txt (still file-based for now)."""
    backend_agents_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "agents")
    full_path = os.path.join(backend_agents_dir, "ig_comments.txt")
    with open(full_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get("comments", [])

def print_analysis(analysis: dict, title: str):
    print(f"\n=== {title} ===")
    if 'summary' in analysis:
        print(f"\nSummary:\n{analysis['summary']}\n")
    if 'sentiment_patterns' in analysis:
        print("Sentiment Patterns:")
        for s in analysis['sentiment_patterns']:
            print(f"  - {s}")
    if 'common_themes' in analysis:
        print("\nCommon Themes:")
        for t in analysis['common_themes']:
            print(f"  - {t}")
    if 'key_phrases' in analysis:
        print("\nKey Phrases:")
        for k in analysis['key_phrases']:
            print(f"  - {k}")
    if 'engagement_patterns' in analysis:
        print("\nEngagement Patterns:")
        if analysis['engagement_patterns']:
            for k, v in analysis['engagement_patterns'].items():
                print(f"  {k}: {v}")
        else:
            print("  (No specific engagement patterns detected)")
    if 'profile_summary' in analysis:
        print(f"\nProfile Summary:\n{analysis['profile_summary']}")
    if 'engagement_insights' in analysis:
        print("\nEngagement Insights:")
        for e in analysis['engagement_insights']:
            print(f"  - {e}")
    if 'recommendations' in analysis:
        print("\nRecommendations:")
        for r in analysis['recommendations']:
            print(f"  - {r}")

def main():
    # --- HARDCODE YOUR LONG-LIVED ACCESS TOKEN HERE ---
    ACCESS_TOKEN = "IGAAQZAYdWYDAJBZAFA1amcyeUxUVEV0Wmh4bWpnSXgyYXBGMi1yamlRM0lyUXlvV1ozUmJmRE4tVHYwOVV1YmFqX2ZAsRkwxaXc2a25LUWJtRnFEdmhuRVdTRXRSNFZAhVG43NHRWeDVKbzlfN05xX3RPWW5R"

    # Fetch live user data and media
    user_data, user_media = asyncio.run(fetch_instagram_user_data(ACCESS_TOKEN))

    agent = SimpleInstagramAgent()

    print("\n=== Instagram User & Media Analysis (Live Data) ===\n")
    user_analysis = agent.analyze_user(user_data, user_media)
    print(user_analysis)  # Commented out to reduce output
    # print_analysis(user_analysis, "Instagram User & Media Analysis (Summary)")

    # Comments analysis (optional, still from file)
    comments = load_comments_file()
    print("\n=== Instagram Comments Analysis (From File) ===\n")
    comments_analysis = agent.analyze_comments(comments)
    print(comments_analysis)  # Commented out to reduce output
    # print_analysis(comments_analysis, "Instagram Comments Analysis (Summary)")

if __name__ == "__main__":
    main()