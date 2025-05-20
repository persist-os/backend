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
    max_results: int = 10,
    label_ids: Optional[List[str]] = None,
    query: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Fetch emails for a user using the Gmail API.
    Returns a list of emails with id, thread_id, subject, from, snippet, label_ids.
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
            headers = msg['payload']['headers']
            subject = next((h['value'] for h in headers if h['name'].lower() == 'subject'), '')
            from_email = next((h['value'] for h in headers if h['name'].lower() == 'from'), '')
            messages.append({
                'id': msg['id'],
                'thread_id': msg['threadId'],
                'subject': subject,
                'from': from_email,
                'snippet': msg.get('snippet', ''),
                'label_ids': msg.get('labelIds', [])
            })
        return messages
    except HttpError as e:
        import json
        error_details = json.loads(e.content.decode())
        error_message = error_details.get('error', {}).get('message', str(e))
        logger.error(f"Gmail API error in fetch_emails for user {user_id}: {error_message}")
        return [{"error": error_message}]
    except Exception as e:
        logger.error(f"Error in fetch_emails for user {user_id}: {e}")
        return [{"error": str(e)}]
