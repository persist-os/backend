import logging
from typing import List, Optional, Set
from googleapiclient.discovery import build

logger = logging.getLogger(__name__)

PROCESSED_LABEL_NAME = "ProcessedByHeyContent"
SIGNIFICANT_LABEL_NAME = "HeyContent-Significant"

async def ensure_processed_label_exists(service) -> str:
    """
    Ensures the ProcessedByHeyContent label exists in the user's Gmail account.
    Returns the label ID.
    """
    try:
        # Get all labels
        labels_result = service.users().labels().list(userId='me').execute()
        labels = labels_result.get('labels', [])
        
        # Check if our label already exists
        for label in labels:
            if label['name'] == PROCESSED_LABEL_NAME:
                logger.info(f"Label '{PROCESSED_LABEL_NAME}' already exists with ID: {label['id']}")
                return label['id']
        
        # Create the label if it doesn't exist
        label_object = {
            'name': PROCESSED_LABEL_NAME,
            'messageListVisibility': 'hide',  # Hide from inbox view
            'labelListVisibility': 'labelShow',  # Show in label list
            'type': 'user'
        }
        
        created_label = service.users().labels().create(
            userId='me',
            body=label_object
        ).execute()
        
        logger.info(f"Created label '{PROCESSED_LABEL_NAME}' with ID: {created_label['id']}")
        return created_label['id']
        
    except Exception as e:
        logger.error(f"Error managing processed label: {e}")
        raise

async def get_processed_message_ids(service, label_id: str) -> Set[str]:
    """
    Gets all message IDs that have the processed label.
    Returns a set of message IDs.
    """
    try:
        processed_messages = set()
        page_token = None
        
        while True:
            result = service.users().messages().list(
                userId='me',
                labelIds=[label_id],
                pageToken=page_token,
                maxResults=500
            ).execute()
            
            messages = result.get('messages', [])
            for message in messages:
                processed_messages.add(message['id'])
            
            page_token = result.get('nextPageToken')
            if not page_token:
                break
        
        logger.info(f"Found {len(processed_messages)} already processed messages")
        return processed_messages
        
    except Exception as e:
        logger.error(f"Error getting processed message IDs: {e}")
        return set()

async def add_processed_label_to_messages(service, message_ids: List[str], label_id: str) -> bool:
    """
    Adds the processed label to a list of message IDs.
    Returns True if successful, False otherwise.
    """
    if not message_ids:
        return True
        
    try:
        # Gmail API allows batch operations, but we'll do it in chunks for reliability
        batch_size = 100
        
        for i in range(0, len(message_ids), batch_size):
            batch = message_ids[i:i + batch_size]
            
            # Add label to batch of messages
            service.users().messages().batchModify(
                userId='me',
                body={
                    'ids': batch,
                    'addLabelIds': [label_id]
                }
            ).execute()
            
            logger.info(f"Added processed label to {len(batch)} messages")
        
        logger.info(f"Successfully labeled {len(message_ids)} messages as processed")
        return True
        
    except Exception as e:
        logger.error(f"Error adding processed label to messages: {e}")
        return False

async def filter_unprocessed_messages(service, messages: List[dict]) -> List[dict]:
    """
    Filters out messages that have already been processed.
    Returns only unprocessed messages.
    """
    if not messages:
        return []
    
    try:
        # Get or create the processed label
        label_id = await ensure_processed_label_exists(service)
        
        # Get all processed message IDs
        processed_message_ids = await get_processed_message_ids(service, label_id)
        
        # Filter out already processed messages
        unprocessed_messages = [
            msg for msg in messages 
            if msg.get('id') not in processed_message_ids
        ]
        
        logger.info(f"Filtered {len(messages)} messages -> {len(unprocessed_messages)} unprocessed messages")
        return unprocessed_messages
        
    except Exception as e:
        logger.error(f"Error filtering unprocessed messages: {e}")
        return messages  # Return all messages if filtering fails

async def mark_messages_as_processed(service, message_ids: List[str]) -> bool:
    """
    Marks a list of messages as processed by adding the processed label.
    Returns True if successful, False otherwise.
    """
    if not message_ids:
        return True
        
    try:
        # Get or create the processed label
        label_id = await ensure_processed_label_exists(service)
        
        # Add the label to all provided message IDs
        success = await add_processed_label_to_messages(service, message_ids, label_id)
        
        if success:
            logger.info(f"Successfully marked {len(message_ids)} messages as processed")
        else:
            logger.error(f"Failed to mark {len(message_ids)} messages as processed")
            
        return success
        
    except Exception as e:
        logger.error(f"Error marking messages as processed: {e}")
        return False

async def ensure_significant_label_exists(service) -> str:
    """
    Ensures the HeyContent-Significant label exists in the user's Gmail account.
    Returns the label ID.
    """
    try:
        labels_result = service.users().labels().list(userId='me').execute()
        labels = labels_result.get('labels', [])
        for label in labels:
            if label['name'] == SIGNIFICANT_LABEL_NAME:
                logger.info(f"Label '{SIGNIFICANT_LABEL_NAME}' already exists with ID: {label['id']}")
                return label['id']
        label_object = {
            'name': SIGNIFICANT_LABEL_NAME,
            'messageListVisibility': 'show',
            'labelListVisibility': 'labelShow',
            'type': 'user'
        }
        created_label = service.users().labels().create(
            userId='me',
            body=label_object
        ).execute()
        logger.info(f"Created label '{SIGNIFICANT_LABEL_NAME}' with ID: {created_label['id']}")
        return created_label['id']
    except Exception as e:
        logger.error(f"Error managing significant label: {e}")
        raise

async def add_significant_label_to_messages(service, message_ids: List[str], label_id: str) -> bool:
    """
    Adds the significant label to a list of message IDs.
    Returns True if successful, False otherwise.
    """
    if not message_ids:
        return True
    try:
        batch_size = 100
        for i in range(0, len(message_ids), batch_size):
            batch = message_ids[i:i + batch_size]
            service.users().messages().batchModify(
                userId='me',
                body={
                    'ids': batch,
                    'addLabelIds': [label_id]
                }
            ).execute()
            logger.info(f"Added significant label to {len(batch)} messages")
        logger.info(f"Successfully labeled {len(message_ids)} messages as significant")
        return True
    except Exception as e:
        logger.error(f"Error adding significant label to messages: {e}")
        return False