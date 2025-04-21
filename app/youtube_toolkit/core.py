import json
import os # Import the os module
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urlparse
from datetime import datetime, timedelta # Import datetime

from agno.tools import Toolkit
from agno.utils.log import logger
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from googleapiclient.errors import HttpError # Import HttpError for specific API error handling

# Revert back to using get_youtube_token
from app.convex_toolkit.api.youtube_convex import get_youtube_token
# from app.convex_toolkit.api.youtube_convex import get_youtube_credentials

class YoutubeToolkit(Toolkit):
    def __init__(self):
        super().__init__(name="youtube_toolkit")
        self.register(self.get_comments)
        self.register(self.test_toolkit)
        self.register(self.get_captions) # Register the new function
        self.register(self.get_video_analytics) # Register the analytics function

    def _get_youtube_credentials(self, user_id: str) -> Credentials:
        """
        Get authenticated YouTube credentials using tokens from Convex.

        Args:
            user_id (str): The user's ID in our system

        Returns:
            google.oauth2.credentials.Credentials: Authenticated credentials object
        """
        # Get tokens from Convex using the original function name
        token_response = get_youtube_token(user_id)
        # token_response = get_youtube_credentials(user_id)
        # Check the structure returned by get_youtube_token
        # Assuming it returns { "success": bool, "data": { "accessToken": ..., "refreshToken": ... } }
        if not token_response or not token_response.get("success"):
            error_message = token_response.get("message", "Unknown error") if token_response else "No response"
            raise ValueError(f"Failed to get YouTube tokens for user {user_id}: {error_message}")

        token_data = token_response.get("data", {})

        # Retrieve client ID and secret from environment variables
        client_id = os.environ.get("YOUTUBE_CLIENT_ID")
        client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET")

        if not client_id or not client_secret:
            raise ValueError("YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET environment variables must be set.")

        # Create credentials from token data, including client_id and client_secret
        # Ensure correct scopes are requested during the initial OAuth flow.
        # For Analytics API, 'https://www.googleapis.com/auth/yt-analytics.readonly' is needed.
        # For Monetary Analytics, 'https://www.googleapis.com/auth/yt-analytics-monetary.readonly' is needed.
        # The current scope might be insufficient. Add required scopes here if known,
        # otherwise, ensure the token obtained via OAuth has them.
        credentials = Credentials(
            token=token_data.get("accessToken"),
            refresh_token=token_data.get("refreshToken"),
            token_uri="https://oauth2.googleapis.com/token", # Standard Google token URI
            client_id=client_id,             # Your application's client ID
            client_secret=client_secret,     # Your application's client secret
            scopes=["https://www.googleapis.com/auth/youtube.force-ssl",
                    "https://www.googleapis.com/auth/yt-analytics.readonly"] # Added analytics scope
        )

        # Return the credentials object
        return credentials

    def _extract_video_id(self, url: str) -> str:
        """
        Extract video ID from a YouTube URL.
        
        Args:
            url (str): YouTube video URL
            
        Returns:
            str: Video ID
        """
        parsed = urlparse(url)
        if parsed.hostname in ["www.youtube.com", "youtube.com"]:
            return parse_qs(parsed.query).get("v", [None])[0]
        elif parsed.hostname in ["youtu.be"]:
            return parsed.path.strip("/")
        return None

    def get_comments(self, url: str, user_id: str, max_results: int = 30) -> str:
        """
        Get comments from a YouTube video using the official API.

        Args:
            url (str): YouTube video URL
            user_id (str): The user's ID in our system
            max_results (int): Maximum number of comments to retrieve (default: 30)

        Returns:
            str: Formatted string containing comments
        """
        try:
            # Extract video ID
            video_id = self._extract_video_id(url)
            if not video_id:
                return "Error: Invalid YouTube URL"

            # Get authenticated credentials
            credentials = self._get_youtube_credentials(user_id)
            # Build the YouTube Data API client
            youtube = build("youtube", "v3", credentials=credentials)

            # Get comments
            request = youtube.commentThreads().list(
                part="snippet",
                videoId=video_id,
                maxResults=min(max_results, 100),  # API limit is 100
                order="relevance"  # Sort by relevance
            )
            response = request.execute()

            # Format comments
            comments = []
            for item in response.get("items", []):
                comment = item["snippet"]["topLevelComment"]["snippet"]
                author = comment.get("authorDisplayName", "Anonymous")
                text = comment["textDisplay"]
                comments.append(f"{author}: {text}")

            # Build response string
            response = f"Found {len(comments)} comments for video {url}\n\n"
            response += "\n".join(comments)

            return response

        except Exception as e:
            logger.error(f"Error getting YouTube comments: {str(e)}")
            return f"Error: {str(e)}"

    def get_captions(self, url: str, user_id: str) -> str:
        """
        Get captions (subtitles) from a YouTube video using the official API.
        Prioritizes English captions ('en') if available, otherwise fetches the first available track.
        Returns captions in SRT format.

        Args:
            url (str): YouTube video URL
            user_id (str): The user's ID in our system

        Returns:
            str: Caption content in SRT format, or an error message.
        """
        try:
            # Extract video ID
            video_id = self._extract_video_id(url)
            if not video_id:
                return "Error: Invalid YouTube URL"

            # Get authenticated credentials
            credentials = self._get_youtube_credentials(user_id)
            # Build the YouTube Data API client
            youtube = build("youtube", "v3", credentials=credentials)

            # List available caption tracks
            list_request = youtube.captions().list(
                part="snippet",
                videoId=video_id
            )
            list_response = list_request.execute()

            caption_id = None
            items = list_response.get("items", [])

            # Prioritize English captions
            for item in items:
                if item["snippet"]["language"] == "en":
                    caption_id = item["id"]
                    break

            # If no English captions, take the first available one
            if not caption_id and items:
                caption_id = items[0]["id"]

            if not caption_id:
                return f"No captions found for video {url}"

            # Download the selected caption track in SRT format
            download_request = youtube.captions().download(
                id=caption_id,
                tfmt="srt"  # Specify SRT format
            )
            # Note: download() returns the raw caption content directly, not JSON
            caption_content = download_request.execute()

            # The response from download() is bytes, decode it to string
            if isinstance(caption_content, bytes):
                 caption_content = caption_content.decode('utf-8')

            return f"Captions for video {url} (SRT format):\n\n{caption_content}"

        except Exception as e:
            # Check for specific API errors if needed, e.g., captions disabled
            error_message = str(e)
            if "captions are disabled" in error_message.lower():
                 return f"Captions are disabled for video {url}"
            logger.error(f"Error getting YouTube captions for {url}: {error_message}")
            return f"Error fetching captions: {error_message}"


    def get_video_analytics(self, url: str, user_id: str) -> str:
        """
        Get basic video analytics (views, likes, comments, etc.) for a YouTube video
        using the YouTube Analytics API. Fetches data for the video's lifetime.

        Args:
            url (str): YouTube video URL
            user_id (str): The user's ID in our system

        Returns:
            str: Formatted string containing video analytics, or an error message.
        """
        try:
            # Extract video ID
            video_id = self._extract_video_id(url)
            if not video_id:
                return "Error: Invalid YouTube URL"

            # Get authenticated credentials
            # Note: Ensure the user granted the 'https://www.googleapis.com/auth/yt-analytics.readonly' scope.
            credentials = self._get_youtube_credentials(user_id)

            # Build the YouTube Analytics API client
            youtube_analytics = build("youtubeAnalytics", "v2", credentials=credentials)

            # Define the date range for the report (lifetime)
            # YouTube Analytics API requires start and end dates.
            # Using YouTube's launch date as a proxy for the start of time.
            start_date = "2005-02-14"
            end_date = datetime.utcnow().strftime('%Y-%m-%d')

            # Define the metrics to retrieve
            metrics = "views,comments,likes,dislikes,shares,estimatedMinutesWatched,averageViewDuration"
            # Note: subscribersGained/Lost are channel metrics, not video specific in this basic report.
            # Revenue metrics require 'yt-analytics-monetary.readonly' scope.

            # Query the Analytics API
            request = youtube_analytics.reports().query(
                ids="channel==MINE", # Required, even when filtering by video
                startDate=start_date,
                endDate=end_date,
                metrics=metrics,
                filters=f"video=={video_id}" # Filter by the specific video ID
                # dimensions can be added here if needed, e.g., 'day'
            )
            response = request.execute()

            # Format the results
            result_str = f"Analytics for video {url} (Lifetime):\n\n"
            headers = [header['name'] for header in response.get('columnHeaders', [])]
            rows = response.get('rows', [])

            if not rows:
                return f"No analytics data found for video {url}. This might be due to permissions, processing time, or the video having no views."

            # Assuming one row for lifetime stats when no dimensions are used
            data_row = rows[0]
            analytics_data = dict(zip(headers, data_row))

            result_str += f"- Views: {analytics_data.get('views', 'N/A')}\n"
            result_str += f"- Likes: {analytics_data.get('likes', 'N/A')}\n"
            result_str += f"- Dislikes: {analytics_data.get('dislikes', 'N/A')}\n"
            result_str += f"- Comments: {analytics_data.get('comments', 'N/A')}\n"
            result_str += f"- Shares: {analytics_data.get('shares', 'N/A')}\n"
            result_str += f"- Estimated Minutes Watched: {analytics_data.get('estimatedMinutesWatched', 'N/A')}\n"
            # Format averageViewDuration (seconds) into minutes:seconds
            avg_duration_sec = analytics_data.get('averageViewDuration', 0)
            avg_duration_min_sec = f"{int(avg_duration_sec // 60)}:{int(avg_duration_sec % 60):02d}" if avg_duration_sec else "N/A"
            result_str += f"- Average View Duration: {avg_duration_min_sec}\n"

            return result_str

        except HttpError as e:
            error_details = json.loads(e.content.decode())
            error_message = error_details.get("error", {}).get("message", str(e))
            # Check for common errors like insufficient permissions
            if e.resp.status == 403:
                 error_message = f"Permission denied. Ensure the user granted the YouTube Analytics scope. Original error: {error_message}"
            elif "channel==MINE" in error_message: # Heuristic for common setup issue
                 error_message = f"Analytics query failed. Ensure the authenticated user owns the channel or has analytics access. Original error: {error_message}"

            logger.error(f"Error getting YouTube analytics for {url}: {error_message}")
            return f"Error fetching analytics: {error_message}"
        except Exception as e:
            logger.error(f"Error getting YouTube analytics for {url}: {str(e)}")
            return f"Error fetching analytics: {str(e)}"


    def test_toolkit(self) -> Dict[str, Any]:
        """
        Test function to verify the YouTube comment toolkit is working correctly.
        
        Returns:
            Dict[str, Any]: Test results
        """
        try:
            test_url = "https://youtu.be/it71ifbWUuQ"
            test_user_id = "test_user"  # Replace with a real test user ID
            logger.info(f"Testing YouTube comment toolkit with URL: {test_url}")
            
            comments_str = self.get_comments(test_url, test_user_id)
            
            result = {
                "status": "success",
                "message": "Successfully retrieved comments",
                "comments": comments_str,
                "sample_size": comments_str.count("\n")  # Count number of comments
            }
            logger.info("YouTube comment toolkit test completed successfully")
            
        except Exception as e:
            result = {
                "status": "error",
                "message": f"Error during testing: {str(e)}",
                "comments": None,
                "sample_size": 0
            }
            logger.error(f"YouTube comment toolkit test failed: {str(e)}")
            
        return result

if __name__ == "__main__":
    # Initialize the toolkit
    toolkit = YoutubeToolkit()
    
    # Run the test
    print("Running YouTube Comment Toolkit Test...")
    test_results = toolkit.test_toolkit()
    
    # Pretty print the results
    print("\nTest Results:")
    print(f"Status: {test_results['status']}")
    print(f"Message: {test_results['message']}")
    print(f"Number of comments found: {test_results['sample_size']}")
    
    if test_results['comments']:
        print("\nComments:")
        print(test_results['comments'])