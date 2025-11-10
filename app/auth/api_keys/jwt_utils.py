import logging
from typing import Tuple, Optional
import asyncio # Import asyncio for running sync code in async context

logger = logging.getLogger(__name__)

from app.auth.firebase_admin_singleton import get_auth, get_admin_app
from app.utility.log_sanitizer import sanitize_user_id_for_log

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
    try:
        # Ensure Firebase Admin is initialized
        get_admin_app()
        auth = get_auth()
        # firebase_admin.auth.verify_id_token is synchronous, run it in a thread pool
        # to avoid blocking the event loop in our async function.
        decoded_token = await asyncio.to_thread(auth.verify_id_token, token)
        user_id = decoded_token.get("uid")
        if user_id:
            user_hash = sanitize_user_id_for_log(user_id)
            logger.debug(f"Firebase JWT validated successfully for user_id: {user_hash}")
            return True, user_id
        else:
            # This case should technically not happen if verify_id_token succeeds
            # as 'uid' is a standard claim, but handle defensively.
            logger.error("Firebase JWT validated but 'uid' claim missing.")
            return False, None
    except Exception as e:
        logger.error(f"Error validating Firebase JWT: {e}", exc_info=True)
        return False, None 

def log_firebase_admin_status():
    """Dev utility to log and return Firebase Admin singleton status."""
    try:
        app = get_admin_app()
        logger.info(f"Firebase Admin singleton app: {app.name}")
        return f"Firebase Admin initialized: {app.name}"
    except Exception as e:
        logger.error(f"Firebase Admin not initialized: {e}")
        return f"Firebase Admin not initialized: {e}"

