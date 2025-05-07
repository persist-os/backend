from typing import List
from fastapi.openapi.utils import get_openapi
from fastapi import FastAPI

def custom_openapi(app):
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title="Content Backend API",
        version="0.0.1",
        description="""
        # Content Backend API Documentation

        This API provides endpoints for AI-powered content creation and optimization.

        ## Features
        - Chat with AI agents
        - Content analysis and optimization
        - Platform-specific content recommendations

        ## Rate Limiting
        Please refer to the rate limits in the response headers.

        ## CORS
        This API supports CORS for the following origins:
        - Local development: http://localhost:8080, http://localhost:3000
        - Production: https://content-backend-216038426364.us-central1.run.app

        ## Chat Sessions
        The chat endpoint supports persistent sessions through the `session_id` parameter:

        ### First Message
        - Set `is_first_message: true`
        - Do not include `session_id` (it must be null)
        - The response will include a `session_id` that you should use for subsequent messages

        ### Subsequent Messages
        - Set `is_first_message: false`
        - Include the `session_id` received from the first message
        - The response will include the same `session_id`

        ### Response Format
        ```json
        {
            "response": "string",
            "status": "success",
            "session_id": "string"  // Included in all responses
        }
        ```
        """,
        routes=app.routes,
    )
    
    # Add security schemes to the OpenAPI schema
    openapi_schema["components"] = openapi_schema.get("components", {})
    openapi_schema["components"]["securitySchemes"] = {
        "ApiKeyAuth": {
            "type": "apiKey",
            "in": "header",
            "name": "x-api-key",
            "description": """Enter your API key exactly as provided (no quotes or prefixes).
            
The API key can be provided in any of these header variations:
- x-api-key (recommended)
- X-API-Key
- API-Key
- api-key
- ApiKey
- apikey

The header name is case-insensitive."""
        },
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "Enter your JWT token exactly as provided (no 'Bearer' prefix)"
        }
    }
    
    # Apply security globally to all endpoints
    # This configuration allows EITHER an API key OR a bearer token
    openapi_schema["security"] = [
        {"ApiKeyAuth": []},
        {"BearerAuth": []}
    ]

    # Add server information with CORS headers
    openapi_schema["servers"] = [
        {
            "url": "http://127.0.0.1:8000",
            "description": "Local development server",
            "variables": {
                "cors": {
                    "default": "true",
                    "description": "CORS is enabled for this server"
                }
            }
        },
        {
            "url": "https://backend.hicontent.co",
            "description": "Production server (Content)",
            "variables": {
                "cors": {
                    "default": "true",
                    "description": "CORS is enabled for this server"
                }
            }
        },
        {
            "url": "https://content-backend-216038426364.us-central1.run.app",
            "description": "Production server (Google Cloud Run)",
            "variables": {
                "cors": {
                    "default": "true",
                    "description": "CORS is enabled for this server"
                }
            }
        }
    ]

    app.openapi_schema = openapi_schema
    return app.openapi_schema

def setup_docs(app: FastAPI):
    """
    Register the custom OpenAPI schema with the FastAPI application.
    This ensures security schemes are properly applied in the documentation.
    
    Args:
        app: FastAPI application instance
    """
    app.openapi = lambda: custom_openapi(app)
