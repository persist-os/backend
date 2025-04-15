from google.oauth2 import service_account
import os
import json
from pathlib import Path

def get_credentials():
    """
    Get Google Cloud credentials either from a local file, environment variable, or use default credentials.
    
    Returns:
        service_account.Credentials or None: The credentials object if using a service account,
        or None if using default credentials (in Cloud Run)
    """
    # First try to get credentials from environment variable
    creds_json = os.getenv('GOOGLE_CREDENTIALS_JSON')
    if creds_json:
        try:
            creds_dict = json.loads(creds_json)
            return service_account.Credentials.from_service_account_info(
                creds_dict,
                scopes=['https://www.googleapis.com/auth/cloud-platform']
            )
        except json.JSONDecodeError:
            pass

    # Then try to get from file
    if os.getenv('GOOGLE_APPLICATION_CREDENTIALS'):
        credentials_path = os.path.join(Path(__file__).parent.parent.parent, os.getenv('GOOGLE_APPLICATION_CREDENTIALS'))
        if os.path.exists(credentials_path):
            return service_account.Credentials.from_service_account_file(
                credentials_path,
                scopes=['https://www.googleapis.com/auth/cloud-platform']
            )

    # In Cloud Run, credentials are automatically loaded
    return None 