from google.cloud import tasks_v2
import os
import json
import logging
import uuid
from datetime import datetime
import requests
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from typing import List, Dict

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Module-level cache for service account email
_cached_service_account_email = None

def get_cloud_run_service_account_email():
    """
    Get the Cloud Run service account email for OIDC token authentication.
    
    Returns:
        str: The service account email
        
    Raises:
        ValueError: If unable to get service account email
    """
    global _cached_service_account_email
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

def enqueue_task(user_id: str, platform: str, token_data: dict = None):
    logger.info(f"[enqueue_task] Called with user_id={user_id}, platform={platform}")
    try:
        client = tasks_v2.CloudTasksClient()

        project = GOOGLE_PROJECT_ID
        location = "us-central1"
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

def enqueue_batch_analysis_task(
    user_id: str, 
    platform: str, 
    analysis_params: dict
) -> dict:
    """
    Enqueue a batch analysis task for a specific platform.
    
    Args:
        user_id: User ID requesting the analysis
        platform: Platform to analyze ('instagram', 'youtube', 'gmail')
        analysis_params: Parameters for the batch analysis (max_posts, etc.)
        
    Returns:
        dict: Contains task_id and enqueue status
    """
    logger.info(f"[enqueue_batch_analysis_task] Called with user_id={user_id}, platform={platform}")
    
    try:
        client = tasks_v2.CloudTasksClient()
        
        # Generate unique task ID for tracking
        task_id = f"{platform}-batch-{user_id}-{uuid.uuid4().hex[:8]}"
        
        project = GOOGLE_PROJECT_ID
        location = "us-central1"
        queue = f"{platform}-batch-analysis-queue"
    
        backend_url = os.environ.get('BACKEND_URL', 'http://localhost:8000').rstrip('/')
        
        # For Cloud Tasks with OIDC, we must use HTTPS
        if os.environ.get('K_SERVICE'):  # We're in Cloud Run
            url = f"https://backend.hicontent.co/{platform}/batch-analyze-task"
        else:  # Local development
            url = f"{backend_url}/{platform}/batch-analyze-task"

        logger.info(f"[enqueue_batch_analysis_task] Using queue={queue}, url={url}")

        payload = {
            "user_id": user_id,
            "task_id": task_id,
            "analysis_params": analysis_params,
            "enqueued_at": datetime.utcnow().isoformat()
        }
        
        payload_json = json.dumps(payload)
        logger.info(f"[enqueue_batch_analysis_task] Payload: {payload_json}")

        if not os.environ.get('K_SERVICE'):  # Local development
            # For local development, don't use OIDC
            task = {
                "http_request": {
                    "http_method": tasks_v2.HttpMethod.POST,
                    "url": url,
                    "headers": {"Content-Type": "application/json"},
                    "body": payload_json.encode()
                },
                "name": client.task_path(project, location, queue, task_id)
            }
            parent = client.queue_path(project, location, queue)
            logger.info(f"[enqueue_batch_analysis_task] Full parent path: {parent}")
            response = client.create_task(parent=parent, task=task)
            logger.info(f"[enqueue_batch_analysis_task] Cloud Tasks response: {response!r}")
            
            return {
                "success": True,
                "task_id": task_id,
                "task_name": response.name,
                "enqueued_at": payload["enqueued_at"]
            }

        # Use the Cloud Run service account for OIDC token
        service_account_email = get_cloud_run_service_account_email()
        logger.info(f"[enqueue_batch_analysis_task] Using Cloud Run service account email: {service_account_email}")

        task = {
            "http_request": {
                "http_method": tasks_v2.HttpMethod.POST,
                "url": url,
                "headers": {"Content-Type": "application/json"},
                "body": payload_json.encode(),
                "oidc_token": {
                    "service_account_email": service_account_email
                }
            },
            "name": client.task_path(project, location, queue, task_id)
        }

        parent = client.queue_path(project, location, queue)
        logger.info(f"[enqueue_batch_analysis_task] Full parent path: {parent}")
        response = client.create_task(parent=parent, task=task)
        logger.info(f"[enqueue_batch_analysis_task] Cloud Tasks response: {response!r}")
        
        return {
            "success": True,
            "task_id": task_id,
            "task_name": response.name,
            "enqueued_at": payload["enqueued_at"]
        }
        
    except Exception as e:
        logger.exception(f"[enqueue_batch_analysis_task] Exception occurred: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "task_id": task_id if 'task_id' in locals() else None
        }

