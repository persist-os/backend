from google.oauth2 import service_account
import os
from pathlib import Path
import json
import logging

logger = logging.getLogger(__name__)

def _find_credentials_file(initial_path: str) -> str:
    """
    Search for the credentials file in multiple locations.
    
    Args:
        initial_path: The initial path from GOOGLE_APPLICATION_CREDENTIALS
        
    Returns:
        str: The path to the credentials file if found
        
    Raises:
        ValueError: If the file cannot be found
    """
    # Convert to absolute path
    abs_path = os.path.abspath(initial_path)
    logger.info(f"Initial credentials path: {abs_path}")
    
    # Check if file exists at the given path
    if os.path.exists(abs_path):
        return abs_path
    
    # Get the workspace root (assuming this file is in app/utility/)
    workspace_root = Path(__file__).parent.parent.parent
    logger.info(f"Workspace root: {workspace_root}")
    
    # Try different locations
    possible_locations = [
        abs_path,  # Original path
        os.path.join(workspace_root, initial_path),  # In workspace root
        os.path.join(workspace_root, "app", initial_path),  # In app directory
        os.path.join(workspace_root, "app", "agents", initial_path),  # In agents directory
    ]
    
    for location in possible_locations:
        logger.info(f"Checking location: {location}")
        if os.path.exists(location):
            logger.info(f"Found credentials file at: {location}")
            return location
    
    # If we get here, the file wasn't found
    error_msg = f"Could not find credentials file. Tried locations:\n" + "\n".join(possible_locations)
    logger.error(error_msg)
    raise ValueError(error_msg)

def get_credentials():
    """
    Get Google Cloud credentials from a file, a JSON string (secret), or use default credentials.

    Returns:
        service_account.Credentials: The credentials object for Google Cloud services
    """
    try:
        credentials_env = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
        in_cloud_run = os.getenv('K_SERVICE') is not None

        if credentials_env:
            # Detect if it's a JSON string (starts with '{')
            stripped = credentials_env.strip()
            if stripped.startswith('{'):
                logger.info("GOOGLE_APPLICATION_CREDENTIALS appears to be a JSON secret (Cloud Run)")
                try:
                    credentials_info = json.loads(stripped)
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
            else:
                # Treat as a file path
                logger.info(f"GOOGLE_APPLICATION_CREDENTIALS appears to be a file path: {credentials_env}")
                
                # Quick fail for Cloud Run - don't search extensively if file doesn't exist
                if in_cloud_run:
                    abs_path = os.path.abspath(credentials_env)
                    if not os.path.exists(abs_path):
                        logger.error(f"Running in Cloud Run but credentials file not found at: {abs_path}")
                        raise ValueError(f"Credentials file not found in Cloud Run deployment: {abs_path}. Redeploy required.")
                
                credentials_path = _find_credentials_file(credentials_env)
                try:
                    with open(credentials_path, 'r') as f:
                        credentials_info = json.load(f)
                    logger.info("Successfully loaded and parsed credentials file")
                    logger.info(f"Using service account: {credentials_info.get('client_email')}")
                    return service_account.Credentials.from_service_account_file(
                        credentials_path,
                        scopes=['https://www.googleapis.com/auth/cloud-platform']
                    )
                except json.JSONDecodeError as e:
                    logger.error(f"Credentials file is not valid JSON: {str(e)}")
                    raise ValueError(f"Credentials file is not valid JSON: {str(e)}")
                except Exception as e:
                    logger.error(f"Error reading credentials file: {str(e)}")
                    raise

        # If in Cloud Run and no credentials provided, use default credentials
        if in_cloud_run:
            logger.info("No explicit credentials found, using default application credentials (Cloud Run service account)")
            import google.auth
            credentials, _ = google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
            return credentials

        # If not Cloud Run and no credentials, error
        logger.error("GOOGLE_APPLICATION_CREDENTIALS environment variable is not set and not running in Cloud Run.")
        raise ValueError("GOOGLE_APPLICATION_CREDENTIALS environment variable is not set and not running in Cloud Run.")

    except Exception as e:
        logger.error(f"Unexpected error in get_credentials: {str(e)}")
        raise
 