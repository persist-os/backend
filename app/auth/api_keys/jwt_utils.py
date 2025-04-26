import os
import logging
import asyncio

import firebase_admin
from firebase_admin import credentials, auth
from fastapi import FastAPI, Depends, HTTPException, Request, status

logger = logging.getLogger(__name__)

# Path to the Firebase service account key
FIREBASE_KEY_PATH = os.getenv("FIREBASE_ADMIN_SDK_KEY_PATH")

# Flag to track if Firebase Admin SDK is properly initialized
FIREBASE_INITIALIZED = False

# Initialize FastAPI app
app = FastAPI()

@app.on_event("startup")
def initialize_firebase() -> None:
    """
    Initialize the Firebase Admin SDK once when the FastAPI app starts.
    """
    global FIREBASE_INITIALIZED

    if firebase_admin._apps:
        logger.info("Firebase Admin SDK already initialized.")
        FIREBASE_INITIALIZED = True
        return

    if not FIREBASE_KEY_PATH:
        logger.warning(
            "FIREBASE_ADMIN_SDK_KEY_PATH environment variable not set. "
            "Firebase initialization skipped; JWT validation will be unavailable."
        )
        return

    if not os.path.exists(FIREBASE_KEY_PATH):
        logger.warning(
            f"Firebase key file not found at: {FIREBASE_KEY_PATH}. "
            "JWT validation will be unavailable."
        )
        return

    try:
        cred = credentials.Certificate(FIREBASE_KEY_PATH)
        firebase_admin.initialize_app(cred)
        FIREBASE_INITIALIZED = True
        logger.info("Firebase Admin SDK initialized successfully.")
    except Exception as e:
        logger.error(
            f"Failed to initialize Firebase Admin SDK from {FIREBASE_KEY_PATH}: {e}",
            exc_info=True
        )

async def validate_firebase_jwt(token: str) -> str:
    """
    Validate a Firebase ID token and return the user UID.

    Raises HTTPException on invalid/expired tokens or initialization errors.
    """
    if not FIREBASE_INITIALIZED:
        logger.error("Firebase Admin SDK not initialized.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication service unavailable."
        )

    try:
        # Run the synchronous verify_id_token in a thread pool
        decoded_token = await asyncio.to_thread(auth.verify_id_token, token)
        uid = decoded_token.get("uid")
        if not uid:
            logger.error("Token verified but 'uid' claim is missing.")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token."
            )
        logger.debug(f"Token validated for UID: {uid}")
        return uid

    except auth.ExpiredIdTokenError:
        logger.warning("Firebase JWT validation failed: Token expired.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token expired."
        )

    except auth.InvalidIdTokenError as e:
        logger.warning(f"Firebase JWT validation failed: Invalid token - {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token."
        )

    except Exception as e:
        logger.error(f"Unexpected error during token validation: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication error."
        )

async def get_current_user(request: Request) -> str:
    """
    FastAPI dependency to extract and validate the Firebase JWT from the Authorization header.
    Returns the authenticated user's UID.
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header missing or malformed."
        )

    token = auth_header.split(" ")[1]
    return await validate_firebase_jwt(token)

# Example of a protected route
@app.get("/protected")
async def protected_route(user_id: str = Depends(get_current_user)):
    return {"message": "Access granted", "user_id": user_id}