def enqueue_gmail_batch_refresh_task(user_id: str) -> dict:
    """
    Enqueue a Gmail smart refresh task for the given user_id.
    This will POST to /api/v1/gmail/smart-refresh as a background task.
    """
    logger.info(f"[enqueue_gmail_batch_refresh_task] Called with user_id={user_id}")
    try:
        client = tasks_v2.CloudTasksClient()
        project = GOOGLE_PROJECT_ID
        location = "us-central1"
        queue = "gmail-batch-refresh-queue"
        backend_url = os.environ.get('BACKEND_URL', 'http://localhost:8000').rstrip('/')
        # For Cloud Tasks with OIDC, we must use HTTPS
        if os.environ.get('K_SERVICE'):
            url = f"https://backend.hicontent.co/api/v1/gmail/smart-refresh"
        else:
            url = f"{backend_url}/api/v1/gmail/smart-refresh"
        logger.info(f"[enqueue_gmail_batch_refresh_task] Using queue={queue}, url={url}")
        payload = json.dumps({"user_id": user_id, "max_threads": 200})
        logger.info(f"[enqueue_gmail_batch_refresh_task] Payload to send: {payload}")
        if not os.environ.get('K_SERVICE'):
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
            logger.info(f"[enqueue_gmail_batch_refresh_task] Full parent path: {parent}")
            response = client.create_task(parent=parent, task=task)
            logger.info(f"[enqueue_gmail_batch_refresh_task] Cloud Tasks response: {response!r}")
            return {"success": True, "task_name": response.name}
        # Use the Cloud Run service account for OIDC token
        service_account_email = get_cloud_run_service_account_email()
        logger.info(f"[enqueue_gmail_batch_refresh_task] Using Cloud Run service account email: {service_account_email}")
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
        logger.info(f"[enqueue_gmail_batch_refresh_task] Full parent path: {parent}")
        response = client.create_task(parent=parent, task=task)
        logger.info(f"[enqueue_gmail_batch_refresh_task] Cloud Tasks response: {response!r}")
        return {"success": True, "task_name": response.name}
    except Exception as e:
        logger.exception(f"[enqueue_gmail_batch_refresh_task] Exception occurred: {str(e)}")
        return {"success": False, "error": str(e)}

def enqueue_welcome_email_task(user_id: str, user_name: str, user_email: str) -> dict:
    """
    Enqueue a welcome email task for a new user.
    
    Args:
        user_id: The user's ID
        user_name: The user's name
        user_email: The user's email address
        
    Returns:
        dict: Task creation result
    """
    logger.info(f"[enqueue_welcome_email_task] Called for user {user_id} (email length: {len(user_email)} chars)")
    
    try:
        client = tasks_v2.CloudTasksClient()
        
        project = GOOGLE_PROJECT_ID
        location = "us-central1"
        queue = "email-campaigns-queue"
        
        backend_url = os.environ.get('BACKEND_URL', 'http://localhost:8000').rstrip('/')
        
        # For Cloud Tasks with OIDC, we must use HTTPS
        if os.environ.get('K_SERVICE'):  # We're in Cloud Run
            url = f"https://backend.hicontent.co/email-campaigns/send-welcome-email"
        else:  # Local development
            url = f"{backend_url}/email-campaigns/send-welcome-email"
        
        logger.info(f"[enqueue_welcome_email_task] Using queue={queue}, url={url}")
        
        payload = json.dumps({
            "user_id": user_id,
            "user_name": user_name,
            "user_email": user_email
        })
        
        logger.info(f"[enqueue_welcome_email_task] Payload: {payload}")
        
        # Validate required parameters
        if not user_id or not user_name or not user_email:
            logger.error(f"[enqueue_welcome_email_task] Missing required parameters: user_id={user_id}, user_name_length={len(user_name) if user_name else 0}, user_email_length={len(user_email) if user_email else 0}")
            return {
                "success": False,
                "error": "Missing required parameters",
                "task_id": None
            }
        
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
            logger.info(f"[enqueue_welcome_email_task] Full parent path: {parent}")
            response = client.create_task(parent=parent, task=task)
            logger.info(f"[enqueue_welcome_email_task] Cloud Tasks response: {response!r}")
            return {
                "success": True,
                "message": "Welcome email task enqueued successfully",
                "task_id": response.name,
                "user_id": user_id,
                "email_type": "welcome_email"
            }
        
        # Use the Cloud Run service account for OIDC token
        service_account_email = get_cloud_run_service_account_email()
        logger.info(f"[enqueue_welcome_email_task] Using Cloud Run service account email: {service_account_email}")
        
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
        logger.info(f"[enqueue_welcome_email_task] Full parent path: {parent}")
        response = client.create_task(parent=parent, task=task)
        logger.info(f"[enqueue_welcome_email_task] Cloud Tasks response: {response!r}")
        
        return {
            "success": True,
            "message": "Welcome email task enqueued successfully",
            "task_id": response.name,
            "user_id": user_id,
            "email_type": "welcome_email"
        }
        
    except Exception as e:
        logger.error(f"[enqueue_welcome_email_task] Exception occurred: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": str(e),
            "task_id": None
        }

