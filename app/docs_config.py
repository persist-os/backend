from typing import List
from fastapi.openapi.utils import get_openapi

def custom_openapi(app):
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title="Content Backend API",
        version="1.0.0",
        description="""
        # Content Backend API Documentation

        This API provides endpoints for AI-powered content creation and optimization.

        ## Features
        - Chat with AI agents
        - Content analysis and optimization
        - Platform-specific content recommendations

        ## Authentication
        API endpoints require a Bearer token (Google Cloud ID Token).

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

    # Add bearer token security scheme for Google Cloud Run
    openapi_schema["components"]["securitySchemes"] = {
        "bearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "Google Cloud ID token (JWT) for authentication"
        }
    }

    # Apply the bearer token scheme globally
    openapi_schema["security"] = [{"bearerAuth": []}]

    # Add server information with CORS headers
    openapi_schema["servers"] = [
        {
            "url": "https://backend.divertissement.ai",
            "description": "Production server (Divertissement)",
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
        },
        {
            "url": "http://127.0.0.1:8000",
            "description": "Local development server",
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
