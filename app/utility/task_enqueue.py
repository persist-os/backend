from google.cloud import tasks_v2
import os
import json
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION

def enqueue_task(user_id: str, credentials: dict, platform: str):
    client = tasks_v2.CloudTasksClient()

    project = GOOGLE_PROJECT_ID
    location = GOOGLE_LOCATION
    queue = f"{platform}-profile-queue"
    url = os.environ[f"{platform.upper()}_COLLECT_URL"]

    payload = json.dumps({
        "user_id": user_id,
        "credentials": credentials,
    })

    task = {
        "http_request": {
            "http_method": tasks_v2.HttpMethod.POST,
            "url": url,
            "headers": {"Content-Type": "application/json"},
            "body": payload.encode(),
            "oidc_token": {
                "service_account_email": os.environ["CLOUD_RUN_INVOKER_SERVICE_ACCOUNT"]
            }
        }
    }

    parent = client.queue_path(project, location, queue)
    response = client.create_task(parent=parent, task=task)
    return response