def enqueue_persona_welcome_email_task(user_id: str, user_name: str, user_email: str, persona_data: dict = None) -> dict:
    """
    ⚠️ DEPRECATED: Persona welcome email task - SCHEDULED FOR REMOVAL
    
    This function is part of the old persona system and should be replaced with 
    crystal-based welcome email tasks or removed entirely.
    
    TODO: Remove this function after confirming no active usage
    TODO: Replace with crystal-based welcome email system if needed
    
    @deprecated Use crystal system for user onboarding emails
    """
    logger.info(f"[enqueue_persona_welcome_email_task] Called for user {user_id} (email length: {len(user_email)} chars)")
    
    try:
        client = tasks_v2.CloudTasksClient()
        
        project = GOOGLE_PROJECT_ID
        location = "us-central1"
        queue = "email-campaigns-queue"
        
        backend_url = os.environ.get('BACKEND_URL', 'http://localhost:8000').rstrip('/')
        
        # For Cloud Tasks with OIDC, we must use HTTPS
        if os.environ.get('K_SERVICE'):  # We're in Cloud Run
            url = f"https://backend.hicontent.co/email-campaigns/send-persona-welcome-email"
        else:  # Local development
            url = f"{backend_url}/email-campaigns/send-persona-welcome-email"
        
        logger.info(f"[enqueue_persona_welcome_email_task] Using queue={queue}, url={url}")
        
        payload_dict = {
            "user_id": user_id,
            "user_name": user_name,
            "user_email": user_email
        }
        if persona_data is not None:
            payload_dict["persona_data"] = persona_data
        
        payload = json.dumps(payload_dict)
        
        logger.info(f"[enqueue_persona_welcome_email_task] Payload: {payload}")
        
        # Validate required parameters
        if not user_id or not user_name or not user_email:
            logger.error(f"[enqueue_persona_welcome_email_task] Missing required parameters: user_id={user_id}, user_name_length={len(user_name) if user_name else 0}, user_email_length={len(user_email) if user_email else 0}")
            return {
                "success": False,
                "error": "Missing required parameters",
                "task_id": None
            }
        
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
            logger.info(f"[enqueue_persona_welcome_email_task] Full parent path: {parent}")
            response = client.create_task(parent=parent, task=task)
            logger.info(f"[enqueue_persona_welcome_email_task] Cloud Tasks response: {response!r}")
            return {
                "success": True,
                "message": "Persona welcome email task enqueued successfully",
                "task_id": response.name,
                "user_id": user_id,
                "email_type": "persona_welcome_email"
            }
        
        # Use the Cloud Run service account for OIDC token
        service_account_email = get_cloud_run_service_account_email()
        logger.info(f"[enqueue_persona_welcome_email_task] Using Cloud Run service account email: {service_account_email}")
        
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
        logger.info(f"[enqueue_persona_welcome_email_task] Full parent path: {parent}")
        response = client.create_task(parent=parent, task=task)
        logger.info(f"[enqueue_persona_welcome_email_task] Cloud Tasks response: {response!r}")
        
        return {
            "success": True,
            "message": "Persona welcome email task enqueued successfully",
            "task_id": response.name,
            "user_id": user_id,
            "email_type": "persona_welcome_email"
        }
        
    except Exception as e:
        logger.error(f"[enqueue_persona_welcome_email_task] Exception occurred: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": str(e),
            "task_id": None
        }

