from google.cloud import tasks_v2
import os
import json
import logging
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

def enqueue_task(user_id: str, platform: str, token_data: dict = None):
    logger.info(f"[enqueue_task] Called with user_id={user_id}, platform={platform}")
    try:
        client = tasks_v2.CloudTasksClient()

        project = GOOGLE_PROJECT_ID
        location = GOOGLE_LOCATION
        queue = f"{platform}-profile-queue"
    
        backend_url = os.environ.get('BACKEND_URL', 'http://localhost:8000').rstrip('/')
        # For Cloud Tasks with OIDC, we must use HTTPS
        if os.environ.get('K_SERVICE'):  # We're in Cloud Run
            url = f"https://backend.hicontent.co/{platform}/full-profile-collect"
        else:  # Local development
            url = f"{backend_url}/{platform}/full-profile-collect"

        logger.info(f"[enqueue_task] Using queue={queue}, url={url}")

        payload = json.dumps({
            "user_id": user_id,
            "token_data": token_data
        })
        logger.info(f"[enqueue_task] Payload to send: {payload}")

        if not os.environ.get('K_SERVICE'):  # Local development
            # For local development, don't use OIDC
            task = {
                "http_request": {
                    "http_method": tasks_v2.HttpMethod.POST,
                    "url": url,
                    "headers": {"Content-Type": "application/json"},
                    "body": payload.encode()
                }
            }
            parent = client.queue_path(project, location, queue)
            logger.info(f"[enqueue_task] Full parent path: {parent}")
            response = client.create_task(parent=parent, task=task)
            logger.info(f"[enqueue_task] Cloud Tasks response: {response!r}")
            return response

        # Use the Cloud Run service account for OIDC token
        import requests
        _cached_service_account_email = None
        def get_cloud_run_service_account_email():
            nonlocal _cached_service_account_email
            if _cached_service_account_email is None:
                try:
                    # Try to get from metadata server (Cloud Run)
                    url = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/email"
                    headers = {"Metadata-Flavor": "Google"}
                    response = requests.get(url, headers=headers, timeout=2)
                    response.raise_for_status()
                    _cached_service_account_email = response.text
                except Exception as e:
                    # If metadata server is not available (local development), use environment variable
                    logger.info("Not running in Cloud Run, using GOOGLE_SERVICE_ACCOUNT_EMAIL environment variable")
                    _cached_service_account_email = os.environ.get('GOOGLE_SERVICE_ACCOUNT_EMAIL')
                    if not _cached_service_account_email:
                        raise ValueError("GOOGLE_SERVICE_ACCOUNT_EMAIL environment variable must be set for local development")
            return _cached_service_account_email
        service_account_email = get_cloud_run_service_account_email()
        logger.info(f"[enqueue_task] Using Cloud Run service account email: {service_account_email}")

        task = {
            "http_request": {
                "http_method": tasks_v2.HttpMethod.POST,
                "url": url,
                "headers": {"Content-Type": "application/json"},
                "body": payload.encode(),
                "oidc_token": {
                    "service_account_email": service_account_email
                }
            }
        }

        parent = client.queue_path(project, location, queue)
        logger.info(f"[enqueue_task] Full parent path: {parent}")
        response = client.create_task(parent=parent, task=task)
        logger.info(f"[enqueue_task] Cloud Tasks response: {response!r}")
        return response
    except Exception as e:
        logger.exception(f"[enqueue_task] Exception occurred: {str(e)}")
        raise
