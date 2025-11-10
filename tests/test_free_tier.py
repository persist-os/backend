"""
Integration tests for free tier initialization.
Tests the Convex-only free tier flow.
"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.subscription.free_tier import initialize_free_tier
from fastapi import HTTPException


@pytest.mark.asyncio
async def test_initialize_free_tier_new_user():
    """Test free tier initialization for a new user (no existing subscription)"""
    
    # Mock Convex functions - patch where they're imported FROM
    with patch('app.convex_toolkit.api.stripe_convex.get_subscription_from_db', new_callable=AsyncMock) as mock_get:
        with patch('app.convex_toolkit.api.stripe_convex.save_subscription_to_db', new_callable=AsyncMock) as mock_save:
            # Setup: No existing subscription
            mock_get.return_value = None
            mock_save.return_value = {"success": True}
            
            # Execute
            result = await initialize_free_tier("test_user_123", "test@example.com", "Test User")
            
            # Verify
            assert result["success"] is True
            assert result["data"]["plan"] == "free"
            assert result["data"]["included_requests"] == 50
            
            # Verify Convex was called
            mock_get.assert_called_once_with("test_user_123")
            mock_save.assert_called_once()
            
            # Verify subscription data structure
            call_args = mock_save.call_args[0][0]
            assert call_args["userId"] == "test_user_123"
            assert call_args["customerId"] is None
            assert call_args["subscriptionId"] is None
            assert call_args["includedRequests"] == 50
            assert call_args["usedRequests"] == 0


@pytest.mark.asyncio
async def test_initialize_free_tier_existing_user():
    """Test free tier initialization is idempotent (existing subscription)"""
    
    with patch('app.convex_toolkit.api.stripe_convex.get_subscription_from_db', new_callable=AsyncMock) as mock_get:
        with patch('app.convex_toolkit.api.stripe_convex.save_subscription_to_db', new_callable=AsyncMock) as mock_save:
            # Setup: User already has subscription
            mock_get.return_value = {
                "plan": "free",
                "includedRequests": 50
            }
            
            # Execute
            result = await initialize_free_tier("test_user_123", "test@example.com", "Test User")
            
            # Verify: Returns existing subscription, doesn't create new
            assert result["success"] is True
            assert "already exists" in result["message"].lower()
            
            # Verify Convex save was NOT called
            mock_save.assert_not_called()


@pytest.mark.asyncio
async def test_initialize_free_tier_convex_failure():
    """Test error handling when Convex save fails"""
    
    with patch('app.convex_toolkit.api.stripe_convex.get_subscription_from_db', new_callable=AsyncMock) as mock_get:
        with patch('app.convex_toolkit.api.stripe_convex.save_subscription_to_db', new_callable=AsyncMock) as mock_save:
            # Setup: Convex save fails
            mock_get.return_value = None
            mock_save.return_value = {"success": False, "error": "Database error"}
            
            # Execute & Verify: Should raise HTTPException
            with pytest.raises(HTTPException) as exc_info:
                await initialize_free_tier("test_user_123", "test@example.com", "Test User")
            
            assert exc_info.value.status_code == 500


@pytest.mark.asyncio
async def test_initialize_free_tier_exception_handling():
    """Test error handling when unexpected exception occurs"""
    
    with patch('app.convex_toolkit.api.stripe_convex.get_subscription_from_db', new_callable=AsyncMock) as mock_get:
        # Setup: Convex throws unexpected error
        mock_get.side_effect = ValueError("Unexpected database error")
        
        # Execute & Verify: Should raise HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await initialize_free_tier("test_user_123", "test@example.com", "Test User")
        
        assert exc_info.value.status_code == 500
        assert "Unexpected database error" in str(exc_info.value.detail)