def enqueue_instagram_profile_insights_task(
    user_id: str,
    instagram_account_id: str,
    access_token: str
) -> dict:
    """
    Enqueue a task to fetch and patch Instagram profile insights.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        access_token: Instagram access token
        
    Returns:
        dict: Contains task_id and enqueue status
    """
    logger.info(f"[enqueue_instagram_profile_insights_task] Called with user_id={user_id}, instagram_account_id={instagram_account_id}")
    
    try:
        client = tasks_v2.CloudTasksClient()
        
        # Generate unique task ID for tracking
        task_id = f"instagram-profile-insights-{user_id}-{uuid.uuid4().hex[:8]}"
        
        project = GOOGLE_PROJECT_ID
        location = "us-central1"
        queue = "instagram-profile-insights"
    
        backend_url = os.environ.get('BACKEND_URL', 'http://localhost:8000').rstrip('/')
        
        # For Cloud Tasks with OIDC, we must use HTTPS
        if os.environ.get('K_SERVICE'):  # We're in Cloud Run
            url = f"https://backend.hicontent.co/instagram/patch-profile-insights"
        else:  # Local development
            url = f"{backend_url}/instagram/patch-profile-insights"

        logger.info(f"[enqueue_instagram_profile_insights_task] Using queue={queue}, url={url}")

        payload = {
            "user_id": user_id,
            "instagram_account_id": instagram_account_id,
            "access_token": access_token,
            "enqueued_at": datetime.utcnow().isoformat()
        }
        
        payload_json = json.dumps(payload)
        logger.info(f"[enqueue_instagram_profile_insights_task] Payload: {payload_json}")

        if not os.environ.get('K_SERVICE'):  # Local development
            # For local development, don't use OIDC
            task = {
                "http_request": {
                    "http_method": tasks_v2.HttpMethod.POST,
                    "url": url,
                    "headers": {"Content-Type": "application/json"},
                    "body": payload_json.encode()
                },
                "name": client.task_path(project, location, queue, task_id)
            }
            parent = client.queue_path(project, location, queue)
            logger.info(f"[enqueue_instagram_profile_insights_task] Full parent path: {parent}")
            response = client.create_task(parent=parent, task=task)
            logger.info(f"[enqueue_instagram_profile_insights_task] Cloud Tasks response: {response!r}")
            
            return {
                "success": True,
                "task_id": task_id,
                "task_name": response.name,
                "enqueued_at": payload["enqueued_at"]
            }

        # Use the Cloud Run service account for OIDC token
        service_account_email = get_cloud_run_service_account_email()
        logger.info(f"[enqueue_instagram_profile_insights_task] Using Cloud Run service account email: {service_account_email}")

        task = {
            "http_request": {
                "http_method": tasks_v2.HttpMethod.POST,
                "url": url,
                "headers": {"Content-Type": "application/json"},
                "body": payload_json.encode(),
                "oidc_token": {
                    "service_account_email": service_account_email
                }
            },
            "name": client.task_path(project, location, queue, task_id)
        }

        parent = client.queue_path(project, location, queue)
        logger.info(f"[enqueue_instagram_profile_insights_task] Full parent path: {parent}")
        response = client.create_task(parent=parent, task=task)
        logger.info(f"[enqueue_instagram_profile_insights_task] Cloud Tasks response: {response!r}")
        
        return {
            "success": True,
            "task_id": task_id,
            "task_name": response.name,
            "enqueued_at": payload["enqueued_at"]
        }
        
    except Exception as e:
        logger.exception(f"[enqueue_instagram_profile_insights_task] Exception occurred: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "task_id": task_id if 'task_id' in locals() else None
        }

