import os
import json
import logging
import google.auth
from google.oauth2 import service_account

logger = logging.getLogger(__name__)

def get_credentials():
    """
    Get Google Cloud credentials using the recommended approach:
    - In Cloud Run, use the default service account (no key file needed).
    - Locally, use GOOGLE_APPLICATION_CREDENTIALS if set (file path or JSON string).
    """
    credentials_env = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
    in_cloud_run = os.getenv('K_SERVICE') is not None

    if credentials_env and not in_cloud_run:
        stripped = credentials_env.strip()
        if stripped.startswith('{'):
            logger.info("GOOGLE_APPLICATION_CREDENTIALS appears to be a JSON secret (local/dev)")
            try:
                credentials_info = json.loads(stripped)
                logger.info(f"Using service account: {credentials_info.get('client_email')}")
                return service_account.Credentials.from_service_account_info(
                    credentials_info,
                    scopes=['https://www.googleapis.com/auth/cloud-platform']
                )
            except Exception as e:
                logger.error(f"Failed to parse credentials JSON: {str(e)}")
                raise ValueError("Invalid credentials format in secret manager or env var")
        else:
            logger.info(f"GOOGLE_APPLICATION_CREDENTIALS appears to be a file path: {credentials_env}")
            try:
                return service_account.Credentials.from_service_account_file(
                    credentials_env,
                    scopes=['https://www.googleapis.com/auth/cloud-platform']
                )
            except Exception as e:
                logger.error(f"Error reading credentials file: {str(e)}")
                raise

    # In Cloud Run or if no explicit credentials, use default
    logger.info("Using default application credentials (Cloud Run or local ADC)")
    credentials, _ = google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
    return credentials
 