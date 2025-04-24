import json
import os
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urlparse
from datetime import datetime, timedelta, timezone

from agno.tools import Toolkit
from agno.utils.log import logger
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from googleapiclient.errors import HttpError

from app.convex_toolkit.api.youtube_convex import get_youtube_token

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
        self.register(self.get_comments)
        self.register(self.test_toolkit)
        self.register(self.get_captions)
        self.register(self.get_video_analytics)
        self.register(self.get_public_video_stats)

    def _get_youtube_credentials(self, user_id: str) -> Credentials:
        """
        Retrieves authenticated YouTube API credentials for a given user.

        Fetches OAuth tokens stored in Convex for the specified user_id and
        constructs a google.oauth2.credentials.Credentials object.

        Args:
            user_id: The unique identifier for the user in the Convex database.

        Returns:
            A Credentials object ready for use with Google API client libraries.

        Raises:
            ValueError: If fetching tokens from Convex fails, or if
                        YOUTUBE_CLIENT_ID/YOUTUBE_CLIENT_SECRET environment
                        variables are not set.
        """
        logger.info(f"Attempting to get YouTube token for user {user_id} from Convex.")
        try:
            token_response = get_youtube_token(user_id)
        except Exception as e:
             logger.error(f"Exception occurred during get_youtube_token call for user {user_id}: {e}", exc_info=True)
             raise ValueError(f"Failed to call YouTube token endpoint for user {user_id}: {e}") from e

        logger.debug(f"Received token_response from Convex for user {user_id}: {token_response}")

        # Explicitly check if token_response is None (it shouldn't be based on call_convex_api)
        if token_response is None:
             logger.error(f"get_youtube_token returned None for user {user_id}. This is unexpected.")
             raise ValueError(f"Received None response when fetching YouTube tokens for user {user_id}.")

        # Check if the call was successful according to the response structure
        if not token_response.get("success"):
            error_message = token_response.get("message", "Unknown error in Convex response")
            logger.error(f"Failed to get YouTube tokens for user {user_id} from Convex. Response: {token_response}")
            raise ValueError(f"Failed to get YouTube tokens for user {user_id}: {error_message}")

        # Proceed only if success is True
        token_data = token_response.get("data")

        # Check if data exists and is a dictionary
        if not token_data or not isinstance(token_data, dict):
             logger.error(f"Invalid or missing 'data' field in successful Convex response for user {user_id}. Response: {token_response}")
             raise ValueError(f"Invalid token data structure received for user {user_id}.")

        access_token = token_data.get("accessToken")
        refresh_token = token_data.get("refreshToken")

        if not access_token:
             logger.error(f"Missing 'accessToken' in Convex response data for user {user_id}. Data: {token_data}")
             raise ValueError(f"Missing accessToken for user {user_id} in Convex response.")

        # Refresh token might be optional depending on initial grant, handle missing gracefully if needed
        # if not refresh_token:
        #     logger.warning(f"Missing 'refreshToken' in Convex response data for user {user_id}. Data: {token_data}")
             # Decide if this is a fatal error or not

        client_id = os.environ.get("YOUTUBE_CLIENT_ID")
        client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET")

        if not client_id or not client_secret:
            logger.error("YOUTUBE_CLIENT_ID or YOUTUBE_CLIENT_SECRET environment variables are not set.")
            raise ValueError("YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET environment variables must be set.")

        # The scopes listed here primarily inform the Credentials object about potential
        # refresh needs but DON'T grant permissions the underlying token lacks.
        # The token fetched from Convex must have been originally granted these scopes.
        try:
            credentials = Credentials(
                token=access_token,
                refresh_token=refresh_token,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=client_id,
                client_secret=client_secret,
                scopes=["https://www.googleapis.com/auth/youtube.force-ssl",
                        "https://www.googleapis.com/auth/yt-analytics.readonly"]
            )
            logger.info(f"Successfully created Credentials object for user {user_id}.")
            return credentials
        except Exception as e:
             logger.error(f"Error creating Credentials object for user {user_id}: {e}", exc_info=True)
             raise ValueError(f"Could not create credentials object: {e}") from e

    def _extract_video_id(self, url: str) -> Optional[str]:
        """
        Extracts the YouTube video ID from various URL formats.

        Supports standard watch URLs (youtube.com/watch?v=...), short URLs (youtu.be/...),
        and potentially other formats.

        Args:
            url: The YouTube video URL string.

        Returns:
            The extracted video ID string, or None if the URL is invalid or
            the ID cannot be parsed.
        """
        try:
            parsed = urlparse(url)
            if parsed.hostname in ["www.youtube.com", "youtube.com", "m.youtube.com"]:
                if parsed.path == "/watch":
                    return parse_qs(parsed.query).get("v", [None])[0]
                # Add other path checks if needed (e.g., /embed/, /v/)
            elif parsed.hostname in ["youtu.be"]:
                return parsed.path.strip("/")
        except Exception as e:
            logger.warning(f"Could not parse video ID from URL '{url}': {e}")
        return None

    def get_comments(self, url: str, user_id: str, max_results: int = 30) -> str:
        """
        Fetches top-level comments for a given YouTube video using the Data API v3.

        Retrieves comments sorted by relevance.

        Args:
            url: The URL of the YouTube video.
            user_id: The Convex user ID for fetching credentials.
            max_results: The maximum number of comment threads to retrieve (up to 100).

        Returns:
            A formatted string containing the fetched comments and their authors,
            or an error message string if fetching fails.
        """
        try:
            video_id = self._extract_video_id(url)
            if not video_id:
                return "Error: Invalid YouTube URL provided."

            credentials = self._get_youtube_credentials(user_id)
            youtube = build("youtube", "v3", credentials=credentials)

            request = youtube.commentThreads().list(
                part="snippet",
                videoId=video_id,
                maxResults=min(max_results, 100),
                order="relevance"
            )
            response = request.execute()

            comments_list = []
            for item in response.get("items", []):
                comment_snippet = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
                author = comment_snippet.get("authorDisplayName", "Anonymous")
                text = comment_snippet.get("textDisplay", "")
                comments_list.append(f"{author}: {text}")

            if not comments_list:
                 return f"No comments found for video {url} (or comments are disabled)."

            result_str = f"Found {len(comments_list)} comments for video {url}\n\n"
            result_str += "\n".join(comments_list)
            return result_str

        except HttpError as e:
            error_details = json.loads(e.content.decode())
            error_message = error_details.get("error", {}).get("message", str(e))
            logger.error(f"API Error getting YouTube comments for {url}: {error_message}")
            return f"Error fetching comments: {error_message}"
        except Exception as e:
            logger.error(f"Error getting YouTube comments for {url}: {str(e)}")
            # Catch potential credential errors from _get_youtube_credentials
            return f"Error fetching comments: {str(e)}"

    def get_captions(self, url: str, user_id: str) -> str:
        """
        Fetches captions (subtitles) for a YouTube video using the Data API v3.

        Prioritizes English ('en') captions if available, otherwise fetches the
        first available caption track. Returns captions in SRT format.

        Args:
            url: The URL of the YouTube video.
            user_id: The Convex user ID for fetching credentials.

        Returns:
            A string containing the caption content in SRT format, prefixed with
            metadata, or an error message string if fetching fails or no captions
            are available/enabled.
        """
        try:
            video_id = self._extract_video_id(url)
            if not video_id:
                return "Error: Invalid YouTube URL provided."

            credentials = self._get_youtube_credentials(user_id)
            youtube = build("youtube", "v3", credentials=credentials)

            list_request = youtube.captions().list(
                part="snippet",
                videoId=video_id
            )
            list_response = list_request.execute()

            caption_id = None
            caption_lang = None
            items = list_response.get("items", [])

            for item in items:
                lang = item.get("snippet", {}).get("language")
                if lang == "en":
                    caption_id = item.get("id")
                    caption_lang = lang
                    break

            if not caption_id and items:
                first_item = items[0]
                caption_id = first_item.get("id")
                caption_lang = first_item.get("snippet", {}).get("language", "unknown")

            if not caption_id:
                return f"No captions found for video {url}"

            download_request = youtube.captions().download(
                id=caption_id,
                tfmt="srt"
            )
            caption_content = download_request.execute()

            if isinstance(caption_content, bytes):
                 caption_content = caption_content.decode('utf-8')

            return f"Captions for video {url} (Language: {caption_lang}, Format: SRT):\n\n{caption_content}"

        except HttpError as e:
            error_details = json.loads(e.content.decode())
            error_message = error_details.get("error", {}).get("message", str(e))
            if "captions are disabled" in error_message.lower():
                 return f"Captions are disabled for video {url}"
            logger.error(f"API Error getting YouTube captions for {url}: {error_message}")
            return f"Error fetching captions: {error_message}"
        except Exception as e:
            logger.error(f"Error getting YouTube captions for {url}: {str(e)}")
            return f"Error fetching captions: {str(e)}"


    def get_video_analytics(self, url: str, user_id: str) -> str:
        """
        Fetches detailed private video analytics using the YouTube Analytics API v2.

        Retrieves lifetime statistics (views, likes, dislikes, comments, shares,
        watch time, average view duration) for a specific video.

        Args:
            url: The URL of the YouTube video.
            user_id: The Convex user ID for fetching credentials. This user MUST
                     have granted the 'yt-analytics.readonly' scope and have
                     permission to view analytics for the video (e.g., be the owner).

        Returns:
            A formatted string summarizing the video's lifetime analytics, or an
            error message string if fetching fails (e.g., due to permissions,
            lack of data, or API errors).
        """
        try:
            video_id = self._extract_video_id(url)
            if not video_id:
                return "Error: Invalid YouTube URL provided."

            credentials = self._get_youtube_credentials(user_id)
            youtube_analytics = build("youtubeAnalytics", "v2", credentials=credentials)

            start_date = "2005-02-14" # YouTube launch date as a proxy for start
            end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')

            metrics = "views,comments,likes,dislikes,shares,estimatedMinutesWatched,averageViewDuration"

            request = youtube_analytics.reports().query(
                ids="channel==MINE", # Required by API, filters apply below
                startDate=start_date,
                endDate=end_date,
                metrics=metrics,
                filters=f"video=={video_id}"
            )
            response = request.execute()

            result_str = f"Analytics for video {url} (Lifetime):\n\n"
            headers = [header['name'] for header in response.get('columnHeaders', [])]
            rows = response.get('rows', [])

            if not rows:
                # Provide more context for why data might be missing
                return (f"No analytics data found for video {url}. "
                        f"Possible reasons: video has no views, data is still processing, "
                        f"or the authenticated user ({user_id}) lacks permissions "
                        f"for this video's analytics.")

            data_row = rows[0]
            analytics_data = dict(zip(headers, data_row))

            result_str += f"- Views: {analytics_data.get('views', 'N/A')}\n"
            result_str += f"- Likes: {analytics_data.get('likes', 'N/A')}\n"
            result_str += f"- Dislikes: {analytics_data.get('dislikes', 'N/A')}\n"
            result_str += f"- Comments: {analytics_data.get('comments', 'N/A')}\n"
            result_str += f"- Shares: {analytics_data.get('shares', 'N/A')}\n"
            result_str += f"- Estimated Minutes Watched: {analytics_data.get('estimatedMinutesWatched', 'N/A')}\n"

            avg_duration_sec = analytics_data.get('averageViewDuration', 0)
            avg_duration_min_sec = f"{int(avg_duration_sec // 60)}:{int(avg_duration_sec % 60):02d}" if avg_duration_sec else "N/A"
            result_str += f"- Average View Duration: {avg_duration_min_sec}\n"

            return result_str

        except HttpError as e:
            error_details = json.loads(e.content.decode())
            error_message = error_details.get("error", {}).get("message", str(e))
            status_code = e.resp.status
            if status_code == 403:
                 error_message = (f"Permission denied (403). Ensure user {user_id} granted the "
                                  f"'yt-analytics.readonly' scope and has access to this video's analytics. "
                                  f"Original error: {error_message}")
            elif status_code == 400 and "channel==MINE" in error_message:
                 error_message = (f"Bad Request (400). Often indicates the authenticated user ({user_id}) "
                                  f"does not own the channel associated with the video. "
                                  f"Original error: {error_message}")
            else:
                 error_message = f"API Error ({status_code}): {error_message}"

            logger.error(f"Error getting YouTube analytics for {url}: {error_message}")
            return f"Error fetching analytics: {error_message}"
        except Exception as e:
            logger.error(f"Error getting YouTube analytics for {url}: {str(e)}")
            return f"Error fetching analytics: {str(e)}"


    def get_public_video_stats(self, url: str, user_id: str) -> str:
        """
        Fetches publicly available video statistics using the YouTube Data API v3.

        Retrieves view count, like count, and comment count. Note that like and
        comment counts may be hidden by the video creator. Requires only the
        'youtube.force-ssl' or 'youtube.readonly' scope.

        Args:
            url: The URL of the YouTube video.
            user_id: The Convex user ID for fetching credentials.

        Returns:
            A formatted string containing the public video statistics (view, like,
            comment counts) and the video title, or an error message string if
            fetching fails or the video is not found/available.
        """
        try:
            video_id = self._extract_video_id(url)
            if not video_id:
                return "Error: Invalid YouTube URL provided."

            credentials = self._get_youtube_credentials(user_id)
            youtube = build("youtube", "v3", credentials=credentials)

            request = youtube.videos().list(
                part="statistics,snippet", # snippet for title
                id=video_id
            )
            response = request.execute()

            items = response.get("items", [])
            if not items:
                return f"Error: Video not found or unavailable (ID: {video_id})"

            video_item = items[0]
            stats = video_item.get("statistics", {})
            snippet = video_item.get("snippet", {})
            title = snippet.get("title", "N/A")

            result_str = f"Public Stats for video '{title}' ({url}):\n\n"
            result_str += f"- View Count: {stats.get('viewCount', 'N/A')}\n"
            result_str += f"- Like Count: {stats.get('likeCount', 'N/A (or hidden)')}\n"
            result_str += f"- Comment Count: {stats.get('commentCount', 'N/A (or disabled)')}\n"

            return result_str

        except HttpError as e:
            error_details = json.loads(e.content.decode())
            error_message = error_details.get("error", {}).get("message", str(e))
            logger.error(f"API Error getting YouTube public video stats for {url}: {error_message}")
            return f"Error fetching public video stats: {error_message}"
        except Exception as e:
            logger.error(f"Error getting YouTube public video stats for {url}: {str(e)}")
            return f"Error fetching public video stats: {str(e)}"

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
    test_user_id = "jK1kZhEM1ATjSiF9HPRPoM2Zhdu1"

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