"""
Background task endpoints for email campaigns.
These endpoints are called by Cloud Tasks to send emails asynchronously.
"""

import logging
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException, status, Depends
from pydantic import BaseModel
from typing import Dict, Any, Optional

from app.campaigns.email_campaigns import send_welcome_email_task, send_persona_welcome_email_task

logger = logging.getLogger(__name__)

# Create router for background tasks (no prefix, no authentication required)
background_router = APIRouter()

# Create router for testing endpoints (with prefix and authentication)
testing_router = APIRouter()

# Request models
class WelcomeEmailTaskRequest(BaseModel):
    user_id: str
    user_name: str
    user_email: str

class PersonaWelcomeEmailTaskRequest(BaseModel):
    user_id: str
    user_name: str
    user_email: str
    persona_data: Optional[Dict[str, Any]] = None

# Response models
class EmailTaskResponse(BaseModel):
    success: bool
    message: str
    email_id: Optional[str] = None
    user_id: str
    email_type: str

# Background task endpoints
@background_router.post("/email-campaigns/send-welcome-email")
async def send_welcome_email_background_task(
    request: WelcomeEmailTaskRequest,
    http_request: Request
):
    """
    Background task endpoint to send welcome emails.
    
    This endpoint is called by Cloud Tasks to send welcome emails asynchronously.
    No authentication required as it's called internally by the task queue.
    
    Request body:
    {
        "user_id": "user_123",
        "user_name": "John Doe",
        "user_email": "john@example.com"
    }
    """
    try:
        logger.info(f"Processing welcome email background task for user {request.user_id}")
        
        # Send the welcome email
        result = await send_welcome_email_task(
            user_id=request.user_id,
            user_name=request.user_name,
            user_email=request.user_email
        )
        
        if result["success"]:
            logger.info(f"Welcome email background task completed successfully for user {request.user_id}")
            return EmailTaskResponse(
                success=True,
                message=result["message"],
                email_id=result.get("email_id"),
                user_id=request.user_id,
                email_type="welcome_email"
            )
        else:
            logger.error(f"Welcome email background task failed for user {request.user_id}: {result.get('error')}")
            return EmailTaskResponse(
                success=False,
                message=result.get("error", "Failed to send welcome email"),
                user_id=request.user_id,
                email_type="welcome_email"
            )
            
    except Exception as e:
        logger.error(f"Error in welcome email background task for user {request.user_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {str(e)}"
        )

@background_router.post("/email-campaigns/send-persona-welcome-email")
async def send_persona_welcome_email_background_task(
    request: PersonaWelcomeEmailTaskRequest,
    http_request: Request
):
    """
    Background task endpoint to send persona welcome emails.
    
    This endpoint is called by Cloud Tasks to send persona welcome emails asynchronously.
    No authentication required as it's called internally by the task queue.
    
    Request body:
    {
        "user_id": "user_123",
        "user_name": "John Doe",
        "user_email": "john@example.com",
        "persona_data": {  // Optional - will fetch from Convex if not provided
            "current_name": "The Creative Storyteller",
            "current_description": "A content creator focused on...",
            "experience_level": "Intermediate",
            "content_tone": "Friendly and engaging",
            "audience_type": "Creative professionals",
            "unique_value": "Authentic storytelling approach",
            "content_formats": ["Blog Posts", "Social Media", "Videos"]
        }
    }
    """
    try:
        logger.info(f"Processing persona welcome email background task for user {request.user_id}")
        
        # Send the persona welcome email
        result = await send_persona_welcome_email_task(
            user_id=request.user_id,
            user_name=request.user_name,
            user_email=request.user_email,
            persona_data=request.persona_data
        )
        
        if result["success"]:
            logger.info(f"Persona welcome email background task completed successfully for user {request.user_id}")
            return EmailTaskResponse(
                success=True,
                message=result["message"],
                email_id=result.get("email_id"),
                user_id=request.user_id,
                email_type="persona_welcome_email"
            )
        else:
            logger.error(f"Persona welcome email background task failed for user {request.user_id}: {result.get('error')}")
            return EmailTaskResponse(
                success=False,
                message=result.get("error", "Failed to send persona welcome email"),
                user_id=request.user_id,
                email_type="persona_welcome_email"
            )
            
    except Exception as e:
        logger.error(f"Error in persona welcome email background task for user {request.user_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {str(e)}"
        )

