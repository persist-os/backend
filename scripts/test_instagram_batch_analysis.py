import os
import sys
from dotenv import load_dotenv

# Ensure the backend root is in sys.path for module imports
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.convex_toolkit.api.insta_convex import get_all_instagram_posts, store_instagram_post_analysis
from app.agents.instagram.instagram_post import analyze_instagram_post
from app.agents.instagram.batch_analysis import analyze_post_batch, format_insights_for_display

# Load environment variables from .env
load_dotenv()

# Get defaults from environment
DEFAULT_USER_ID = os.getenv("TEST_USER_ID")
DEFAULT_IG_ID = os.getenv("TEST_IG_ID")

# You can change these for your test user/account
MAX_POSTS = 10

async def run_local_batch_analysis(user_id, instagram_account_id, max_posts=MAX_POSTS):
    print(f"Fetching posts for user {user_id}...")
    posts_response = await get_all_instagram_posts(user_id)
    if not posts_response.get("success"):
        print(f"Failed to fetch posts: {posts_response.get('error')}")
        return
    posts_data = posts_response.get("data", [])
    if not posts_data:
        print("No Instagram posts found.")
        return
    # Handle case where posts_data might be wrapped in additional structure
    if isinstance(posts_data, dict) and "data" in posts_data:
        posts_data = posts_data["data"]
    elif isinstance(posts_data, dict) and not isinstance(posts_data, list):
        print(f"Invalid posts data structure - got dict with keys: {list(posts_data.keys())}")
        return
    if not isinstance(posts_data, list):
        print(f"Invalid posts data structure - expected list, got {type(posts_data)}")
        return
    posts_list = posts_data
    posts_to_process = posts_list[:max_posts]
    analyses_list = []
    for i, post in enumerate(posts_to_process):
        if not isinstance(post, dict):
            print(f"Skipping non-dict post at index {i}: {post}")
            continue
        post_id = post.get('postId', f'unknown_post_{i}')
        analysis_data = post.get('analysis', {})
        post_data = post.get('data', {})
        if analysis_data:
            formatted = {"id": post_id, "data": post_data, "analysis": analysis_data}
            analyses_list.append(formatted)
        else:
            if not post_data or not isinstance(post_data, dict):
                print(f"Skipping post {post_id}: no valid data.")
                continue
            print(f"Analyzing post {post_id}...")
            analysis = await analyze_instagram_post(post_data=post_data)
            if analysis:
                try:
                    analysis_to_store = {"analysis": analysis.__dict__, "markdown": analysis.format_for_display()}
                    await store_instagram_post_analysis(user_id, post_id, analysis_to_store)
                except Exception as e:
                    print(f"Warning: Failed to store analysis for post {post_id}: {e}")
                formatted = {"id": post_id, "data": post_data, "analysis": analysis.__dict__}
                analyses_list.append(formatted)
            else:
                print(f"Failed to analyze post {post_id}.")
    if not analyses_list:
        print("No posts could be analyzed.")
        return
    print(f"Running batch analysis on {len(analyses_list)} posts...")
    batch_insights = analyze_post_batch(analyses=analyses_list)
    if not batch_insights:
        print("Batch analysis agent returned no insights.")
        return
    insights_array = format_insights_for_display(batch_insights)
    print("\n=== Batch Analysis Results ===\n")
    for insight in insights_array:
        print(insight)
        print("\n---\n")

if __name__ == "__main__":
    # Parse CLI args or use env defaults
    user_id = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_USER_ID
    instagram_account_id = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_IG_ID
    max_posts = int(sys.argv[3]) if len(sys.argv) > 3 else MAX_POSTS
    import asyncio
    asyncio.run(run_local_batch_analysis(user_id, instagram_account_id, max_posts)) 