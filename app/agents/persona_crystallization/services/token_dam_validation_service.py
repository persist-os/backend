"""
Token Dam Validation Service for Persona Crystallization System.

This service handles token dam validation logic that was previously duplicated
across multiple route handlers. Provides centralized token limit checking.
"""

import logging
from typing import Dict, Any, Optional
from app.models.persona_crystallization_errors import ValidationError
from app.convex_toolkit.api.base import call_convex_api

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
            # Use the proper HTTP endpoint instead of calling Convex function directly
            dam_status_response = await call_convex_api(
                "api/token-dam/is-processing-allowed", 
                method="GET",
                args={"userId": user_id}
            )
            
            if dam_status_response.get("success") and dam_status_response.get("data"):
                dam_status = dam_status_response["data"]
                if not dam_status.get("allowed", True):
                    reason = dam_status.get("reasonBlocked", "Token limit exceeded")
                    self.logger.info(f"[{operation_name}] Request {request_id}: BLOCKED by token dam - {reason}")
                    raise ValidationError(
                        detail=f"Operation blocked by usage limits: {reason}. Please wait or upgrade your plan.",
                        field_errors=[f"token_dam_blocked: {reason}"],
                        request_id=request_id
                    )
                else:
                    self.logger.info(f"[{operation_name}] Request {request_id}: Token dam check passed - operation allowed")
            else:
                self.logger.info(f"[{operation_name}] Request {request_id}: Token dam check failed, but allowing operation (fail-open)")
                
        except ValidationError:
            # Re-raise validation errors
            raise
        except Exception as dam_error:
            self.logger.warning(f"[{operation_name}] Request {request_id}: Token dam validation error: {str(dam_error)}")
            # Fail-open: if we can't check the dam, allow the operation
            # This prevents the entire system from breaking if Convex is down
    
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
            # Use the proper HTTP endpoint for getting dam status
            dam_status_response = await call_convex_api(
                "api/token-dam/status", 
                method="GET",
                args={"userId": user_id}
            )
            
            if dam_status_response.get("success") and dam_status_response.get("data"):
                dam_status = dam_status_response["data"]
                self.logger.info(f"[dam_status] Request {request_id}: Retrieved dam status for user {user_id}")
                
                return {
                    "status": "success",
                    "dam_status": dam_status,
                    "request_id": request_id
                }
            else:
                error_msg = dam_status_response.get("error", "Unknown error") if dam_status_response else "Empty response"
                self.logger.error(f"[dam_status] Request {request_id}: Failed to get dam status: {error_msg}")
                return {
                    "status": "error", 
                    "error": error_msg, 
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
        dam_status = {"accessible": False, "convex_health": False, "token_dam_endpoint": False}
        
        try:
            # Test the token dam health endpoint
            health_response = await call_convex_api(
                "api/token-dam/health", 
                method="GET",
                args={}
            )
            
            if health_response.get("success"):
                dam_status["accessible"] = True
                dam_status["convex_health"] = True
                dam_status["token_dam_endpoint"] = True
                
                self.logger.info(f"[token_dam_health] Request {request_id}: Token dam system is healthy")
                
                # Import dam trigger count from routes module if available
                try:
                    from app.routes.persona_crystallization import _dam_trigger_count
                    metrics = {"dam_triggers": _dam_trigger_count}
                except ImportError:
                    metrics = {"dam_triggers": 0}
                
                return {
                    "status": "healthy", 
                    "components": dam_status, 
                    "metrics": metrics, 
                    "request_id": request_id
                }
            else:
                dam_status["accessible"] = True  # We could reach the endpoint
                error_msg = health_response.get("error", "Unknown health check error")
                self.logger.warning(f"[token_dam_health] Request {request_id}: Token dam health check returned error: {error_msg}")
                
                return {
                    "status": "degraded", 
                    "components": dam_status, 
                    "error": error_msg,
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
            # Use the proper HTTP endpoint for getting usage stats
            stats_response = await call_convex_api(
                "api/token-dam/usage-stats", 
                method="GET",
                args={"userId": user_id, "timeRange": time_range}
            )
            
            if stats_response.get("success") and stats_response.get("data"):
                stats_data = stats_response["data"]
                self.logger.info(f"[token_usage_stats] Request {request_id}: Retrieved usage stats for user {user_id}")
                
                return {
                    "status": "success",
                    "usage_stats": stats_data,
                    "request_id": request_id
                }
            else:
                error_msg = stats_response.get("error", "Unknown error") if stats_response else "Empty response"
                self.logger.error(f"[token_usage_stats] Request {request_id}: Failed to get usage stats: {error_msg}")
                return {
                    "status": "error", 
                    "error": error_msg, 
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