# Health check endpoint for email campaigns
@background_router.get("/email-campaigns/health")
async def email_campaigns_health_check():
    """
    Health check endpoint for email campaigns background tasks.
    """
    try:
        # Basic health check - could be extended to check email service status
        return {
            "status": "healthy",
            "service": "email-campaigns",
            "timestamp": datetime.now().isoformat(),
            "message": "Email campaigns background service is running"
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Health check failed: {str(e)}"
        )

# ============================================================================
# TESTING ENDPOINTS (For local development and testing)
# ============================================================================

class TestPersonaEmailRequest(BaseModel):
    user_id: str
    user_name: str
    user_email: str
    persona_data: Optional[Dict[str, Any]] = None

class TestWelcomeEmailRequest(BaseModel):
    user_id: str
    user_name: str  
    user_email: str

@testing_router.post("/email-campaigns/test/send-persona-welcome-email")
async def test_send_persona_welcome_email(
    request: TestPersonaEmailRequest,
    http_request: Request
):
    """
    Test endpoint to send a persona welcome email directly (for local development).
    
    This endpoint bypasses the Cloud Tasks queue and sends the email immediately.
    Useful for testing the email generation and sending flow locally.
    
    Request body:
    {
        "user_id": "test_user_123",
        "user_name": "John Doe",
        "user_email": "john.doe@example.com",
        "persona_data": {
            "current_name": "The Creative Storyteller",
            "current_description": "A content creator focused on authentic storytelling",
            "experience_level": "Intermediate",
            "content_tone": "Friendly and engaging",
            "audience_type": "Creative professionals",
            "unique_value": "Authentic storytelling approach",
            "content_formats": ["Blog Posts", "Social Media", "Videos"],
            "content_topics": ["Personal Growth", "Creative Process", "Industry Insights"],
            "posting_frequency": "3-4 times per week",
            "engagement_style": "Conversational and supportive"
        }
    }
    """
    try:
        logger.info(f"[TEST] Sending persona welcome email for user {request.user_id} ({request.user_email})")
        
        # Call the email sending function directly
        result = await send_persona_welcome_email_task(
            user_id=request.user_id,
            user_name=request.user_name,
            user_email=request.user_email,
            persona_data=request.persona_data
        )
        
        if result["success"]:
            logger.info(f"[TEST] Persona welcome email sent successfully for user {request.user_id}")
            return {
                "success": True,
                "message": "Persona welcome email sent successfully",
                "email_id": result.get("email_id"),
                "user_id": request.user_id,
                "email_type": "persona_welcome_email",
                "persona_name": result.get("persona_name"),
                "details": result
            }
        else:
            logger.error(f"[TEST] Failed to send persona welcome email for user {request.user_id}: {result.get('error')}")
            return {
                "success": False,
                "message": result.get("error", "Failed to send persona welcome email"),
                "user_id": request.user_id,
                "email_type": "persona_welcome_email",
                "details": result
            }
            
    except Exception as e:
        logger.error(f"[TEST] Error sending persona welcome email for user {request.user_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to send persona welcome email: {str(e)}"
        )