def enqueue_instagram_post_insights_task(
    user_id: str,
    instagram_account_id: str,
    post_id: str,
    access_token: str,
    media_type: str = None
) -> dict:
    """
    Enqueue a task to fetch and patch Instagram post insights and comments.
    
    Used for:
    - Fallback individual tasks when batch processing fails (full-profile-collect)
    - Posts moved from queue to main table (fetch-next-page)
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        post_id: Instagram post ID
        access_token: Instagram access token
        media_type: Media type for optimized metrics (IMAGE, VIDEO, REELS, CAROUSEL_ALBUM)
        
    Returns:
        dict: Contains task_id and enqueue status
    """
    logger.info(f"[enqueue_instagram_post_insights_task] Called with user_id={user_id}, instagram_account_id={instagram_account_id}, post_id={post_id}, media_type={media_type}")
    
    try:
        client = tasks_v2.CloudTasksClient()
        
        # Generate unique task ID for tracking
        task_id = f"instagram-post-insights-{user_id}-{post_id}-{uuid.uuid4().hex[:8]}"
        
        project = GOOGLE_PROJECT_ID
        location = "us-central1"
        queue = "instagram-posts-insights"
    
        backend_url = os.environ.get('BACKEND_URL', 'http://localhost:8000').rstrip('/')
        
        # For Cloud Tasks with OIDC, we must use HTTPS
        if os.environ.get('K_SERVICE'):  # We're in Cloud Run
            url = f"https://backend.hicontent.co/instagram/patch-post-insights"
        else:  # Local development
            url = f"{backend_url}/instagram/patch-post-insights"

        logger.info(f"[enqueue_instagram_post_insights_task] Using queue={queue}, url={url}")

        payload = {
            "user_id": user_id,
            "instagram_account_id": instagram_account_id,
            "post_id": post_id,
            "access_token": access_token,
            "media_type": media_type,  # Include media type for optimized metrics
            "enqueued_at": datetime.utcnow().isoformat()
        }
        
        payload_json = json.dumps(payload)
        logger.info(f"[enqueue_instagram_post_insights_task] Payload: {payload_json}")

        if not os.environ.get('K_SERVICE'):  # Local development
            # For local development, don't use OIDC
            task = {
                "http_request": {
                    "http_method": tasks_v2.HttpMethod.POST,
                    "url": url,
                    "headers": {"Content-Type": "application/json"},
                    "body": payload_json.encode()
                },
                "name": client.task_path(project, location, queue, task_id)
            }
            parent = client.queue_path(project, location, queue)
            logger.info(f"[enqueue_instagram_post_insights_task] Full parent path: {parent}")
            response = client.create_task(parent=parent, task=task)
            logger.info(f"[enqueue_instagram_post_insights_task] Cloud Tasks response: {response!r}")
            
            return {
                "success": True,
                "task_id": task_id,
                "task_name": response.name,
                "enqueued_at": payload["enqueued_at"]
            }

        # Use the Cloud Run service account for OIDC token
        service_account_email = get_cloud_run_service_account_email()
        logger.info(f"[enqueue_instagram_post_insights_task] Using Cloud Run service account email: {service_account_email}")

        task = {
            "http_request": {
                "http_method": tasks_v2.HttpMethod.POST,
                "url": url,
                "headers": {"Content-Type": "application/json"},
                "body": payload_json.encode(),
                "oidc_token": {
                    "service_account_email": service_account_email
                }
            },
            "name": client.task_path(project, location, queue, task_id)
        }

        parent = client.queue_path(project, location, queue)
        logger.info(f"[enqueue_instagram_post_insights_task] Full parent path: {parent}")
        response = client.create_task(parent=parent, task=task)
        logger.info(f"[enqueue_instagram_post_insights_task] Cloud Tasks response: {response!r}")
        
        return {
            "success": True,
            "task_id": task_id,
            "task_name": response.name,
            "enqueued_at": payload["enqueued_at"]
        }
        
    except Exception as e:
        logger.exception(f"[enqueue_instagram_post_insights_task] Exception occurred: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "task_id": task_id if 'task_id' in locals() else None
        }

