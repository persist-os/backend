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
        API endpoints require authentication using API keys.
        
        ## Rate Limiting
        Please refer to the rate limits in the response headers.
        """,
        routes=app.routes,
    )

    # Add security scheme
    openapi_schema["components"]["securitySchemes"] = {
        "ApiKeyAuth": {
            "type": "apiKey",
            "in": "header",
            "name": "X-API-Key",
            "description": "API key for authentication"
        }
    }

    # Add global security requirement
    openapi_schema["security"] = [{"ApiKeyAuth": []}]

    # Add server information
    openapi_schema["servers"] = [
        {
            "url": "https://content-backend-216038426364.us-central1.run.app",
            "description": "Production server"
        },
        {
            "url": "http://localhost:8080",
            "description": "Local development server"
        }
    ]

    app.openapi_schema = openapi_schema
    return app.openapi_schema 