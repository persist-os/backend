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
        if not credentials_path:
            logger.error("GOOGLE_APPLICATION_CREDENTIALS environment variable is not set")
            raise ValueError("GOOGLE_APPLICATION_CREDENTIALS environment variable is not set")
        
        # Find the credentials file
        credentials_path = _find_credentials_file(credentials_path)
        
        # Verify it's a valid JSON file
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
    
    except Exception as e:
        logger.error(f"Unexpected error in get_credentials: {str(e)}")
        raise 