import logging
from typing import Tuple, Optional
import asyncio # Import asyncio for running sync code in async context

logger = logging.getLogger(__name__)

import os
from typing import Dict, Any # Added for type hinting

import firebase_admin
from firebase_admin import auth, credentials
from fastapi import Depends, HTTPException, Request, status


# --- Firebase Setup ---
# Flag to track if Firebase Admin SDK is properly initialized
FIREBASE_INITIALIZED = False
FIREBASE_KEY_PATH_OR_JSON = os.getenv("FIREBASE_ADMIN_SDK_KEY_PATH")

if not firebase_admin._apps:
    if not FIREBASE_KEY_PATH_OR_JSON:
        logger.warning("FIREBASE_ADMIN_SDK_KEY_PATH environment variable not set. JWT validation will be unavailable.")
    else:
        try:
            cred = None
            # If the value is a path to a file and it exists, use it
            if os.path.exists(FIREBASE_KEY_PATH_OR_JSON):
                cred = credentials.Certificate(FIREBASE_KEY_PATH_OR_JSON)
                logger.info(f"Firebase Admin SDK initialized from file: {FIREBASE_KEY_PATH_OR_JSON}")
            # If the value looks like raw JSON (starts with '{'), parse it
            elif FIREBASE_KEY_PATH_OR_JSON.strip().startswith('{'):
                import json
                key_dict = json.loads(FIREBASE_KEY_PATH_OR_JSON)
                cred = credentials.Certificate(key_dict)
                logger.info("Firebase Admin SDK initialized from raw JSON key in env var.")
            else:
                logger.warning(f"FIREBASE_ADMIN_SDK_KEY_PATH is set but not a valid file path or JSON: {FIREBASE_KEY_PATH_OR_JSON}. JWT validation will be unavailable.")
            if cred:
                firebase_admin.initialize_app(cred)
                FIREBASE_INITIALIZED = True
                logger.info("Firebase Admin SDK initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize Firebase Admin SDK: {e}", exc_info=True)

# --- Authentication Dependencies ---

async def validate_firebase_jwt(token: str) -> Tuple[bool, Optional[str]]:
    """
    Validates a Firebase ID token using the Firebase Admin SDK.

    Args:
        token: The Firebase ID token string.

    Returns:
        A tuple containing:
        - bool: True if the token is valid, False otherwise.
        - Optional[str]: The user ID (uid) from the token if valid, None otherwise.
    """
    if not FIREBASE_INITIALIZED:
        logger.error("Firebase Admin SDK not initialized. Cannot verify token.")
        return False, None

    try:
        # firebase_admin.auth.verify_id_token is synchronous, run it in a thread pool
        # to avoid blocking the event loop in our async function.
        decoded_token = await asyncio.to_thread(auth.verify_id_token, token)
        user_id = decoded_token.get("uid")
        if user_id:
            logger.debug(f"Firebase JWT validated successfully for user_id: {user_id}")
            return True, user_id
        else:
            # This case should technically not happen if verify_id_token succeeds
            # as 'uid' is a standard claim, but handle defensively.
            logger.error("Firebase JWT validated but 'uid' claim missing.")
            return False, None
            
    except auth.ExpiredIdTokenError:
        logger.warning(f"Firebase JWT validation failed: Token expired.")
        return False, None
    except auth.InvalidIdTokenError as e:
        logger.warning(f"Firebase JWT validation failed: Invalid token - {e}")
        return False, None
    except Exception as e:
        # Catch any other unexpected errors during verification
        logger.error(f"Unexpected error validating Firebase JWT: {e}", exc_info=True)
        return False, None 

