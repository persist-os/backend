from typing import Any, Dict

from agno.tools import Toolkit
from agno.utils.log import logger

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

    async def _get_cached_credentials(self, user_id: str):
        """Helper method to get cached credentials or fetch new ones."""
        if user_id in self._credentials_cache:
            return self._credentials_cache[user_id]
        creds = await get_gmail_credentials(user_id)
        self._credentials_cache[user_id] = creds
        return creds

    async def get_emails(self, user_id: str, label_ids: list = None, max_results: int = 100) -> str:
        """
        Fetch emails from the Gmail API using optimized thread fetching.
        
        Note: This method now uses fetch_threads internally for better performance
        and quota optimization. Returns flattened messages from threads.

        Args:
            user_id (str): The ID of the user to fetch emails for.
            label_ids (list): A list of label IDs to filter emails by. Defaults to None.
            max_results (int): The maximum number of emails to return. Defaults to 100.

        Returns:
            str: JSON string of emails or error message.
        """
        try:
            credentials = await self._get_cached_credentials(user_id)
            if not credentials:
                return f"Error: No credentials found for user {user_id}"
            
            # Use fetch_threads for better performance and quota optimization
            threads = await fetch_threads(user_id=user_id, max_results=max_results, label_ids=label_ids)
            
            # Flatten messages from threads for backward compatibility
            all_messages = []
            for thread in threads:
                all_messages.extend(thread.get("messages", []))
            
            # Apply the same filtering that was in fetch_emails for consistency
            filtered_messages = []
            for msg in all_messages:
                if self._is_personal_actionable(msg):
                    filtered_messages.append(msg)
            
            return filtered_messages
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error in get_emails for user {user_id}: {str(e)}")
            return f"Error: {str(e)}"

    async def get_threads(self, user_id: str, label_ids: list = None, max_results: int = 100, refresh_mode: bool = False) -> str:
        """
        Fetch threads from the Gmail API.

        Args:
            user_id (str): The ID of the user to fetch threads for.
            label_ids (list): A list of label IDs to filter threads by. Defaults to None.
            max_results (int): The maximum number of threads to return. Defaults to 100.
            refresh_mode (bool): If True, applies time-based filtering for quota optimization. Defaults to False.

        Returns:
            str: JSON string of threads or error message.
        """
        try:
            credentials = await self._get_cached_credentials(user_id)
            if not credentials:
                return f"Error: No credentials found for user {user_id}"
            # Call fetch_threads with the correct parameter order - passing user_id not credentials as first parameter
            threads = await fetch_threads(user_id=user_id, max_results=max_results, label_ids=label_ids, refresh_mode=refresh_mode)
            return threads
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error in fetch_threads for user {user_id}: {str(e)}")
            return f"Error: {str(e)}"

    async def get_attachments(self, user_id: str, message_id: str) -> str:
        """
        Fetch attachments from the Gmail API.

        Args:
            user_id (str): The ID of the user to fetch attachments for.
            message_id (str): The ID of the message to fetch attachments from.

        Returns:
            str: JSON string of attachments or error message.
        """
        try:
            # fetch_attachments handles credential retrieval internally
            attachments = await fetch_attachments(user_id, message_id)
            return attachments
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error in get_attachments for user {user_id}: {str(e)}")
            return f"Error: {str(e)}"

    def _is_personal_actionable(self, msg: Dict[str, Any]) -> bool:
        """
        Hard filter helper to only allow personal/actionable emails.
        Migrated from legacy fetch_emails.py for backward compatibility.
        """
        # Gmail system labels to exclude
        EXCLUDED_LABELS = set([
            'CATEGORY_PROMOTIONS', 'CATEGORY_SOCIAL', 'CATEGORY_UPDATES', 'CATEGORY_FORUMS',
            'SPAM', 'TRASH', 'CATEGORY_NEWS', 'CATEGORY_NOTIFICATIONS', 'CATEGORY_ADS',
        ])
        labels = set(msg.get('labelIds', []))
        # Exclude if any excluded label is present
        if labels & EXCLUDED_LABELS:
            return False
        # Exclude if from a known notification or no-reply address
        headers = {h['name'].lower(): h['value'] for h in msg.get('payload', {}).get('headers', []) if 'name' in h and 'value' in h}
        sender = headers.get('from', '').lower()
        if any(x in sender for x in ['no-reply', 'noreply', 'notification', 'newsletter', 'update', 'alert', 'do-not-reply']):
            return False
        # Exclude if subject contains typical notification/newsletter words
        subject = headers.get('subject', '').lower()
        if any(x in subject for x in ['newsletter', 'notification', 'update', 'alert', 'receipt', 'invoice', 'statement', 'promotion', 'social', 'forum', 'digest', 'summary', 'unsubscribe']):
            return False
        return True

    async def get_thread(self, user_id: str, thread_id: str) -> dict:
        """
        Fetch a single Gmail thread for a user by thread_id.
        Returns the full thread data as a dict, or an error dict on failure.
        """
        from googleapiclient.discovery import build
        try:
            credentials = await self._get_cached_credentials(user_id)
            if not credentials:
                return {"error": f"No credentials found for user {user_id}"}
            service = build('gmail', 'v1', credentials=credentials)
            thread = service.users().threads().get(
                userId='me',
                id=thread_id,
                format='full'
            ).execute()
            return thread
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error in get_thread for user {user_id}, thread {thread_id}: {e}")
            return {"error": str(e)}