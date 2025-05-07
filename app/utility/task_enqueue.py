from google.cloud import tasks_v2
import os
import json
import logging
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

def enqueue_task(user_id: str, credentials: dict, platform: str):
    logger.info(f"[enqueue_task] Called with user_id={user_id}, platform={platform}, credentials keys={list(credentials.keys())}")
    try:
        client = tasks_v2.CloudTasksClient()

        project = GOOGLE_PROJECT_ID
        location = GOOGLE_LOCATION
        queue = f"{platform}-profile-queue"
    
        backend_url = os.environ.get('BACKEND_URL', 'http://localhost:8000').rstrip('/')
        url = f"{backend_url}/{platform}/full-profile-collect"

        logger.info(f"[enqueue_task] Using queue={queue}, url={url}")

        payload = json.dumps({
            "user_id": user_id,
            "credentials": credentials,
        })
        logger.info(f"[enqueue_task] Payload to send: {payload}")

        # Use the Cloud Run service account for OIDC token
        import requests
        _cached_service_account_email = None
        def get_cloud_run_service_account_email():
            nonlocal _cached_service_account_email
            if _cached_service_account_email is None:
                url = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/email"
                headers = {"Metadata-Flavor": "Google"}
                response = requests.get(url, headers=headers, timeout=2)
                response.raise_for_status()
                _cached_service_account_email = response.text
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
