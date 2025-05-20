"""
Fetch threads from Gmail API for a user.
"""
from typing import Any, Dict, List, Optional
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from app.gmail_toolkit.credentials import get_gmail_credentials

async def fetch_threads(
    user_id: str,
    max_results: int = 10,
    label_ids: Optional[List[str]] = None,
    query: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Fetch threads for a user using the Gmail API.
    Returns a list of threads with thread_id, message_count, and messages (id, subject, from, snippet, label_ids).
    """
    try:
        credentials = await get_gmail_credentials(user_id)
        service = build('gmail', 'v1', credentials=credentials)
        request = service.users().threads().list(
            userId='me',
            maxResults=max_results,
            labelIds=label_ids,
            q=query
        )
        response = request.execute()
        threads = []
        for thread in response.get('threads', []):
            thread_id = thread['id']
            thread_data = service.users().threads().get(
                userId='me',
                id=thread_id,
                format='full'
            ).execute()
            messages = []
            for msg in thread_data.get('messages', []):
                headers = msg['payload']['headers']
                subject = next((h['value'] for h in headers if h['name'].lower() == 'subject'), '')
                from_email = next((h['value'] for h in headers if h['name'].lower() == 'from'), '')
                messages.append({
                    'id': msg['id'],
                    'subject': subject,
                    'from': from_email,
                    'snippet': msg.get('snippet', ''),
                    'label_ids': msg.get('labelIds', [])
                })
            threads.append({
                'thread_id': thread_id,
                'message_count': len(messages),
                'messages': messages
            })
        return threads
    except HttpError as e:
        import json
        error_details = json.loads(e.content.decode())
        error_message = error_details.get('error', {}).get('message', str(e))
        logger.error(f"Gmail API error in fetch_threads for user {user_id}: {error_message}")
        return [{"error": error_message}]
    except Exception as e:
        logger.error(f"Error in fetch_threads for user {user_id}: {e}")
        return [{"error": str(e)}]
