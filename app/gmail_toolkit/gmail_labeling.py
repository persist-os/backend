import logging
from typing import List, Optional, Set, Dict, Any
from googleapiclient.discovery import build

logger = logging.getLogger(__name__)

PROCESSED_LABEL_NAME = "ProcessedByHeyContent"
SIGNIFICANT_LABEL_NAME = "HeyContent-Significant"

# Category-specific label names
CATEGORY_LABELS = {
    "partnership": "HeyContent-Partnership",
    "media": "HeyContent-Media", 
    "business": "HeyContent-Business",
    "community": "HeyContent-Community"
}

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

async def ensure_category_label_exists(service, category: str) -> str:
    """
    Ensures a category-specific label exists in the user's Gmail account.
    Returns the label ID.
    """
    if category not in CATEGORY_LABELS:
        raise ValueError(f"Invalid category: {category}")
    
    label_name = CATEGORY_LABELS[category]
    
    try:
        # Get all labels
        labels_result = service.users().labels().list(userId='me').execute()
        labels = labels_result.get('labels', [])
        
        # Check if our label already exists
        for label in labels:
            if label['name'] == label_name:
                logger.info(f"Label '{label_name}' already exists with ID: {label['id']}")
                return label['id']
        
        # Create the label if it doesn't exist
        label_object = {
            'name': label_name,
            'messageListVisibility': 'show',  # Show in inbox view
            'labelListVisibility': 'labelShow',  # Show in label list
            'type': 'user'
        }
        
        created_label = service.users().labels().create(
            userId='me',
            body=label_object
        ).execute()
        
        logger.info(f"Created label '{label_name}' with ID: {created_label['id']}")
        return created_label['id']
        
    except Exception as e:
        logger.error(f"Error managing category label {label_name}: {e}")
        raise

async def ensure_all_category_labels_exist(service) -> Dict[str, str]:
    """
    Ensures all category labels exist and returns a mapping of category to label ID.
    """
    category_label_ids = {}
    
    for category in CATEGORY_LABELS.keys():
        try:
            label_id = await ensure_category_label_exists(service, category)
            category_label_ids[category] = label_id
        except Exception as e:
            logger.error(f"Failed to create category label for {category}: {e}")
            # Continue with other categories even if one fails
    
    return category_label_ids

async def add_category_labels_to_messages(service, message_categories: Dict[str, str]) -> bool:
    """
    Adds category-specific labels to messages based on their classifications.
    
    Args:
        service: Gmail service instance
        message_categories: Dict mapping message IDs to categories
    
    Returns:
        bool: True if successful, False otherwise
    """
    if not message_categories:
        return True
    
    try:
        # Ensure all category labels exist
        category_label_ids = await ensure_all_category_labels_exist(service)
        
        # Group messages by category
        messages_by_category = {}
        for message_id, category in message_categories.items():
            if category != 'none' and category in CATEGORY_LABELS:
                if category not in messages_by_category:
                    messages_by_category[category] = []
                messages_by_category[category].append(message_id)
        
        # Apply labels by category
        for category, message_ids in messages_by_category.items():
            if category in category_label_ids:
                label_id = category_label_ids[category]
                success = await add_labels_to_messages(service, message_ids, [label_id])
                if success:
                    logger.info(f"Added {CATEGORY_LABELS[category]} label to {len(message_ids)} messages")
                else:
                    logger.error(f"Failed to add {CATEGORY_LABELS[category]} label to messages")
        
        return True
        
    except Exception as e:
        logger.error(f"Error adding category labels to messages: {e}")
        return False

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

async def add_labels_to_messages(service, message_ids: List[str], label_ids: List[str]) -> bool:
    """
    Adds labels to a list of message IDs.
    Returns True if successful, False otherwise.
    """
    if not message_ids or not label_ids:
        return True
        
    try:
        # Gmail API allows batch operations, but we'll do it in chunks for reliability
        batch_size = 100
        
        for i in range(0, len(message_ids), batch_size):
            batch = message_ids[i:i + batch_size]
            
            # Add labels to batch of messages
            service.users().messages().batchModify(
                userId='me',
                body={
                    'ids': batch,
                    'addLabelIds': label_ids
                }
            ).execute()
            
            logger.info(f"Added labels to {len(batch)} messages")
        
        logger.info(f"Successfully labeled {len(message_ids)} messages")
        return True
        
    except Exception as e:
        logger.error(f"Error adding labels to messages: {e}")
        return False

async def add_processed_label_to_messages(service, message_ids: List[str], label_id: str) -> bool:
    """
    Adds the processed label to a list of message IDs.
    Returns True if successful, False otherwise.
    """
    return await add_labels_to_messages(service, message_ids, [label_id])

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