def enqueue_instagram_posts_batch_insights_task(
    user_id: str,
    instagram_account_id: str,
    post_ids: List[str],
    access_token: str,
    media_types: Dict[str, str] = None
) -> dict:
    """
    Enqueue a task to fetch and patch Instagram post insights and comments for multiple posts in batch.
    
    Uses optimized batch processing like the test script for better performance.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        post_ids: List of Instagram post IDs to process
        access_token: Instagram access token
        media_types: Dict mapping post_id to media_type for optimized metrics
        
    Returns:
        dict: Contains task_id and enqueue status
    """
    logger.info(f"[enqueue_instagram_posts_batch_insights_task] Called with user_id={user_id}, instagram_account_id={instagram_account_id}, {len(post_ids)} posts")
    
    try:
        client = tasks_v2.CloudTasksClient()
        
        # Generate unique task ID for tracking
        task_id = f"instagram-posts-batch-insights-{user_id}-{uuid.uuid4().hex[:8]}"
        
        project = GOOGLE_PROJECT_ID
        location = "us-central1"
        queue = "instagram-posts-insights"
    
        backend_url = os.environ.get('BACKEND_URL', 'http://localhost:8000').rstrip('/')
        
        # For Cloud Tasks with OIDC, we must use HTTPS
        if os.environ.get('K_SERVICE'):  # We're in Cloud Run
            url = f"https://backend.hicontent.co/instagram/patch-posts-batch-insights"
        else:  # Local development
            url = f"{backend_url}/instagram/patch-posts-batch-insights"

        logger.info(f"[enqueue_instagram_posts_batch_insights_task] Using queue={queue}, url={url}")

        payload = {
            "user_id": user_id,
            "instagram_account_id": instagram_account_id,
            "post_ids": post_ids,
            "access_token": access_token,
            "media_types": media_types or {},  # Include media types for optimized metrics
            "enqueued_at": datetime.utcnow().isoformat()
        }
        
        payload_json = json.dumps(payload)
        logger.info(f"[enqueue_instagram_posts_batch_insights_task] Payload: batch of {len(post_ids)} posts")

        if not os.environ.get('K_SERVICE'):  # Local development
            # For local development, don't use OIDC
            task = {
                "http_request": {
                    "http_method": tasks_v2.HttpMethod.POST,
                    "url": url,
                    "headers": {"Content-Type": "application/json"},
                    "body": payload_json.encode()
                },
                "name": client.task_path(project, location, queue, task_id)
            }
            parent = client.queue_path(project, location, queue)
            logger.info(f"[enqueue_instagram_posts_batch_insights_task] Full parent path: {parent}")
            response = client.create_task(parent=parent, task=task)
            logger.info(f"[enqueue_instagram_posts_batch_insights_task] Cloud Tasks response: {response!r}")
            
            return {
                "success": True,
                "task_id": task_id,
                "task_name": response.name,
                "enqueued_at": payload["enqueued_at"]
            }

        # Use the Cloud Run service account for OIDC token
        service_account_email = get_cloud_run_service_account_email()
        logger.info(f"[enqueue_instagram_posts_batch_insights_task] Using Cloud Run service account email: {service_account_email}")

        task = {
            "http_request": {
                "http_method": tasks_v2.HttpMethod.POST,
                "url": url,
                "headers": {"Content-Type": "application/json"},
                "body": payload_json.encode(),
                "oidc_token": {
                    "service_account_email": service_account_email
                }
            },
            "name": client.task_path(project, location, queue, task_id)
        }

        parent = client.queue_path(project, location, queue)
        logger.info(f"[enqueue_instagram_posts_batch_insights_task] Full parent path: {parent}")
        response = client.create_task(parent=parent, task=task)
        logger.info(f"[enqueue_instagram_posts_batch_insights_task] Cloud Tasks response: {response!r}")
        
        return {
            "success": True,
            "task_id": task_id,
            "task_name": response.name,
            "enqueued_at": payload["enqueued_at"]
        }
        
    except Exception as e:
        logger.exception(f"[enqueue_instagram_posts_batch_insights_task] Exception occurred: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "task_id": task_id if 'task_id' in locals() else None
        }
