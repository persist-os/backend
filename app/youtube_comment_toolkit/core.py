import json
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import urlopen

from agno.tools import Toolkit
from agno.utils.log import logger
from youtube_comment_downloader import YoutubeCommentDownloader, SORT_BY_POPULAR

class YouTubeCommentTools(Toolkit):
    def __init__(self):
        super().__init__(name="youtube_comment_toolkit")
        self.register(self.get_comments)
        self.register(self.test_toolkit)
        self.downloader = YoutubeCommentDownloader()

    def _format_comment(self, comment: Dict[str, Any]) -> str:
        """
        Helper function to format a single comment
        :param comment: Dictionary containing comment data
        :return: Formatted string with username and comment text
        """
        # Try to get username, if empty or None, fall back to channel ID or Anonymous
        username = comment.get('author', '').replace('@', '').strip()
        if not username:
            username = comment.get('channel', 'Anonymous User')
        
        return f"{username}: {comment['text']}"

    def get_all_comments(self, url: str) -> str:
        """
        Function to get all comments from a youtube video
        :param url: YouTube video URL
        :return: Formatted string containing all comments as username: comment pairs
        """
        raw_comments = self.downloader.get_comments_from_url(url)
        comments_list = list(raw_comments)

        # Format the response as username: comment pairs
        response = f"Found {len(comments_list)} comments for video {url}\n\n"
        for comment in comments_list:
            response += f"{self._format_comment(comment)}\n"

        return response

    def get_number_comments(self, url: str, number: int) -> str:
        """
        Function to get a specific number of comments from a youtube video
        :param url: YouTube video URL
        :param number: Number of comments to retrieve
        :return: Formatted string containing the specified number of comments
        """
        raw_comments = self.downloader.get_comments_from_url(url)
        comments_list = list(raw_comments)[:number]

        # Format the response as a string
        response = f"Found {len(comments_list)} comments for video {url}\n\n"
        for comment in comments_list:
            response += f"{self._format_comment(comment)}\n"

        return response

    def get_comments(self, url: str) -> str:
        """
        Function to get comments from a youtube video, returning only the first 30 comments
        :param url: YouTube video URL
        :return: Formatted string containing the first 30 comments
        """
        raw_comments = self.downloader.get_comments_from_url(url, sort_by=SORT_BY_POPULAR)
        comments_list = list(raw_comments)[:30]  # Convert generator to list and limit to first 30
        
        # Format the response as a string
        response = f"Found {len(comments_list)} comments (showing first 30) for video {url}\n\n"
        for comment in comments_list:
            response += f"{self._format_comment(comment)}\n"
        
        return response

    def test_toolkit(self) -> Dict[str, Any]:
        """
        Test function to verify the YouTube comment toolkit is working correctly
        :return: Dictionary containing test results
        """
        try:
            test_url = "https://youtu.be/it71ifbWUuQ"
            logger.info(f"Testing YouTube comment toolkit with URL: {test_url}")
            
            comments_str = self.get_all_comments(test_url)
            
            result = {
                "status": "success",
                "message": "Successfully retrieved comments",
                "comments": comments_str,
                "sample_size": comments_str.count("Comment")  # Count number of comments in the string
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
    toolkit = YouTubeCommentTools()
    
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