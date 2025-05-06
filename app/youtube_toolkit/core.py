from typing import Any, Dict
# Modularized: video ID parsing and helpers are in utils now

from agno.tools import Toolkit
from agno.utils.log import logger

from app.youtube_toolkit.credentials import get_youtube_credentials
from app.youtube_toolkit.comments import fetch_comments
from app.youtube_toolkit.captions import fetch_captions
from app.youtube_toolkit.analytics import fetch_video_analytics, fetch_public_video_stats
from app.youtube_toolkit.channel import fetch_all_channel_videos
from app.agents.youtube.utils import get_video_id_from_url

class YoutubeToolkit(Toolkit):
    """
    A toolkit for interacting with the YouTube Data API v3 and YouTube Analytics API v2.

    Provides methods to fetch video comments, captions, public statistics,
    and private analytics data using user-specific credentials obtained via Convex.

    Requires the following environment variables to be set:
        - YOUTUBE_CLIENT_ID: Your Google Cloud project's OAuth 2.0 Client ID.
        - YOUTUBE_CLIENT_SECRET: Your Google Cloud project's OAuth 2.0 Client Secret.

    Requires the user to have authenticated via OAuth with the necessary scopes:
        - https://www.googleapis.com/auth/youtube.force-ssl (for Data API: comments, captions, public stats)
        - https://www.googleapis.com/auth/yt-analytics.readonly (for Analytics API: private stats)
    """
    def __init__(self):
        """Initializes the YoutubeToolkit and registers its methods."""
        super().__init__(name="youtube_toolkit")
        self._credentials_cache = {}  # user_id -> Credentials
        self.register(self.get_comments)
        self.register(self.test_toolkit)
        self.register(self.get_captions)
        self.register(self.get_video_analytics)
        self.register(self.get_public_video_stats)
        self.register(self.fetch_all_channel_videos)

    def fetch_all_channel_videos(self, user_id: str, max_results: int = 50):
        """
        Return all video URLs for a user's channel using their credentials.
        Returns a list of URLs or an error string.
        """
        credentials = self._get_cached_credentials(user_id)
        if not credentials:
            return f"Error: No credentials found for user {user_id}"
        return fetch_all_channel_videos(credentials, user_id, max_results)

    def _get_cached_credentials(self, user_id: str):
        if user_id in self._credentials_cache:
            return self._credentials_cache[user_id]
        creds = get_youtube_credentials(user_id)
        self._credentials_cache[user_id] = creds
        return creds

    # Video ID extraction is now in utils.py as get_video_id_from_url(url).
    def get_comments(self, url: str, user_id: str, max_results: int = 30) -> str:
        video_id = get_video_id_from_url(url)
        if not video_id:
            return "Error: Invalid YouTube URL provided."
        credentials = self._get_cached_credentials(user_id)
        return fetch_comments(credentials, video_id, url, max_results=max_results)

    def get_captions(self, url: str, user_id: str) -> str:
        video_id = get_video_id_from_url(url)
        if not video_id:
            return "Error: Invalid YouTube URL provided."
        credentials = self._get_cached_credentials(user_id)
        return fetch_captions(credentials, video_id, url)


    def get_video_analytics(self, url: str, user_id: str) -> str:
        video_id = get_video_id_from_url(url)
        if not video_id:
            return "Error: Invalid YouTube URL provided."
        credentials = self._get_cached_credentials(user_id)
        return fetch_video_analytics(credentials, video_id, url, user_id)


    def get_public_video_stats(self, url: str, user_id: str) -> str:
        video_id = get_video_id_from_url(url)
        if not video_id:
            return "Error: Invalid YouTube URL provided."
        credentials = self._get_cached_credentials(user_id)
        return fetch_public_video_stats(credentials, video_id, url)

    def test_toolkit(self, user_id: str) -> Dict[str, Any]:
        """
        Runs a series of tests against the toolkit's public methods.

        Uses a predefined test video URL and the provided user_id to call
        get_comments, get_captions, get_public_video_stats, and get_video_analytics.
        Logs results and returns a summary dictionary.

        Args:
            user_id: The Convex user ID with linked YouTube credentials to use for testing.

        Returns:
            A dictionary containing the test results, including overall status
            and details for each function call.
        """
        # Consider making the test URL configurable or using multiple URLs
        test_url = "https://www.youtube.com/watch?v=hWpUNxVcpWk"
        logger.info(f"Starting YouTube toolkit test for user: {user_id} with URL: {test_url}")

        results = {
            "user_id": user_id,
            "test_url": test_url,
            "status": "error", # Default to error until success is proven
            "details": {}
        }
        success_count = 0
        test_count = 0

        # --- Test get_comments ---
        test_count += 1
        try:
            logger.info("Testing get_comments...")
            comments_str = self.get_comments(test_url, user_id, max_results=5)
            if "Error fetching comments:" in comments_str:
                 raise RuntimeError(comments_str) # Treat returned errors as exceptions here
            results["details"]["get_comments"] = {"status": "success", "output_preview": comments_str[:200] + "..."}
            logger.info("get_comments test successful.")
            success_count += 1
        except Exception as e:
            error_msg = f"get_comments failed: {str(e)}"
            results["details"]["get_comments"] = {"status": "error", "message": error_msg}
            logger.error(error_msg)

        # --- Test get_captions ---
        test_count += 1
        try:
            logger.info("Testing get_captions...")
            captions_str = self.get_captions(test_url, user_id)
            if "Error fetching captions:" in captions_str or "No captions found" in captions_str or "Captions are disabled" in captions_str:
                 # Treat known non-error but non-success states appropriately
                 if "No captions found" in captions_str or "Captions are disabled" in captions_str:
                     results["details"]["get_captions"] = {"status": "warning", "message": captions_str, "output_preview": ""}
                     logger.warning(f"get_captions test completed: {captions_str}")
                 else: # Actual error
                     raise RuntimeError(captions_str)
            else:
                results["details"]["get_captions"] = {"status": "success", "output_preview": captions_str[:200] + "..."}
                logger.info("get_captions test successful.")
                success_count += 1
        except Exception as e:
            error_msg = f"get_captions failed: {str(e)}"
            results["details"]["get_captions"] = {"status": "error", "message": error_msg}
            logger.error(error_msg)

        # --- Test get_public_video_stats ---
        test_count += 1
        try:
            logger.info("Testing get_public_video_stats...")
            stats_str = self.get_public_video_stats(test_url, user_id)
            if "Error fetching public video stats:" in stats_str or "Error: Video not found" in stats_str:
                 raise RuntimeError(stats_str)
            results["details"]["get_public_video_stats"] = {"status": "success", "output": stats_str}
            logger.info("get_public_video_stats test successful.")
            success_count += 1
        except Exception as e:
            error_msg = f"get_public_video_stats failed: {str(e)}"
            results["details"]["get_public_video_stats"] = {"status": "error", "message": error_msg}
            logger.error(error_msg)

        # --- Test get_video_analytics ---
        test_count += 1
        try:
            logger.info("Testing get_video_analytics (may require ownership/permissions)...")
            analytics_str = self.get_video_analytics(test_url, user_id)
            # Check for expected non-success messages (permissions, no data) vs actual errors
            if "Error fetching analytics:" in analytics_str or "No analytics data found" in analytics_str:
                 status = "warning"
                 message = "Analytics API returned expected non-success message (likely permission/ownership issue or no data)."
                 logger.warning(f"get_video_analytics test completed: {message} Output: {analytics_str}")
                 # Don't increment success_count for warnings, but don't mark as outright error unless it's unexpected
            else:
                 status = "success"
                 message = "Analytics data retrieved successfully."
                 logger.info("get_video_analytics test successful.")
                 success_count += 1 # Count actual success
            results["details"]["get_video_analytics"] = {"status": status, "message": message, "output": analytics_str}

        except Exception as e:
            # This catches errors during the call itself (e.g., credential failure)
            error_msg = f"get_video_analytics failed: {str(e)}"
            results["details"]["get_video_analytics"] = {"status": "error", "message": error_msg}
            logger.error(error_msg)

        # --- Test fetch_all_channel_videos ---
        test_count += 1
        try:
            logger.info("Testing fetch_all_channel_videos...")
            videos_result = self.fetch_all_channel_videos(user_id)
            if isinstance(videos_result, str) and videos_result.startswith("Error"):
                raise RuntimeError(videos_result)
            if not isinstance(videos_result, list):
                raise RuntimeError(f"Unexpected result type: {type(videos_result)}")
            if videos_result and not all(url.startswith("https://www.youtube.com/watch?v=") for url in videos_result):
                raise RuntimeError("Returned list does not contain valid YouTube video URLs.")
            results["details"]["fetch_all_channel_videos"] = {"status": "success", "output": videos_result}
            logger.info("fetch_all_channel_videos test successful.")
            success_count += 1
        except Exception as e:
            error_msg = f"fetch_all_channel_videos failed: {str(e)}"
            results["details"]["fetch_all_channel_videos"] = {"status": "error", "message": error_msg}
            logger.error(error_msg)


        # Determine overall status
        if success_count == test_count:
            results["status"] = "success"
        elif success_count > 0 or any(d.get("status") == "warning" for d in results["details"].values()):
             # Consider partial success if at least one worked OR if there were only warnings/successes
             results["status"] = "partial"
        else:
            results["status"] = "error" # Only errors occurred

        logger.info(f"YouTube toolkit test completed. Overall status: {results['status']} ({success_count}/{test_count} successful, {len(results['details']) - success_count - list(results['details'].values()).count({'status': 'error'})} warnings)")

        return results


