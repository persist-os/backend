from typing import List
import os
from fastapi.openapi.utils import get_openapi
from fastapi import FastAPI

def custom_openapi(app):
    if app.openapi_schema:
        return app.openapi_schema

    # Get backend domain from environment for documentation
    backend_domain = os.getenv("BACKEND_DOMAIN", "localhost:8000")

    openapi_schema = get_openapi(
        title="Content Backend API",
        version="0.0.1",
        description="""
        # Content Backend API Documentation

        This API provides endpoints for AI-powered content creation and optimization.

        ## Authentication
        All authenticated endpoints require an API key sent as:

        ```http
        Authorization: Bearer APIKEYHERE
        ```
        - Do not include any other prefix or quotes.
        - OAuth callback endpoints do NOT require authentication.

        ## Rate Limiting
        Please refer to the rate limits in the response headers.

        ## CORS
        This API supports CORS for configured origins.
        - Local development: http://localhost:8080, http://localhost:3000
        - Production: Configured via BACKEND_DOMAIN and FRONTEND_DOMAIN environment variables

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
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "description": "Send your API key as Authorization: Bearer APIKEYHERE. Do not include any other prefix or quotes."
        }
    }

    # Apply security globally to all endpoints (except OAuth callbacks)
    openapi_schema["security"] = [
        {"BearerAuth": []}
    ]

    # Build servers list from environment
    servers = [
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
    ]

    # Add production server if BACKEND_DOMAIN is configured
    if backend_domain and backend_domain != "localhost:8000":
        servers.append({
            "url": f"https://{backend_domain}",
            "description": "Production server",
            "variables": {
                "cors": {
                    "default": "true",
                    "description": "CORS is enabled for this server"
                }
            }
        })

    openapi_schema["servers"] = servers

    # Remove global security requirements from OAuth callback endpoints
    for path, path_item in openapi_schema["paths"].items():
        if path in [
            "/instagram/oauth/callback",
            "/instagram/auth-url",
            "/youtube/oauth/callback",
            "/gmail/oauth/callback",
            "/instagram/full-profile-collect",
            "/youtube/full-profile-collect",
            "/gmail/full-profile-collect",
        ]:
            for method in path_item.values():
                if "security" in method:
                    del method["security"]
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
