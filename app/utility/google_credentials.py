from google.oauth2 import service_account
import os
from pathlib import Path
import json

def get_credentials():
    """
    Get Google Cloud credentials either from a local file or use default credentials.
    
    Returns:
        service_account.Credentials: The credentials object for Google Cloud services
    """
    # Check if we're in Cloud Run environment
    if os.getenv('K_SERVICE'):  # This environment variable is set in Cloud Run
        # In Cloud Run, use default credentials
        return None
    
    # For local development, try to get credentials from file
    credentials_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
    if credentials_path:
        # If path is provided, use it
        if os.path.exists(credentials_path):
            return service_account.Credentials.from_service_account_file(
                credentials_path,
                scopes=['https://www.googleapis.com/auth/cloud-platform']
            )
        # If path doesn't exist, try to parse as JSON string
        try:
            credentials_json = json.loads(credentials_path)
            return service_account.Credentials.from_service_account_info(
                credentials_json,
                scopes=['https://www.googleapis.com/auth/cloud-platform']
            )
        except json.JSONDecodeError:
            raise ValueError("Invalid credentials format. Must be either a valid file path or JSON string")
    
    # If no credentials found, raise error
    raise ValueError("No valid Google Cloud credentials found. Set GOOGLE_APPLICATION_CREDENTIALS environment variable") 