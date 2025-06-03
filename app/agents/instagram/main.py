import sys
import os
import json
from dotenv import load_dotenv

# Add the project root to sys.path
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

import asyncio
from app.agents.instagram.runner import run_agent
from app.models.instagram_models import UserDataAnalysis, CommentAnalysis, MediaDataAnalysis

def print_analysis(analysis, title: str):
    print(f"\n=== {title} ===")

    if isinstance(analysis, UserDataAnalysis):
        print(f"\nProfile Summary:\n{analysis.profile_summary}")
        print(f"\nEngagement Insights:\n" + "\n".join(f"  - {e}" for e in analysis.engagement_insights))
        print(f"\nRecommendations:\n" + "\n".join(f"  - {r}" for r in analysis.recommendations))
        print(f"\nSummary:\n{analysis.summary}")
    elif isinstance(analysis, CommentAnalysis):
        print(f"\nSentiment Patterns:\n" + "\n".join(f"  - {s}" for s in analysis.sentiment_patterns))
        print(f"\nCommon Themes:\n" + "\n".join(f"  - {t}" for t in analysis.common_themes))
        print("\nEngagement Patterns:")
        if analysis.engagement_patterns:
            for k, v in analysis.engagement_patterns.items():
                print(f"  {k}: {v}")
        else:
            print("  (No specific engagement patterns detected)")
        print(f"\nKey Phrases:\n" + "\n".join(f"  - {k}" for k in analysis.key_phrases))
        print(f"\nSummary:\n{analysis.summary}")
    elif isinstance(analysis, MediaDataAnalysis):
        print(f"\nContent Themes:\n" + "\n".join(f"  - {t}" for t in analysis.content_themes))
        print("\nEngagement Patterns:")
        if analysis.engagement_patterns:
            for k, v in analysis.engagement_patterns.items():
                print(f"  {k}: {v}")
        else:
            print("  (No specific engagement patterns detected)")
        print(f"\nKey Phrases:\n" + "\n".join(f"  - {k}" for k in analysis.key_phrases))
        print(f"\nSummary:\n{analysis.summary}")
    else:
        print(f"Unsupported analysis type: {type(analysis)}")


def main():
    load_dotenv()
    ACCESS_TOKEN = os.environ.get("INSTAGRAM_ACCESS_TOKEN")
    if not ACCESS_TOKEN:
        raise RuntimeError("INSTAGRAM_ACCESS_TOKEN not set in .env file!")

    media_id = "ig_comments.txt"  # Replace with a valid media ID

    # Pass ACCESS_TOKEN explicitly to all agent runs
    user_analysis = asyncio.run(run_agent("user", ACCESS_TOKEN))
    print_analysis(user_analysis, "Instagram User (Summary)")

    # --- Analyze comments ---
    # Option 1: Load comments from file (ig_comments.txt)
    # comments_file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ig_comments.txt")
    # comments = load_comments_from_file(comments_file_path)
    if media_id == "ig_comments.txt":
        comments_analysis = asyncio.run(run_agent("comments", media_id, ACCESS_TOKEN))
        print_analysis(comments_analysis, "Instagram Comments Analysis (Summary)")
    else:
        print("No comments to analyze")

    media_analysis = asyncio.run(run_agent("media", ACCESS_TOKEN))
    print_analysis(media_analysis, "Instagram Media Analysis (Summary)")

    # Option 2: Fetch comments from API for a specific media ID (uncomment to use)
    # media_id = "YOUR_MEDIA_ID_HERE"
    # comments_api = asyncio.run(fetch_comments_for_media(media_id, ACCESS_TOKEN))
    # comments_analysis_api = agent.analyze_comments(comments_api)
    # print_analysis(comments_analysis_api, f"Instagram Comments Analysis for Media {media_id} (Summary)")


if __name__ == "__main__":
    main()
