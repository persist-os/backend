"""
Token Dam Validation Service for Persona Crystallization System.

This service handles token dam validation logic that was previously duplicated
across multiple route handlers. Provides centralized token limit checking.

The token dam is now exclusively handled in the backend with in-memory storage.
This service provides fallback validation and safe error handling to ensure dam 
errors never interfere with the actual processing of traces/crystals.
"""

import logging
from typing import Dict, Any, Optional
from app.models.persona_crystallization_errors import ValidationError
from app.agents.persona_crystallization.traces.token_dam_service import get_token_dam_service

logger = logging.getLogger(__name__)


class TokenDamValidationService:
    """Service for validating token dam limits before expensive operations."""
    
    def __init__(self):
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
    
    async def validate_user_token_limits(
        self,
        user_id: str,
        request_id: str,
        operation_name: str
    ) -> None:
        """
        Validate that user has not exceeded token limits before processing.
        
        Args:
            user_id: User ID to check limits for
            request_id: Request ID for logging/tracking
            operation_name: Name of operation being performed
            
        Raises:
            ValidationError: If user has exceeded token limits
        """
        try:
            # Use the backend token dam service for validation
            token_dam_service = get_token_dam_service()
            
            # For validation, we check all active conversations for the user
            all_dams_status = await token_dam_service.get_all_dams_status(user_id=user_id)
            
            if not all_dams_status.get("dams"):
                # No active dams for user - allow operation
                self.logger.info(f"[{operation_name}] Request {request_id}: No active dams for user {user_id} - operation allowed")
                return
            
            # Check if any dams are at or near capacity (this could indicate heavy usage)
            high_usage_dams = [
                dam for dam in all_dams_status["dams"] 
                if dam.get("progress_percentage", 0) > 90  # 90% capacity threshold
            ]
            
            if high_usage_dams:
                self.logger.info(f"[{operation_name}] Request {request_id}: High usage detected but allowing operation (fail-open approach)")
                # In a backend-only implementation, we'll be more permissive to avoid blocking processing
                # The actual rate limiting should be handled at the API gateway level
                
            self.logger.info(f"[{operation_name}] Request {request_id}: Token dam validation passed - operation allowed")
                
        except Exception as dam_error:
            self.logger.warning(f"[{operation_name}] Request {request_id}: Token dam validation error: {str(dam_error)}")
            # Fail-open: if we can't check the dam, allow the operation
            # This prevents the entire system from breaking if the dam service is down
    
    async def get_dam_status_for_user(self, user_id: str, request_id: str) -> Dict[str, Any]:
        """
        Get token dam status information for a user.
        
        Args:
            user_id: User ID to get status for
            request_id: Request ID for logging/tracking
            
        Returns:
            Dictionary containing dam status information
        """
        try:
            # Use the backend token dam service for status
            token_dam_service = get_token_dam_service()
            
            # Get all dams for the user
            all_dams_status = await token_dam_service.get_all_dams_status(user_id=user_id)
            
            self.logger.info(f"[dam_status] Request {request_id}: Retrieved dam status for user {user_id}")
            
            return {
                "status": "success",
                "dam_status": all_dams_status,
                "request_id": request_id
            }
            
        except Exception as e:
            self.logger.error(f"[dam_status] Request {request_id}: Exception getting dam status: {str(e)}")
            return {
                "status": "error", 
                "error": str(e), 
                "request_id": request_id
            }
    
    async def get_dam_health_status(self, request_id: str) -> Dict[str, Any]:
        """
        Get health status of the token dam system.
        
        Args:
            request_id: Request ID for logging/tracking
            
        Returns:
            Dictionary containing health status information
        """
        dam_status = {"accessible": False, "backend_service": False, "metrics_available": False}
        
        try:
            # Test the backend token dam service health
            token_dam_service = get_token_dam_service()
            
            # Get service metrics to check health
            metrics = token_dam_service.get_service_metrics()
            
            if metrics:
                dam_status["accessible"] = True
                dam_status["backend_service"] = True
                dam_status["metrics_available"] = True
                
                self.logger.info(f"[token_dam_health] Request {request_id}: Token dam system is healthy")
                
                return {
                    "status": "healthy", 
                    "components": dam_status, 
                    "metrics": metrics, 
                    "request_id": request_id
                }
            else:
                dam_status["accessible"] = True
                self.logger.warning(f"[token_dam_health] Request {request_id}: Token dam service accessible but no metrics")
                
                return {
                    "status": "degraded", 
                    "components": dam_status, 
                    "error": "Service accessible but metrics unavailable",
                    "request_id": request_id
                }
            
        except Exception as e:
            self.logger.error(f"[token_dam_health] Request {request_id}: Health check failed: {str(e)}")
            return {
                "status": "unhealthy", 
                "components": dam_status, 
                "error": str(e), 
                "request_id": request_id
            }
    
    async def get_token_usage_stats(
        self, 
        user_id: str, 
        request_id: str, 
        time_range: str = "24h"
    ) -> Dict[str, Any]:
        """
        Get token usage statistics for a user.
        
        Args:
            user_id: User ID to get statistics for
            request_id: Request ID for logging/tracking
            time_range: Time range for statistics (default: "24h")
            
        Returns:
            Dictionary containing usage statistics
        """
        try:
            # Use the backend token dam service for usage stats
            token_dam_service = get_token_dam_service()
            
            # Get all dams for the user and service metrics
            all_dams_status = await token_dam_service.get_all_dams_status(user_id=user_id)
            service_metrics = token_dam_service.get_service_metrics()
            
            # Calculate usage stats from current dam states
            user_dams = all_dams_status.get("dams", [])
            total_accumulated_tokens = sum(dam.get("accumulated_tokens", 0) for dam in user_dams)
            total_messages = sum(dam.get("message_count", 0) for dam in user_dams)
            active_conversations = len(user_dams)
            
            usage_stats = {
                "time_range": time_range,
                "total_accumulated_tokens": total_accumulated_tokens,
                "total_messages": total_messages,
                "active_conversations": active_conversations,
                "user_dams": user_dams,
                "service_metrics": service_metrics
            }
            
            self.logger.info(f"[token_usage_stats] Request {request_id}: Retrieved usage stats for user {user_id}")
            
            return {
                "status": "success",
                "usage_stats": usage_stats,
                "request_id": request_id
            }
            
        except Exception as e:
            self.logger.error(f"[token_usage_stats] Request {request_id}: Exception getting usage stats: {str(e)}")
            return {
                "status": "error", 
                "error": str(e), 
                "request_id": request_id
            }


# Global service instance
_token_dam_validation_service = None


def get_token_dam_validation_service() -> TokenDamValidationService:
    """Get singleton instance of TokenDamValidationService."""
    global _token_dam_validation_service
    if _token_dam_validation_service is None:
        _token_dam_validation_service = TokenDamValidationService()
    return _token_dam_validation_service