if __name__ == "__main__":
    # Hardcoded user ID for simplified testing via direct script execution
    test_user_id = "j2iWeVf1rAgG50kz2vlMfdRSMAK2"

    print(f"Initializing YouTube Toolkit...")
    toolkit = YoutubeToolkit()

    print(f"\nRunning YouTube Toolkit Test for hardcoded user: {test_user_id}...")
    test_results = toolkit.test_toolkit(user_id=test_user_id)

    # --- Pretty Print Test Results ---
    print("\n--- YouTube Toolkit Test Results ---")
    print(f"Overall Status: {test_results['status']}")
    print(f"User ID Tested: {test_results['user_id']}")
    print(f"Test Video URL: {test_results['test_url']}")
    print("\nFunction Call Details:")
    print("----------------------------------------")
    for func_name, detail in test_results['details'].items():
        print(f"  Function: {func_name}")
        print(f"    Status: {detail['status'].upper()}")
        if "message" in detail and detail["message"]:
            print(f"    Message: {detail['message']}")
        if "output_preview" in detail and detail["output_preview"]:
            print(f"    Output Preview: {detail['output_preview']}")
        if "output" in detail and detail["output"]:
             # Indent multi-line output for clarity
             output_lines = detail['output'].splitlines()
             print(f"    Output:")
             for line in output_lines:
                 print(f"      {line}")
        print("----------------------------------------")

    print("Test finished.")