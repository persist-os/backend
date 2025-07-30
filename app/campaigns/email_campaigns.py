"""
Email campaign tasks for HeyContent.
Handles welcome emails, persona completion emails, and other email campaigns.
Uses AI to generate personalized email content based on user personas.
Enhanced with Pendulum for timezone-aware email scheduling.
"""

import logging
from typing import Dict, Any, Optional, Union
import pendulum
from pendulum import DateTime

from app.utility.email_sender import send_email
from app.convex_toolkit.api.stripe_convex_usage import log_usage_event
from app.agents.email_campaigns.email_agent import email_campaign_agent
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona
from app.gmail_toolkit.time_utils import GmailTimeProcessor
import httpx

logger = logging.getLogger(__name__)

class EmailCampaignSender:
    """Handles sending of email campaigns with proper tracking and error handling."""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
    def _get_user_time_processor(self, user_timezone: Optional[str] = None) -> GmailTimeProcessor:
        """Get a time processor with optional user timezone."""
        return GmailTimeProcessor(user_timezone)
        
    async def schedule_email_campaign(
        self,
        user_id: str,
        user_name: str,
        user_email: str,
        campaign_type: str,
        send_at: Union[str, DateTime, None] = None,
        user_timezone: Optional[str] = None,
        persona_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Schedule an email campaign with timezone awareness.
        
        Args:
            user_id: The user's ID
            user_name: The user's name  
            user_email: The user's email address
            campaign_type: Type of campaign ('welcome', 'persona_welcome', etc.)
            send_at: When to send (human-readable string, DateTime, or None for optimal time)
            user_timezone: User's timezone (e.g., "America/New_York")
            persona_data: Optional persona data for personalization
            
        Returns:
            Dict containing scheduling result
        """
        try:
            time_processor = self._get_user_time_processor(user_timezone)
            
            # Calculate optimal send time
            scheduled_time = time_processor.schedule_email_send_time(send_at)
            
            self.logger.info(f"[SCHEDULE_EMAIL] Scheduling {campaign_type} for user {user_id} at {scheduled_time}")
            
            # For now, send immediately (future: implement actual scheduling)
            if campaign_type == "welcome":
                result = await self.send_welcome_email(user_id, user_name, user_email)
            elif campaign_type == "persona_welcome":
                result = await self.send_persona_welcome_email(user_id, user_name, user_email, persona_data)
            else:
                return {"success": False, "error": f"Unknown campaign type: {campaign_type}"}
            
            # Add scheduling metadata
            result["scheduled_time"] = scheduled_time.to_iso8601_string()
            result["user_timezone"] = user_timezone or "UTC"
            
            return result
            
        except Exception as e:
            self.logger.error(f"Error scheduling email campaign: {e}")
            return {
                "success": False,
                "error": f"Failed to schedule email campaign: {str(e)}"
            }
        
    async def send_welcome_email(self, user_id: str, user_name: str, user_email: str) -> Dict[str, Any]:
        """
        Send a welcome email to a new user using AI-generated content.
        
        Args:
            user_id: The user's ID
            user_name: The user's name
            user_email: The user's email address
            
        Returns:
            Dict containing success status and response data
        """
        try:
            self.logger.info(f"[WELCOME_EMAIL] Starting welcome email generation for user {user_id} ({user_email})")
            
            # Check if user has unsubscribed from emails
            from app.convex_toolkit.api.users import get_user_by_email
            user_data = await get_user_by_email(user_email)
            if user_data and user_data.get('emailUnsubscribed'):
                self.logger.info(f"[WELCOME_EMAIL] User {user_email} has unsubscribed from emails, skipping send")
                return {
                    "success": False,
                    "message": "User has unsubscribed from emails",
                    "user_id": user_id,
                    "email_type": "welcome_email"
                }
            
            # Generate personalized email content using AI
            self.logger.info(f"[WELCOME_EMAIL] Calling AI agent to generate email content for {user_name}")
            email_content = email_campaign_agent.generate_welcome_email(
                user_name=user_name,
                user_email=user_email
            )
            
            self.logger.info(f"[WELCOME_EMAIL] AI generation completed. Subject: {email_content.subject[:50]}...")
            self.logger.debug(f"[WELCOME_EMAIL] Generated HTML content length: {len(email_content.html_content)} chars")
            self.logger.debug(f"[WELCOME_EMAIL] Generated text content length: {len(email_content.text_content)} chars")
            
            subject = email_content.subject
            html_content = email_content.html_content
            text_content = email_content.text_content
            
            # Send the email
            self.logger.info(f"[WELCOME_EMAIL] Sending email to {user_email} with subject: {subject}")
            result = await send_email(
                to=[user_email],
                subject=subject,
                content=text_content,
                html_content=html_content,
                from_email="hello@heycontent.co"
            )
            
            self.logger.info(f"[WELCOME_EMAIL] Email send result: {result.get('success', False)}")
            
            # Track the email send as a usage event
            await self._track_email_event(
                user_id=user_id,
                email_type="welcome_email",
                status="success" if result["success"] else "error",
                recipient_email=user_email,
                result=result
            )
            
            if result["success"]:
                self.logger.info(f"Welcome email sent successfully to {user_email}")
                return {
                    "success": True,
                    "message": "Welcome email sent successfully",
                    "email_id": result.get("data", {}).get("id"),
                    "user_id": user_id,
                    "email_type": "welcome_email"
                }
            else:
                self.logger.error(f"Failed to send welcome email to {user_email}: {result.get('message')}")
                return {
                    "success": False,
                    "error": result.get("message", "Failed to send welcome email"),
                    "user_id": user_id,
                    "email_type": "welcome_email"
                }
                
        except Exception as e:
            self.logger.error(f"Error sending welcome email to user {user_id}: {e}", exc_info=True)
            
            # Track the error
            await self._track_email_event(
                user_id=user_id,
                email_type="welcome_email",
                status="error",
                recipient_email=user_email,
                error_message=str(e)
            )
            
            return {
                "success": False,
                "error": f"Failed to send welcome email: {str(e)}",
                "user_id": user_id,
                "email_type": "welcome_email"
            }
    
    async def send_persona_welcome_email(
        self, 
        user_id: str, 
        user_name: str, 
        user_email: str,
        persona_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Send a personalized welcome email after persona creation using AI-generated content.
        
        Args:
            user_id: The user's ID
            user_name: The user's name
            user_email: The user's email address
            persona_data: The persona data to include in the email (optional, will fetch if not provided)
            
        Returns:
            Dict containing success status and response data
        """
        try:
            self.logger.info(f"[PERSONA_EMAIL] Starting persona welcome email generation for user {user_id} ({user_email})")
            
            # Check if user has unsubscribed from emails
            from app.convex_toolkit.api.users import get_user_by_email
            user_data = await get_user_by_email(user_email)
            if user_data and user_data.get('emailUnsubscribed'):
                self.logger.info(f"[PERSONA_EMAIL] User {user_email} has unsubscribed from emails, skipping send")
                return {
                    "success": False,
                    "message": "User has unsubscribed from emails",
                    "user_id": user_id,
                    "email_type": "persona_welcome_email"
                }
            
            # Fetch full user info with persona if persona_data not provided
            if not persona_data:
                self.logger.info(f"[PERSONA_EMAIL] Fetching persona data for user {user_id}")
                user_info = await get_user_info_and_persona(user_id)
                if user_info and user_info.get('persona'):
                    persona_data = user_info['persona']
                    # Handle different persona formats
                    if isinstance(persona_data, list) and len(persona_data) > 0:
                        persona_data = persona_data[0]
                        self.logger.info(f"[PERSONA_EMAIL] Using persona from array: {persona_data.get('current_name', 'Unknown')}")
                    else:
                        self.logger.info(f"[PERSONA_EMAIL] Using persona dict: {persona_data.get('current_name', 'Unknown')}")
                else:
                    self.logger.warning(f"[PERSONA_EMAIL] No persona data found for user {user_id}")
                    persona_data = {}
            else:
                self.logger.info(f"[PERSONA_EMAIL] Using provided persona data: {persona_data.get('current_name', 'Unknown')}")
            
            # Generate personalized email content using AI
            self.logger.info(f"[PERSONA_EMAIL] Calling AI agent to generate email content for {user_name}")
            email_content = email_campaign_agent.generate_persona_welcome_email(
                user_name=user_name,
                user_email=user_email,
                persona_data=persona_data
            )
            
            self.logger.info(f"[PERSONA_EMAIL] AI generation completed. Subject: {email_content.subject[:50]}...")
            self.logger.debug(f"[PERSONA_EMAIL] Generated HTML content length: {len(email_content.html_content)} chars")
            self.logger.debug(f"[PERSONA_EMAIL] Generated text content length: {len(email_content.text_content)} chars")
            
            subject = email_content.subject
            html_content = email_content.html_content
            text_content = email_content.text_content
            
            # Send the email
            self.logger.info(f"[PERSONA_EMAIL] Sending email to {user_email} with subject: {subject}")
            result = await send_email(
                to=[user_email],
                subject=subject,
                content=text_content,
                html_content=html_content,
                from_email="hello@heycontent.co"
            )
            
            self.logger.info(f"[PERSONA_EMAIL] Email send result: {result.get('success', False)}")
            
            # Track the email send as a usage event
            await self._track_email_event(
                user_id=user_id,
                email_type="persona_welcome_email",
                status="success" if result["success"] else "error",
                recipient_email=user_email,
                result=result,
                persona_name=persona_data.get("current_name")
            )
            
            if result["success"]:
                self.logger.info(f"Persona welcome email sent successfully to {user_email}")
                return {
                    "success": True,
                    "message": "Persona welcome email sent successfully",
                    "email_id": result.get("data", {}).get("id"),
                    "user_id": user_id,
                    "email_type": "persona_welcome_email",
                    "persona_name": persona_data.get("current_name")
                }
            else:
                self.logger.error(f"Failed to send persona welcome email to {user_email}: {result.get('message')}")
                return {
                    "success": False,
                    "error": result.get("message", "Failed to send persona welcome email"),
                    "user_id": user_id,
                    "email_type": "persona_welcome_email"
                }
                
        except Exception as e:
            self.logger.error(f"Error sending persona welcome email to user {user_id}: {e}", exc_info=True)
            
            # Track the error
            await self._track_email_event(
                user_id=user_id,
                email_type="persona_welcome_email",
                status="error",
                recipient_email=user_email,
                error_message=str(e)
            )
            
            return {
                "success": False,
                "error": f"Failed to send persona welcome email: {str(e)}",
                "user_id": user_id,
                "email_type": "persona_welcome_email"
            }
    
    async def _track_email_event(
        self,
        user_id: str,
        email_type: str,
        status: str,
        recipient_email: str,
        result: Optional[Dict[str, Any]] = None,
        error_message: Optional[str] = None,
        persona_name: Optional[str] = None
    ):
        """
        Track email send events in the usage tracking system.
        
        Args:
            user_id: The user's ID
            email_type: Type of email sent (e.g., "welcome_email", "persona_welcome_email")
            status: Status of the email send ("success" or "error")
            recipient_email: Email address of the recipient
            result: Optional result from email send
            error_message: Optional error message if failed
            persona_name: Optional persona name for persona emails
        """
        try:
            import uuid
            
            request_id = str(uuid.uuid4())
            now = int(datetime.now().timestamp())
            
            # Prepare additional context for the usage event
            additional_context = {
                "email_type": email_type,
                "recipient_email": recipient_email,
                "request_id": request_id
            }
            
            if result:
                additional_context.update({
                    "email_id": result.get("data", {}).get("id"),
                    "email_result": result.get("success", False)
                })
            
            if error_message:
                additional_context["error_message"] = error_message
                
            if persona_name:
                additional_context["persona_name"] = persona_name
            
            # Log the usage event
            async with httpx.AsyncClient() as client:
                await log_usage_event(
                    user_id=user_id,
                    timestamp=now,
                    model=f"email_campaign_{email_type}",
                    status=status,
                    qty=1,
                    client=client,
                    request_id=request_id,
                    endpoint="resend.com",
                    method="POST",
                    path="/emails",
                    status_code=200 if status == "success" else 500,
                    user_agent="HeyContent-EmailCampaigns/1.0",
                    ip_address="internal"
                )
            
            self.logger.info(f"Email event tracked: {email_type} for user {user_id} - {status}")
            
        except Exception as e:
            self.logger.error(f"Failed to track email event: {e}")
            # Don't raise the error as email tracking failure shouldn't break email sending

# Global email campaign sender instance
_email_campaign_sender: Optional[EmailCampaignSender] = None

def get_email_campaign_sender() -> EmailCampaignSender:
    """Get the global email campaign sender instance."""
    global _email_campaign_sender
    if _email_campaign_sender is None:
        _email_campaign_sender = EmailCampaignSender()
    return _email_campaign_sender

# Convenience functions for different email types
async def send_welcome_email_task(user_id: str, user_name: str, user_email: str) -> Dict[str, Any]:
    """
    Background task to send a welcome email.
    
    Args:
        user_id: The user's ID
        user_name: The user's name
        user_email: The user's email address
        
    Returns:
        Dict containing success status and response data
    """
    sender = get_email_campaign_sender()
    return await sender.send_welcome_email(user_id, user_name, user_email)

async def send_persona_welcome_email_task(
    user_id: str, 
    user_name: str, 
    user_email: str,
    persona_data: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Background task to send a persona welcome email.
    
    Args:
        user_id: The user's ID
        user_name: The user's name
        user_email: The user's email address
        persona_data: The persona data to include in the email (optional, will fetch if not provided)
        
    Returns:
        Dict containing success status and response data
    """
    sender = get_email_campaign_sender()
    return await sender.send_persona_welcome_email(user_id, user_name, user_email, persona_data) 