@testing_router.post("/email-campaigns/test/send-welcome-email")
async def test_send_welcome_email(
    request: TestWelcomeEmailRequest,
    http_request: Request
):
    """
    Test endpoint to send a welcome email directly (for local development).
    
    This endpoint bypasses the Cloud Tasks queue and sends the email immediately.
    Useful for testing the email generation and sending flow locally.
    
    Request body:
    {
        "user_id": "test_user_123",
        "user_name": "John Doe",
        "user_email": "john.doe@example.com"
    }
    """
    try:
        logger.info(f"[TEST] Sending welcome email for user {request.user_id} ({request.user_email})")
        
        # Call the email sending function directly
        result = await send_welcome_email_task(
            user_id=request.user_id,
            user_name=request.user_name,
            user_email=request.user_email
        )
        
        if result["success"]:
            logger.info(f"[TEST] Welcome email sent successfully for user {request.user_id}")
            return {
                "success": True,
                "message": "Welcome email sent successfully", 
                "email_id": result.get("email_id"),
                "user_id": request.user_id,
                "email_type": "welcome_email",
                "details": result
            }
        else:
            logger.error(f"[TEST] Failed to send welcome email for user {request.user_id}: {result.get('error')}")
            return {
                "success": False,
                "message": result.get("error", "Failed to send welcome email"),
                "user_id": request.user_id,
                "email_type": "welcome_email", 
                "details": result
            }
            
    except Exception as e:
        logger.error(f"[TEST] Error sending welcome email for user {request.user_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to send welcome email: {str(e)}"
        )

@testing_router.get("/email-campaigns/test/health")
async def test_email_campaigns_health():
    """
    Health check endpoint for email campaigns testing.
    """
    return {
        "status": "healthy",
        "service": "email-campaigns-testing",
        "message": "Email campaigns testing endpoints are available",
        "available_endpoints": [
            "POST /api/v1/email-campaigns/test/send-persona-welcome-email",
            "POST /api/v1/email-campaigns/test/send-welcome-email",
            "POST /api/v1/email-campaigns/test/validate-email-generation",
            "GET /api/v1/email-campaigns/test/health"
        ]
    }

@testing_router.post("/email-campaigns/test/validate-email-generation")
async def test_validate_email_generation(
    request: TestWelcomeEmailRequest,
    http_request: Request
):
    """
    Test endpoint to validate email generation without sending emails.
    
    This endpoint tests the AI email generation and validation process
    without actually sending any emails. Useful for testing the standardized
    email format and ensuring all required branding elements are present.
    """
    try:
        from app.agents.email_campaigns.email_agent import email_campaign_agent
        
        logger.info(f"[TEST_VALIDATION] Testing email generation for user {request.user_id}")
        
        # Test welcome email generation
        welcome_email = email_campaign_agent.generate_welcome_email(
            user_name=request.user_name,
            user_email=request.user_email
        )
        
        # Test persona email generation (with minimal persona data)
        test_persona_data = {
            "current_name": "Test Creator",
            "current_description": "A test content creator",
            "content_tone": "Professional",
            "content_formats": ["Blog Posts", "Social Media"],
            "primary_topics": ["Technology", "Business"]
        }
        
        persona_email = email_campaign_agent.generate_persona_welcome_email(
            user_name=request.user_name,
            user_email=request.user_email,
            persona_data=test_persona_data
        )
        
        # Validate both emails
        welcome_validation = email_campaign_agent.validate_email_content(welcome_email)
        persona_validation = email_campaign_agent.validate_email_content(persona_email)
        
        return {
            "success": True,
            "message": "Email generation validation completed",
            "results": {
                "welcome_email": {
                    "subject": welcome_email.subject,
                    "html_content_length": len(welcome_email.html_content),
                    "text_content_length": len(welcome_email.text_content),
                    "validation": welcome_validation
                },
                "persona_email": {
                    "subject": persona_email.subject,
                    "html_content_length": len(persona_email.html_content),
                    "text_content_length": len(persona_email.text_content),
                    "validation": persona_validation
                }
            },
            "overall_validation": {
                "welcome_email_valid": welcome_validation["is_valid"],
                "persona_email_valid": persona_validation["is_valid"],
                "all_emails_valid": welcome_validation["is_valid"] and persona_validation["is_valid"]
            }
        }
        
    except Exception as e:
        logger.error(f"[TEST_VALIDATION] Error in email generation validation: {e}", exc_info=True)
        return {
            "success": False,
            "message": f"Email generation validation failed: {str(e)}",
            "error": str(e)
        } 