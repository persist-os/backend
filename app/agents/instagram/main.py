import sys
import os
import json
from dotenv import load_dotenv

# Add the project root to sys.path
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

import asyncio
from app.instagram_toolkit.instagram_api import fetch_user_data_and_media, fetch_comments_for_media
from app.agents.instagram.instagram_agent import InstagramAnalysisAgent

def print_analysis(analysis, title: str):
    print(f"\n=== {title} ===")
    # Try to parse as JSON/dict if possible
    if isinstance(analysis, str):
        try:
            analysis_dict = json.loads(analysis)
        except Exception:
            print(analysis)
            return
    else:
        analysis_dict = analysis

    if 'summary' in analysis_dict:
        print(f"\nSummary:\n{analysis_dict['summary']}\n")
    if 'sentiment_patterns' in analysis_dict:
        print("Sentiment Patterns:")
        for s in analysis_dict['sentiment_patterns']:
            print(f"  - {s}")
    if 'common_themes' in analysis_dict:
        print("\nCommon Themes:")
        for t in analysis_dict['common_themes']:
            print(f"  - {t}")
    if 'key_phrases' in analysis_dict:
        print("\nKey Phrases:")
        for k in analysis_dict['key_phrases']:
            print(f"  - {k}")
    if 'engagement_patterns' in analysis_dict:
        print("\nEngagement Patterns:")
        if analysis_dict['engagement_patterns']:
            for k, v in analysis_dict['engagement_patterns'].items():
                print(f"  {k}: {v}")
        else:
            print("  (No specific engagement patterns detected)")
    if 'profile_summary' in analysis_dict:
        print(f"\nProfile Summary:\n{analysis_dict['profile_summary']}")
    if 'engagement_insights' in analysis_dict:
        print("\nEngagement Insights:")
        for e in analysis_dict['engagement_insights']:
            print(f"  - {e}")
    if 'recommendations' in analysis_dict:
        print("\nRecommendations:")
        for r in analysis_dict['recommendations']:
            print(f"  - {r}")

def load_comments_file():
    """Load comments from ig_comments.txt (file-based for now)."""
    backend_agents_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "agents")
    full_path = os.path.join(backend_agents_dir, "ig_comments.txt")
    with open(full_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    # Support both {"comments": [...]} and {"data": [...]} keys
    return data.get("comments") or data.get("data") or []

def main():
    load_dotenv()
    ACCESS_TOKEN = os.environ.get("INSTAGRAM_ACCESS_TOKEN")
    if not ACCESS_TOKEN:
        raise RuntimeError("INSTAGRAM_ACCESS_TOKEN not set in .env file!")
    user_data, user_media = asyncio.run(fetch_user_data_and_media(ACCESS_TOKEN))
    # Add user_media to user_data for compatibility with the prompt
    user_data['user_media'] = user_media
    agent = InstagramAnalysisAgent()
    user_analysis = agent.analyze_user(user_data)
    print_analysis(user_analysis, "Instagram User & Media Analysis (Summary)")

    # --- Analyze comments ---
    # Option 1: Load comments from file (ig_comments.txt)
    comments = load_comments_file()
    comments_analysis = agent.analyze_comments(comments)
    print_analysis(comments_analysis, "Instagram Comments Analysis (Summary)")

    # Option 2: Fetch comments from API for a specific media ID (uncomment to use)
    # media_id = "YOUR_MEDIA_ID_HERE"
    # comments_api = asyncio.run(fetch_comments_for_media(ACCESS_TOKEN, media_id))
    # comments_analysis_api = agent.analyze_comments(comments_api)
    # print_analysis(comments_analysis_api, f"Instagram Comments Analysis for Media {media_id} (Summary)")

if __name__ == "__main__":
    main()
