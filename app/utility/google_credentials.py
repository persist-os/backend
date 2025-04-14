from google.oauth2 import service_account
import os
from pathlib import Path

def get_credentials():
    """
    Get Google Cloud credentials either from a local file or use default credentials.
    
    Returns:
        service_account.Credentials or None: The credentials object if using a service account file,
        or None if using default credentials (in Cloud Run)
    """
    if os.getenv('GOOGLE_APPLICATION_CREDENTIALS'):
        # Get the absolute path to the credentials file
        credentials_path = os.path.join(Path(__file__).parent.parent.parent, os.getenv('GOOGLE_APPLICATION_CREDENTIALS'))
        return service_account.Credentials.from_service_account_file(
            credentials_path,
            scopes=['https://www.googleapis.com/auth/cloud-platform']
        )
    else:
        # In Cloud Run, credentials are automatically loaded
        return None 