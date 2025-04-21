import json
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urlparse

from agno.tools import Toolkit
from agno.utils.log import logger
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials

# Revert back to using get_youtube_token
from app.convex_toolkit.api.youtube_convex import get_youtube_token
# from app.convex_toolkit.api.youtube_convex import get_youtube_credentials

class YoutubeToolkit(Toolkit):
    def __init__(self):
        super().__init__(name="youtube_toolkit")
        self.register(self.get_comments)
        self.register(self.test_toolkit)

    def _get_youtube_client(self, user_id: str):
        """
        Get an authenticated YouTube client using tokens from Convex.
        
        Args:
            user_id (str): The user's ID in our system
            
        Returns:
            googleapiclient.discovery.Resource: Authenticated YouTube client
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

        # Create credentials from token data
        credentials = Credentials(
            token=token_data.get("accessToken"),
            refresh_token=token_data.get("refreshToken"), 
            token_uri="https://oauth2.googleapis.com/token",
            scopes=["https://www.googleapis.com/auth/youtube.force-ssl"]
        )
        
        # Build and return the YouTube client
        return build("youtube", "v3", credentials=credentials)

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

            # Get authenticated client
            youtube = self._get_youtube_client(user_id)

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