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
            "url": "https://content-backend-216038426364.us-central1.run.app",
            "description": "Production server",
            "variables": {
                "cors": {
                    "default": "true",
                    "description": "CORS is enabled for this server"
                }
            }
        },
        {
            "url": "http://localhost:8080",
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
