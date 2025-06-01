import os
import logging
import firebase_admin
from firebase_admin import credentials, auth, firestore
from typing import Optional

logger = logging.getLogger("firebase_admin_singleton")

_admin_app: Optional[firebase_admin.App] = None

FIREBASE_KEY_PATH_OR_JSON = os.getenv("FIREBASE_ADMIN_SDK_KEY_PATH")


def get_admin_app() -> firebase_admin.App:
    global _admin_app
    if _admin_app:
        return _admin_app
    if not firebase_admin._apps:
        cred = None
        if not FIREBASE_KEY_PATH_OR_JSON:
            logger.warning("FIREBASE_ADMIN_SDK_KEY_PATH environment variable not set. Firebase Admin will not be available.")
            raise RuntimeError("FIREBASE_ADMIN_SDK_KEY_PATH not set")
        try:
            if os.path.exists(FIREBASE_KEY_PATH_OR_JSON):
                cred = credentials.Certificate(FIREBASE_KEY_PATH_OR_JSON)
                logger.info(f"Firebase Admin SDK initialized from file: {FIREBASE_KEY_PATH_OR_JSON}")
            elif FIREBASE_KEY_PATH_OR_JSON.strip().startswith('{'):
                import json
                key_dict = json.loads(FIREBASE_KEY_PATH_OR_JSON)
                cred = credentials.Certificate(key_dict)
                logger.info("Firebase Admin SDK initialized from raw JSON key in env var.")
            else:
                logger.warning(f"FIREBASE_ADMIN_SDK_KEY_PATH is set but not a valid file path or JSON: {FIREBASE_KEY_PATH_OR_JSON}.")
                raise RuntimeError("Invalid FIREBASE_ADMIN_SDK_KEY_PATH")
            _admin_app = firebase_admin.initialize_app(cred)
            logger.info("Firebase Admin SDK initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize Firebase Admin SDK: {e}", exc_info=True)
            raise
    else:
        _admin_app = firebase_admin.get_app()
        logger.info("Firebase Admin already initialized, reusing existing app")
    return _admin_app

def get_auth():
    return auth

def get_firestore():
    get_admin_app()  # Ensure app is initialized
    return firestore.client() 