import os
from typing import Any, Dict, List, Optional
from agno.tools import Toolkit
from agno.utils.log import logger
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from googleapiclient.errors import HttpError
from app.convex_toolkit import ConvexToolkit

class GmailToolkit(Toolkit):
    """
    A toolkit for interacting with the Gmail API.
    Provides methods to fetch emails, threads, and attachments using user-specific credentials obtained via Convex.
    """
    def __init__(self):
        super().__init__(name="gmail_toolkit")
        self.convex_toolkit = ConvexToolkit()
        self.register(self.fetch_emails)
        self.register(self.fetch_threads)
        self.register(self.fetch_attachments)

    def _get_gmail_credentials(self, user_id: str) -> Credentials:
        """
        Retrieves authenticated Gmail API credentials for a given user.
        Fetches OAuth tokens stored in Convex for the specified user_id and constructs a google.oauth2.credentials.Credentials object.
        """
        logger.info(f"Attempting to get Gmail token for user {user_id} from Convex.")
        try:
            token_response = self.convex_toolkit.get_gmail_token(user_id)
            if isinstance(token_response, str):
                # Try to parse as JSON if possible
                import json
                try:
                    token_response = json.loads(token_response)
                except Exception:
                    # Handle 404 or not found errors gracefully
                    if "404" in token_response or "not found" in token_response.lower():
                        logger.error(f"No Gmail tokens found for user {user_id}. User must connect Gmail first.")
                        raise ValueError("No Gmail tokens found for this user. Please connect Gmail first.")
                    logger.error(f"Failed to parse token_response as JSON: {token_response}")
                    raise ValueError(f"Failed to parse token_response as JSON: {token_response}")

            if not isinstance(token_response, dict):
                logger.error(f"token_response is not a dict: {token_response}")
                raise ValueError(f"token_response is not a dict: {token_response}")

            if not token_response.get("success"):
                logger.error(f"Failed to get Gmail tokens for user {user_id} from Convex. Response: {token_response}")
                raise ValueError("No Gmail tokens found for this user. Please connect Gmail first.")
            token_data = token_response.get("data")
            if not token_data or not isinstance(token_data, dict):
                logger.error(f"Invalid or missing 'data' field in Convex response for user {user_id}. Response: {token_response}")
                raise ValueError(f"Invalid token data structure received for user {user_id}.")
            access_token = token_data.get("accessToken")
            refresh_token = token_data.get("refreshToken")
            if not access_token:
                logger.error(f"Missing 'accessToken' in Convex response data for user {user_id}. Data: {token_data}")
                raise ValueError(f"Missing accessToken for user {user_id} in Convex response.")
            client_id = os.environ.get("GOOGLE_CLIENT_ID")
            client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
            if not client_id or not client_secret:
                logger.error("GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET environment variables are not set.")
                raise ValueError("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables must be set.")
            try:
                credentials = Credentials(
                    token=access_token,
                    refresh_token=refresh_token,
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=client_id,
                    client_secret=client_secret,
                    scopes=["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.modify", "https://www.googleapis.com/auth/gmail.send"]
                )
                logger.info(f"Successfully created Credentials object for user {user_id}.")
                return credentials
            except Exception as e:
                logger.error(f"Error creating Credentials object for user {user_id}: {e}", exc_info=True)
                raise ValueError(f"Could not create credentials object: {e}") from e
        except Exception as e:
            logger.error(f"Exception occurred during get_gmail_token call for user {user_id}: {e}", exc_info=True)
            raise

    def fetch_emails(
        self,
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
            credentials = self._get_gmail_credentials(user_id)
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

    def fetch_threads(
        self,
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
            credentials = self._get_gmail_credentials(user_id)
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

    def fetch_attachments(
        self,
        user_id: str,
        message_id: str,
        attachment_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Fetch attachments for a given message. If attachment_id is provided, fetch that specific attachment; otherwise, return metadata for all attachments in the message.
        Returns a list of dicts with filename, mime_type, size, and attachment_id.
        """
        try:
            credentials = self._get_gmail_credentials(user_id)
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