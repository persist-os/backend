from typing import Any, Dict
# Modularized: video ID parsing and helpers are in utils now

from agno.tools import Toolkit
from agno.utils.log import logger

from app.youtube_toolkit.credentials import get_youtube_credentials
from app.youtube_toolkit.comments import fetch_comments
from app.youtube_toolkit.captions import fetch_captions
from app.youtube_toolkit.analytics import fetch_video_analytics, fetch_public_video_stats
from app.youtube_toolkit.channel import fetch_all_channel_videos, _format_video_data
from app.agents.youtube.utils import get_video_id_from_url

class YoutubeToolkit(Toolkit):
    """
    A toolkit for interacting with the YouTube Data API v3 and YouTube Analytics API v2.

    Provides methods to fetch video comments, captions, public statistics,
    and private analytics data using user-specific credentials obtained via Convex.

    Requires the following environment variables to be set:
        - GOOGLE_CLIENT_ID: Your Google Cloud project's OAuth 2.0 Client ID.
        - GOOGLE_CLIENT_SECRET: Your Google Cloud project's OAuth 2.0 Client Secret.
    Requires the user to have authenticated via OAuth with the necessary scopes:
        - https://www.googleapis.com/auth/youtube.force-ssl (for Data API: comments, captions, public stats)
        - https://www.googleapis.com/auth/yt-analytics.readonly (for Analytics API: private stats)
    """
    def __init__(self):
        """Initializes the YoutubeToolkit and registers its methods."""
        super().__init__(name="youtube_toolkit")
        self._credentials_cache = {}  # user_id -> Credentials
        self.register(self.get_comments)
        self.register(self.get_captions)
        self.register(self.get_video_analytics)
        self.register(self.get_public_video_stats)
        self.register(self.fetch_all_channel_videos)

    def fetch_all_channel_videos(self, user_id: str, max_results: int = 10, include_captions: bool = True, include_comments: bool = True, is_refresh: bool = False):
        """
        Return all video data for a user's channel using their credentials with quota optimization.
        Fetches existing videos from Convex to avoid refetching captions that have already been fetched.
        Returns a dict with videos list and quota usage info.
        
        QUOTA SAFEGUARD: Automatically enforced by the underlying fetch_all_channel_videos function (max 10 videos).
        """
        credentials = self._get_cached_credentials(user_id)
        if not credentials:
            return {"error": f"No credentials found for user {user_id}"}
        
        # Fetch existing videos from Convex to avoid refetching captions
        existing_videos = {}
        try:
            import asyncio
            from app.convex_toolkit.api.youtube_convex import get_all_youtube_videos
            
            logger.info(f"Fetching existing videos from Convex for user_id: {user_id}")
            
            # Handle async call properly
            if asyncio.iscoroutinefunction(get_all_youtube_videos):
                try:
                    loop = asyncio.get_event_loop()
                    existing_videos_response = loop.run_until_complete(get_all_youtube_videos(user_id))
                except RuntimeError:
                    # If no event loop is running, create a new one
                    existing_videos_response = asyncio.run(get_all_youtube_videos(user_id))
            else:
                existing_videos_response = get_all_youtube_videos(user_id)
            
            if existing_videos_response and existing_videos_response.get('success') and existing_videos_response.get('data'):
                # Convert list of videos to a dict keyed by video_id
                videos_list = existing_videos_response.get('data', {}).get('videos', [])
                for video in videos_list:
                    video_id = video.get('id')
                    if video_id:
                        existing_videos[video_id] = video
                logger.info(f"Found {len(existing_videos)} existing videos for user_id: {user_id}")
            else:
                logger.info(f"No existing videos found in Convex for user_id: {user_id}")
        except Exception as e:
            logger.warning(f"Error fetching existing videos from Convex for user_id {user_id}: {str(e)}")
            existing_videos = {}
            
        result = fetch_all_channel_videos(
            credentials,
            user_id,
            max_results,
            include_captions=include_captions,
            include_comments=include_comments,
            is_refresh=is_refresh,
            existing_videos=existing_videos
        )
        return result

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

    def get_video_metadata_and_comments(self, video_id: str, user_id: str, credentials, include_captions: bool = False) -> dict:
        """
        Fetch metadata and comments for a single video, and optionally captions.
        Only try once; if a 401 or token error occurs, refresh credentials and try once more, then stop.
        
        Args:
            video_id: The YouTube video ID
            user_id: The user ID requesting the data  
            credentials: YouTube API credentials
            include_captions: Whether to also fetch captions (default: False for quota efficiency)
        """
        from googleapiclient.discovery import build
        import google.auth.exceptions
        video_url = f"https://www.youtube.com/watch?v={video_id}"
        def fetch_video(creds):
            youtube = build("youtube", "v3", credentials=creds)
            request = youtube.videos().list(
                part="snippet,statistics,contentDetails,status",
                id=video_id
            )
            return request.execute()
        try:
            response = fetch_video(credentials)
        except Exception as e:
            # If it's a 401 or token error, try refreshing credentials and retry once
            if hasattr(e, 'resp') and getattr(e.resp, 'status', None) == 401:
                try:
                    # Refresh credentials
                    import asyncio
                    if asyncio.iscoroutinefunction(get_youtube_credentials):
                        new_creds = asyncio.get_event_loop().run_until_complete(get_youtube_credentials(user_id))
                    else:
                        new_creds = get_youtube_credentials(user_id)
                    response = fetch_video(new_creds)
                    credentials = new_creds
                except Exception as e2:
                    return {"error": f"YouTube API error after refresh: {str(e2)}"}
            else:
                return {"error": f"YouTube API error: {str(e)}"}
        items = response.get("items", [])
        if not items:
            return {"error": f"Video not found: {video_id}"}
        video_data = _format_video_data(items[0])
        
        # Fetch comments
        logger.info(f"[YouTubeToolkit] Fetching comments for video_id={video_id}, user_id={user_id}")
        comments = self.get_comments(video_url, user_id)
        if isinstance(comments, dict):
            logger.info(f"[YouTubeToolkit] Comments fetch result for video_id={video_id}, user_id={user_id}: status={comments.get('status')}, message={comments.get('message', '')}")
        else:
            logger.warning(f"[YouTubeToolkit] Comments fetch returned non-dict for video_id={video_id}, user_id={user_id}: {comments}")
        if isinstance(comments, str):
            logger.error(f"[YouTubeToolkit] Comments fetch error for video_id={video_id}, user_id={user_id}: {comments}")
            comments = {
                "status": "error",
                "message": comments,
                "comments": [],
                "top_level_comments": 0,
                "total_comments": 0,
                "video_url": video_url
            }
        video_data["comments"] = comments
        
        # Optionally fetch captions
        if include_captions:
            logger.info(f"[YouTubeToolkit] Fetching captions for video_id={video_id}, user_id={user_id}")
            captions = self.get_captions(video_url, user_id)
            if isinstance(captions, dict):
                logger.info(f"[YouTubeToolkit] Captions fetch result for video_id={video_id}, user_id={user_id}: status={captions.get('status')}")
            elif isinstance(captions, str):
                logger.error(f"[YouTubeToolkit] Captions fetch error for video_id={video_id}, user_id={user_id}: {captions}")
                captions = {
                    "status": "error",
                    "message": captions,
                    "video_url": video_url
                }
            video_data["captions"] = captions
        
        return video_data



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
             output_lines = detail['output'].splitlines()
             print(f"    Output:")
             for line in output_lines:
                 print(f"      {line}")
        print("----------------------------------------")

    print("Test finished.")