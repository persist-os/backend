"""
YouTube Agent CLI entry point and test runner.

Allows local testing of the YouTube agent pipeline by running a sample analysis and printing results. Not used in production.
"""
import json
from app.agents.youtube.runner import run_youtube_agent

def main():
    """
    Runs a test YouTube agent analysis on a sample video and prints the result.
    """
    test_video_url = "https://www.youtube.com/watch?v=hWpUNxVcpWk"
    test_user_id = "jK1kZhEM1ATjSiF9HPRPoM2Zhdu1"
    result = run_youtube_agent(video_url=test_video_url, user_id=test_user_id)
    print("\n--- YouTube Agent Test Result ---")
    print(json.dumps(result, indent=2))
    if "error" in result:
        print("\n⚠️ Test run completed with errors.")
    elif "storage_error" in result:
        print("\n⚠️ Test run completed, but failed to store results.")
    else:
        print("\n✅ Test run completed successfully.")

if __name__ == "__main__":
    main()
