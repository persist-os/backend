"""
Notification service for sending various types of notifications to users.
"""
import logging
from typing import Optional, Dict, Any

from app.convex_toolkit.api.notifications_convex import create_notification
from app.convex_toolkit.api.users_convex import get_user_preferences

logger = logging.getLogger(__name__)


class NotificationService:
    """Service for handling all user notifications."""
    
    async def send_widget_notification(
        self,
        user_id: str,
        widget_id: str,
        output_id: str,
        widget_title: str,
        quality_score: float,
        is_scheduled: bool = False
    ) -> bool:
        """
        Send a notification to the user about a completed widget execution.
        
        Args:
            user_id: ID of the user to notify
            widget_id: ID of the widget that was executed
            output_id: ID of the output that was generated
            widget_title: Title of the widget
            quality_score: Quality score of the output (0-1)
            is_scheduled: Whether this was a scheduled execution
            
        Returns:
            True if notification was sent successfully, False otherwise
        """
        try:
            # Check user preferences
            prefs = await get_user_preferences(user_id)
            notification_prefs = prefs.get("notifications", {})
            
            # Check if user has disabled widget notifications
            if not notification_prefs.get("widget_updates", True):
                logger.debug(f"[NOTIFICATION] Widget notifications disabled for user {user_id}")
                return False
            
            # Determine notification message based on quality and schedule
            if quality_score < 0.6:
                # Low quality - only notify if it was scheduled
                if not is_scheduled:
                    logger.debug(
                        f"[NOTIFICATION] Skipping low quality notification for manual execution - "
                        f"widget: {widget_id}, quality: {quality_score:.2f}"
                    )
                    return False
                
                message = (
                    f"Your scheduled widget '{widget_title}' completed, but the output quality "
                    "was lower than expected. Please review the results."
                )
                notification_type = "widget_quality_warning"
            else:
                # Good quality - notify based on schedule
                if is_scheduled:
                    message = f"Your scheduled widget '{widget_title}' has new results ready!"
                    notification_type = "scheduled_widget_complete"
                else:
                    message = f"Your widget '{widget_title}' has finished processing!"
                    notification_type = "widget_complete"
            
            # Create the notification
            notification_data = {
                "user_id": user_id,
                "type": notification_type,
                "title": f"Widget {'Scheduled ' if is_scheduled else ''}Complete: {widget_title}",
                "message": message,
                "action_url": f"/widgets/{widget_id}/outputs/{output_id}",
                "metadata": {
                    "widget_id": widget_id,
                    "output_id": output_id,
                    "quality_score": quality_score,
                    "is_scheduled": is_scheduled
                }
            }
            
            result = await create_notification(notification_data)
            
            if result.get("success"):
                logger.info(
                    f"[NOTIFICATION] Sent {notification_type} notification to user {user_id} "
                    f"for widget {widget_id} (quality: {quality_score:.2f})"
                )
                return True
            else:
                logger.error(
                    f"[NOTIFICATION] Failed to send {notification_type} notification to user {user_id}: "
                    f"{result.get('error', 'Unknown error')}"
                )
                return False
                
        except Exception as e:
            logger.error(
                f"[NOTIFICATION] Error sending widget notification to user {user_id}: {str(e)}",
                exc_info=True
            )
            return False
    
    async def send_widget_failure_notification(
        self,
        user_id: str,
        widget_id: str,
        widget_title: str,
        error_message: str
    ) -> bool:
        """
        Send a notification to the user about a failed widget execution.
        
        Args:
            user_id: ID of the user to notify
            widget_id: ID of the widget that failed
            widget_title: Title of the widget
            error_message: Error message from the failure
            
        Returns:
            True if notification was sent successfully, False otherwise
        """
        try:
            # Check user preferences
            prefs = await get_user_preferences(user_id)
            notification_prefs = prefs.get("notifications", {})
            
            # Check if user has disabled error notifications
            if not notification_prefs.get("errors", True):
                logger.debug(f"[NOTIFICATION] Error notifications disabled for user {user_id}")
                return False
            
            # Create the notification
            notification_data = {
                "user_id": user_id,
                "type": "widget_error",
                "title": f"Widget Failed: {widget_title}",
                "message": f"The widget '{widget_title}' failed to execute: {error_message}",
                "action_url": f"/widgets/{widget_id}",
                "metadata": {
                    "widget_id": widget_id,
                    "error_message": error_message
                }
            }
            
            result = await create_notification(notification_data)
            
            if result.get("success"):
                logger.info(
                    f"[NOTIFICATION] Sent widget error notification to user {user_id} "
                    f"for widget {widget_id}"
                )
                return True
            else:
                logger.error(
                    f"[NOTIFICATION] Failed to send widget error notification to user {user_id}: "
                    f"{result.get('error', 'Unknown error')}"
                )
                return False
                
        except Exception as e:
            logger.error(
                f"[NOTIFICATION] Error sending widget failure notification to user {user_id}: {str(e)}",
                exc_info=True
            )
            return False
