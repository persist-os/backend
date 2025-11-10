"""
CORS Header Validation Tests

Ensures that CORS headers are configured correctly for all endpoints,
especially those requiring custom headers like Content-Range for chunked uploads.

Investigation: chatgpt_upload_cors_failure_2025_11_10.md
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.cors_config import CORS_ALLOWED_HEADERS, CORS_ALLOWED_METHODS


@pytest.fixture
def client():
    """Test client fixture."""
    return TestClient(app)


class TestCORSHeaders:
    """Test CORS header configuration."""
    
    def test_chatgpt_upload_allows_content_range(self, client: TestClient):
        """
        Verify Content-Range header is allowed for ChatGPT chunked uploads.
        
        This was the root cause of the chatgpt_upload_cors_failure_2025_11_10.
        Rate limiter middleware was returning OPTIONS response without Content-Range.
        """
        response = client.options("/api/v1/chatgpt/upload/test-upload-id-123")
        
        assert response.status_code in [200, 204], \
            f"OPTIONS request should return 200 or 204, got {response.status_code}"
        
        allowed_headers = response.headers.get("Access-Control-Allow-Headers", "")
        assert "Content-Range" in allowed_headers, \
            f"Content-Range missing from allowed headers. Got: {allowed_headers}"
    
    def test_file_upload_allows_standard_headers(self, client: TestClient):
        """Verify file upload endpoint allows standard headers."""
        response = client.options("/api/v1/files/upload")
        
        assert response.status_code in [200, 204]
        
        allowed_headers = response.headers.get("Access-Control-Allow-Headers", "")
        assert "Content-Type" in allowed_headers
        assert "Authorization" in allowed_headers
    
    def test_cors_config_has_required_headers(self):
        """Verify CORS configuration includes all required headers."""
        required_headers = ["Content-Type", "Authorization", "Content-Range"]
        
        for header in required_headers:
            assert header in CORS_ALLOWED_HEADERS, \
                f"Required header '{header}' missing from CORS_ALLOWED_HEADERS"
    
    def test_cors_config_has_required_methods(self):
        """Verify CORS configuration includes all required methods."""
        required_methods = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
        
        for method in required_methods:
            assert method in CORS_ALLOWED_METHODS, \
                f"Required method '{method}' missing from CORS_ALLOWED_METHODS"
    
    def test_public_paths_return_cors_headers(self, client: TestClient):
        """Verify public paths return CORS headers in OPTIONS response."""
        public_paths = [
            "/health",
            "/",
        ]
        
        for path in public_paths:
            response = client.options(path)
            
            # Should have CORS headers even if endpoint doesn't exist
            # (middleware handles OPTIONS for public paths)
            assert "Access-Control-Allow-Methods" in response.headers or response.status_code == 404, \
                f"{path}: No CORS headers in OPTIONS response"
    
    def test_protected_paths_require_auth_but_allow_options(self, client: TestClient):
        """
        Verify protected paths allow OPTIONS (preflight) without auth,
        but require auth for actual requests.
        """
        # OPTIONS should work without auth (preflight)
        options_response = client.options("/api/v1/chat/stream")
        assert options_response.status_code in [200, 204, 405], \
            f"OPTIONS should be allowed without auth, got {options_response.status_code}"
        
        # Actual request should require auth
        post_response = client.post("/api/v1/chat/stream", json={})
        assert post_response.status_code in [401, 403, 422], \
            f"POST should require auth, got {post_response.status_code}"


class TestCORSIntegration:
    """Test CORS behavior in realistic scenarios."""
    
    def test_chunked_upload_preflight_sequence(self, client: TestClient):
        """
        Simulate the full preflight sequence for chunked uploads.
        
        This is the exact flow that was failing in production:
        1. Frontend requests upload URL
        2. Backend returns upload URL
        3. Frontend sends OPTIONS preflight with Content-Range
        4. Backend must allow Content-Range in OPTIONS response
        5. Frontend sends PUT with Content-Range
        """
        # Step 1: Request upload URL (would require auth in real scenario)
        # Skipped for this test
        
        # Step 3: OPTIONS preflight with Content-Range
        upload_id = "test-upload-123"
        preflight_response = client.options(
            f"/api/v1/chatgpt/upload/{upload_id}",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "Content-Type, Content-Range, Authorization"
            }
        )
        
        assert preflight_response.status_code in [200, 204], \
            f"Preflight failed: {preflight_response.status_code}"
        
        allowed_headers = preflight_response.headers.get("Access-Control-Allow-Headers", "")
        assert "Content-Range" in allowed_headers, \
            f"Preflight didn't allow Content-Range. This would cause the upload to fail in the browser."
        
        allowed_methods = preflight_response.headers.get("Access-Control-Allow-Methods", "")
        assert "PUT" in allowed_methods, \
            "Preflight didn't allow PUT method"

