from google.oauth2 import service_account
import os
from pathlib import Path
import json
import logging

logger = logging.getLogger(__name__)

def get_credentials():
    """
    Get Google Cloud credentials either from a local file, secret manager, or use default credentials.
    
    Returns:
        service_account.Credentials: The credentials object for Google Cloud services
    """
    try:
        # Check if we're in Cloud Run environment
        if os.getenv('K_SERVICE'):  # This environment variable is set in Cloud Run
            logger.info("Running in Cloud Run environment")
            
            # Try to get credentials from secret manager
            credentials_json = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
            if credentials_json:
                logger.info("Found credentials in secret manager")
                try:
                    # The secret is already a JSON string, parse it
                    credentials_info = json.loads(credentials_json)
                    logger.info(f"Using service account: {credentials_info.get('client_email')}")
                    return service_account.Credentials.from_service_account_info(
                        credentials_info,
                        scopes=['https://www.googleapis.com/auth/cloud-platform']
                    )
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse credentials JSON: {str(e)}")
                    raise ValueError("Invalid credentials format in secret manager")
                except Exception as e:
                    logger.error(f"Error creating credentials from service account info: {str(e)}")
                    raise
            
            # If no secret found, use default credentials
            logger.info("No secret found, using default credentials")
            return None
        
        # For local development, try to get credentials from file
        credentials_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
        if credentials_path:
            logger.info(f"Found credentials path: {credentials_path}")
            # If path is provided, use it
            if os.path.exists(credentials_path):
                logger.info("Using credentials from file")
                try:
                    with open(credentials_path, 'r') as f:
                        credentials_info = json.load(f)
                        logger.info(f"Using service account: {credentials_info.get('client_email')}")
                    return service_account.Credentials.from_service_account_file(
                        credentials_path,
                        scopes=['https://www.googleapis.com/auth/cloud-platform']
                    )
                except Exception as e:
                    logger.error(f"Error reading credentials file: {str(e)}")
                    raise
            
            # If path doesn't exist, try to parse as JSON string
            try:
                logger.info("Attempting to parse credentials as JSON string")
                credentials_info = json.loads(credentials_path)
                logger.info(f"Using service account: {credentials_info.get('client_email')}")
                return service_account.Credentials.from_service_account_info(
                    credentials_info,
                    scopes=['https://www.googleapis.com/auth/cloud-platform']
                )
            except json.JSONDecodeError:
                logger.error("Invalid credentials format. Must be either a valid file path or JSON string")
                raise ValueError("Invalid credentials format. Must be either a valid file path or JSON string")
            except Exception as e:
                logger.error(f"Error creating credentials from JSON string: {str(e)}")
                raise
        
        # If no credentials found, raise error
        logger.error("No valid Google Cloud credentials found. Set GOOGLE_APPLICATION_CREDENTIALS environment variable")
        raise ValueError("No valid Google Cloud credentials found. Set GOOGLE_APPLICATION_CREDENTIALS environment variable")
    
    except Exception as e:
        logger.error(f"Unexpected error in get_credentials: {str(e)}")
        raise 