# Legacy functions for backward compatibility
async def ensure_significant_label_exists(service) -> str:
    """
    Ensures the HeyContent-Significant label exists in the user's Gmail account.
    Returns the label ID.
    
    DEPRECATED: Use ensure_category_label_exists instead.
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
    
    DEPRECATED: Use add_category_labels_to_messages instead.
    """
    return await add_labels_to_messages(service, message_ids, [label_id])

async def detect_user_label_feedback(service, processed_message_ids: List[str]) -> Dict[str, List[str]]:
    """
    Detects user feedback by checking if they've modified our category labels.
    
    Args:
        service: Gmail service instance
        processed_message_ids: List of message IDs we've previously processed
    
    Returns:
        Dict with feedback categories: {
            'user_added_labels': [message_ids],
            'user_removed_labels': [message_ids], 
            'user_changed_categories': [message_ids]
        }
    """
    if not processed_message_ids:
        return {'user_added_labels': [], 'user_removed_labels': [], 'user_changed_categories': []}
    
    try:
        feedback = {
            'user_added_labels': [],
            'user_removed_labels': [],
            'user_changed_categories': []
        }
        
        # Get our category label IDs
        category_label_ids = await ensure_all_category_labels_exist(service)
        our_label_ids = set(category_label_ids.values())
        
        # Check each processed message for label changes
        batch_size = 50
        for i in range(0, len(processed_message_ids), batch_size):
            batch = processed_message_ids[i:i + batch_size]
            
            for message_id in batch:
                try:
                    # Get current message labels
                    message = service.users().messages().get(
                        userId='me',
                        id=message_id,
                        format='minimal'
                    ).execute()
                    
                    current_labels = set(message.get('labelIds', []))
                    our_labels_on_message = current_labels & our_label_ids
                    
                    # Check for user modifications
                    if len(our_labels_on_message) == 0:
                        # User might have removed our labels
                        feedback['user_removed_labels'].append(message_id)
                    elif len(our_labels_on_message) > 1:
                        # User might have added multiple category labels (unusual)
                        feedback['user_changed_categories'].append(message_id)
                    
                    # Check if user added non-category labels to our categorized messages
                    user_labels = current_labels - our_label_ids - {'INBOX', 'UNREAD', 'IMPORTANT'}
                    if user_labels and our_labels_on_message:
                        feedback['user_added_labels'].append(message_id)
                        
                except Exception as e:
                    logger.warning(f"Error checking message {message_id} for user feedback: {e}")
                    continue
        
        # Log learning signals
        total_feedback = sum(len(msgs) for msgs in feedback.values())
        if total_feedback > 0:
            logger.info(f"Detected user label feedback on {total_feedback} messages: {feedback}")
        
        return feedback
        
    except Exception as e:
        logger.error(f"Error detecting user label feedback: {e}")
        return {'user_added_labels': [], 'user_removed_labels': [], 'user_changed_categories': []}

async def store_user_feedback_signals(user_id: str, feedback: Dict[str, List[str]]) -> bool:
    """
    Stores user feedback signals for future model improvement.
    
    Args:
        user_id: User ID
        feedback: Feedback data from detect_user_label_feedback
    
    Returns:
        bool: True if successful
    """
    try:
        # For now, just log the feedback signals
        # In the future, this could store in a database for model training
        
        total_signals = sum(len(msgs) for msgs in feedback.values())
        if total_signals > 0:
            logger.info(f"Storing {total_signals} user feedback signals for user {user_id}")
            
            # Log specific feedback types
            for feedback_type, message_ids in feedback.items():
                if message_ids:
                    logger.info(f"User {user_id} - {feedback_type}: {len(message_ids)} messages")
        
        return True
        
    except Exception as e:
        logger.error(f"Error storing user feedback signals: {e}")
        return False

async def learn_from_user_behavior(service, user_id: str) -> Dict[str, Any]:
    """
    Comprehensive user behavior learning function.
    
    Args:
        service: Gmail service instance
        user_id: User ID
    
    Returns:
        Dict with learning results
    """
    try:
        # Get processed label to find messages we've classified
        processed_label_id = await ensure_processed_label_exists(service)
        processed_message_ids = list(await get_processed_message_ids(service, processed_label_id))
        
        if not processed_message_ids:
            return {'status': 'no_processed_messages', 'feedback_count': 0}
        
        # Detect user feedback
        feedback = await detect_user_label_feedback(service, processed_message_ids)
        
        # Store feedback signals
        await store_user_feedback_signals(user_id, feedback)
        
        # Calculate feedback summary
        feedback_count = sum(len(msgs) for msgs in feedback.values())
        
        return {
            'status': 'success',
            'processed_messages_checked': len(processed_message_ids),
            'feedback_count': feedback_count,
            'feedback_breakdown': {k: len(v) for k, v in feedback.items()}
        }
        
    except Exception as e:
        logger.error(f"Error learning from user behavior for user {user_id}: {e}")
        return {'status': 'error', 'error': str(e)}