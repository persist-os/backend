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

        service_account_email = credentials.get("client_email") or credentials.get("service_account_email")
        if not service_account_email:
            error_message = "[enqueue_task] Missing service_account_email in credentials. Task cannot be authenticated."
            logger.error(error_message)
            raise ValueError(error_message)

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
