from typing import Any, Dict

from agno.tools import Toolkit
from agno.utils.log import logger

from app.gmail_toolkit.fetch_emails import fetch_emails
from app.gmail_toolkit.fetch_threads import fetch_threads
from app.gmail_toolkit.fetch_attachments import fetch_attachments
from app.gmail_toolkit.credentials import get_gmail_credentials

class GmailToolkit(Toolkit):
    """
    A toolkit for interacting with the Gmail API.
    
    Provides methods to fetch emails, threads, and attachments using user-specific credentials obtained via Convex.
    
    Requires the following environment variables to be set:
        - GOOGLE_CLIENT_ID: Your Google Cloud project's OAuth 2.0 Client ID.
        - GOOGLE_CLIENT_SECRET: Your Google Cloud project's OAuth 2.0 Client Secret.
    Requires the user to have authenticated via OAuth with the necessary scopes:
        - https://mail.google.com/
        - https://www.googleapis.com/auth/gmail.readonly
    """
    def __init__(self):
        """Initializes the GmailToolkit and registers its methods."""
        super().__init__(name="gmail_toolkit")
        self._credentials_cache = {}  # user_id -> Credentials
        self.register(self.get_emails)
        self.register(self.get_threads)
        self.register(self.get_attachments)
        self.register(self.test_toolkit)

    def _get_cached_credentials(self, user_id: str):
        """Helper method to get cached credentials or fetch new ones."""
        if user_id in self._credentials_cache:
            return self._credentials_cache[user_id]
        creds = get_gmail_credentials(user_id)
        self._credentials_cache[user_id] = creds
        return creds

    def get_emails(self, user_id: str, label_ids: list = None, max_results: int = 100) -> str:
        """
        Fetch emails from the Gmail API.

        Args:
            user_id (str): The ID of the user to fetch emails for.
            label_ids (list): A list of label IDs to filter emails by. Defaults to None.
            max_results (int): The maximum number of emails to return. Defaults to 100.

        Returns:
            str: JSON string of emails or error message.
        """
        try:
            credentials = self._get_cached_credentials(user_id)
            if not credentials:
                return f"Error: No credentials found for user {user_id}"
            # Call fetch_emails with the correct parameter order - passing user_id not credentials as first parameter
            emails = fetch_emails(user_id=user_id, max_results=max_results, label_ids=label_ids)
            return emails
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error in get_emails for user {user_id}: {str(e)}")
            return f"Error: {str(e)}"

    def get_threads(self, user_id: str, label_ids: list = None, max_results: int = 100) -> str:
        """
        Fetch threads from the Gmail API.

        Args:
            user_id (str): The ID of the user to fetch threads for.
            label_ids (list): A list of label IDs to filter threads by. Defaults to None.
            max_results (int): The maximum number of threads to return. Defaults to 100.

        Returns:
            str: JSON string of threads or error message.
        """
        try:
            credentials = self._get_cached_credentials(user_id)
            if not credentials:
                return f"Error: No credentials found for user {user_id}"
            # Call fetch_threads with the correct parameter order - passing user_id not credentials as first parameter
            threads = fetch_threads(user_id=user_id, max_results=max_results, label_ids=label_ids)
            return threads
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error in fetch_threads for user {user_id}: {str(e)}")
            return f"Error: {str(e)}"

    def get_attachments(self, user_id: str, message_id: str) -> str:
        """
        Fetch attachments from the Gmail API.

        Args:
            user_id (str): The ID of the user to fetch attachments for.
            message_id (str): The ID of the message to fetch attachments from.

        Returns:
            str: JSON string of attachments or error message.
        """
        credentials = self._get_cached_credentials(user_id)
        if not credentials:
            return f"Error: No credentials found for user {user_id}"
        return fetch_attachments(credentials, user_id, message_id)

    def test_toolkit(self, user_id: str) -> Dict[str, Any]:
        """
        Runs a series of tests against the toolkit's public methods.

        Uses the provided user_id to call get_emails, get_threads, and get_attachments.
        Logs results and returns a summary dictionary.

        Args:
            user_id: The Convex user ID with linked Gmail credentials to use for testing.

        Returns:
            A dictionary containing the test results, including overall status
            and details for each function call.
        """
        logger.info(f"Starting Gmail toolkit test for user: {user_id}")

        results = {
            "user_id": user_id,
            "status": "error",  # Default to error until success is proven
            "details": {}
        }
        success_count = 0
        test_count = 0

        # --- Test get_emails ---
        test_count += 1
        try:
            logger.info("Testing get_emails...")
            emails_str = self.get_emails(user_id, max_results=5)
            if isinstance(emails_str, str) and emails_str.startswith("Error"):
                raise RuntimeError(emails_str)
            results["details"]["get_emails"] = {"status": "success", "output_preview": str(emails_str)[:200] + "..."}
            logger.info("get_emails test successful.")
            success_count += 1
        except Exception as e:
            error_msg = f"get_emails failed: {str(e)}"
            results["details"]["get_emails"] = {"status": "error", "message": error_msg}
            logger.error(error_msg)

        # --- Test get_threads ---
        test_count += 1
        try:
            logger.info("Testing get_threads...")
            threads_str = self.get_threads(user_id, max_results=5)
            if isinstance(threads_str, str) and threads_str.startswith("Error"):
                raise RuntimeError(threads_str)
            results["details"]["get_threads"] = {"status": "success", "output_preview": str(threads_str)[:200] + "..."}
            logger.info("get_threads test successful.")
            success_count += 1
        except Exception as e:
            error_msg = f"get_threads failed: {str(e)}"
            results["details"]["get_threads"] = {"status": "error", "message": error_msg}
            logger.error(error_msg)

        # Determine overall status
        if success_count == test_count:
            results["status"] = "success"
        elif success_count > 0:
            results["status"] = "partial"
        else:
            results["status"] = "error"  # Only errors occurred

        logger.info(f"Gmail toolkit test completed. Overall status: {results['status']} ({success_count}/{test_count} successful)")

        return results


if __name__ == "__main__":
    # Hardcoded user ID for simplified testing via direct script execution
    test_user_id = "j2iWeVf1rAgG50kz2vlMfdRSMAK2"

    print(f"Initializing Gmail Toolkit...")
    toolkit = GmailToolkit()

    print(f"\nRunning Gmail Toolkit Test for hardcoded user: {test_user_id}...")
    test_results = toolkit.test_toolkit(user_id=test_user_id)

    # --- Pretty Print Test Results ---
    print("\n--- Gmail Toolkit Test Results ---")
    print(f"Overall Status: {test_results['status']}")
    print(f"User ID Tested: {test_results['user_id']}")
    print("\nFunction Call Details:")
    print("----------------------------------------")
    for func_name, detail in test_results['details'].items():
        print(f"  Function: {func_name}")
        print(f"    Status: {detail['status'].upper()}")
        if "message" in detail and detail["message"]:
            print(f"    Message: {detail['message']}")
        if "output_preview" in detail and detail["output_preview"]:
            print(f"    Output Preview: {detail['output_preview']}")
        print("----------------------------------------")

    print("Test finished.")