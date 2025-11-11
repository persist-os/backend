"""
Fetch attachments from Gmail API for a user's message.
"""
from typing import Any, Dict, List, Optional
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from app.gmail_toolkit.credentials import get_gmail_credentials

async def fetch_attachments(
    user_id: str,
    message_id: str,
    attachment_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Fetch attachments for a given message. If attachment_id is provided, fetch that specific attachment; otherwise, return metadata for all attachments in the message.
    Returns a list of dicts with filename, mime_type, size, and attachment_id.
    """
    try:
        credentials = await get_gmail_credentials(user_id)
        service = build('gmail', 'v1', credentials=credentials)
        msg = service.users().messages().get(
            userId='me',
            id=message_id,
            format='full'
        ).execute()
        attachments = []
        for part in msg.get('payload', {}).get('parts', []):
            filename = part.get('filename')
            body = part.get('body', {})
            mime_type = part.get('mimeType')
            att_id = body.get('attachmentId')
            size = body.get('size')
            if filename and att_id:
                if attachment_id and att_id != attachment_id:
                    continue
                attachments.append({
                    'filename': filename,
                    'mime_type': mime_type,
                    'size': size,
                    'attachment_id': att_id
                })
        # If a specific attachment_id is requested, fetch its data
        if attachment_id:
            if not attachments:
                return [{"error": f"Attachment {attachment_id} not found in message {message_id}."}]
            att = attachments[0]
            att_data = service.users().messages().attachments().get(
                userId='me',
                messageId=message_id,
                id=attachment_id
            ).execute()
            att['data'] = att_data.get('data')  # base64url encoded
            return [att]
        return attachments
    except HttpError as e:
        import json
        error_details = json.loads(e.content.decode())
        error_message = error_details.get('error', {}).get('message', str(e))
        logger.error(f"Gmail API error in fetch_attachments for user {user_id}: {error_message}")
        return [{"error": error_message}]
    except Exception as e:
        logger.error(f"Error in fetch_attachments for user {user_id}: {e}")
        return [{"error": str(e)}]
