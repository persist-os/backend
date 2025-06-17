"""
Fetch emails from Gmail API for a user.
"""
from typing import Any, Dict, List, Optional
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from app.gmail_toolkit.credentials import get_gmail_credentials

async def fetch_emails(
    user_id: str,
    max_results: int = 100, # Subject to change
    label_ids: Optional[List[str]] = None,
    query: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Fetch emails for a user using the Gmail API.
    Returns a list of emails with id, thread_id, subject, from, snippet, label_ids.
    Applies a strict, non-customizable hard filter to only allow personal/actionable emails.
    """
    try:
        credentials = await get_gmail_credentials(user_id)
        service = build('gmail', 'v1', credentials=credentials)
        request = service.users().messages().list(
            userId='me',
            maxResults=max_results,
            labelIds=label_ids,
            q=query
        )
        response = request.execute()
        messages = []
        for message in response.get('messages', []):
            msg = service.users().messages().get(
                userId='me',
                id=message['id'],
                format='full'
            ).execute()
            messages.append(msg)
        # --- Hard filter helper ---
        def is_personal_actionable(msg: Dict[str, Any]) -> bool:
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
        # --- Apply hard filter: only keep personal/actionable emails ---
        filtered_messages = [msg for msg in messages if is_personal_actionable(msg)]
        return filtered_messages
    except HttpError as e:
        import json
        error_details = json.loads(e.content.decode())
        error_message = error_details.get('error', {}).get('message', str(e))
        logger.error(f"Gmail API error in fetch_emails for user {user_id}: {error_message}")
        return [{"error": error_message}]
    except Exception as e:
        logger.error(f"Error in fetch_emails for user {user_id}: {e}")
        return [{"error": str(e)}]