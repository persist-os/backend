"""
Health monitoring utilities for Gmail processing services.

Provides health checks, metrics collection, and monitoring endpoints
optimized for Google Cloud Run deployment monitoring.
"""

import os
import logging
from datetime import datetime
from typing import Dict, Any
from ..rate_limiter.redis_client import get_redis_client, execute_with_retry
from ..rate_limiter.gmail_cache import get_cache_metrics

logger = logging.getLogger(__name__)


async def get_system_health() -> Dict[str, Any]:
    """
    Comprehensive system health check for Cloud Run health probes.
    Checks Redis connectivity, environment configuration, and service availability.
    """
    health_status = {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "service": "gmail-processing",
        "checks": {}
    }
    
    # Check Redis connectivity
    try:
        redis_client = await get_redis_client()
        if redis_client:
            async def _ping_operation(client):
                return await client.ping()
            
            ping_result = await execute_with_retry(_ping_operation, redis_client, max_retries=1)
            health_status["checks"]["redis"] = {
                "status": "healthy" if ping_result else "degraded",
                "message": "Connected" if ping_result else "Not responding"
            }
        else:
            health_status["checks"]["redis"] = {
                "status": "degraded",
                "message": "Redis client not available"
            }
    except Exception as e:
        health_status["checks"]["redis"] = {
            "status": "unhealthy",
            "message": f"Redis error: {str(e)}"
        }
    
    # Check critical environment variables
    required_env_vars = ["CONVEX_HTTP_URL", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"]
    missing_vars = [var for var in required_env_vars if not os.environ.get(var)]
    
    health_status["checks"]["environment"] = {
        "status": "healthy" if not missing_vars else "unhealthy",
        "missing_variables": missing_vars
    }
    
    # Check Gmail-specific configuration
    gmail_config = {
        "max_threads": int(os.environ.get("GMAIL_BATCH_MAX_THREADS", 200)),
        "redis_enabled": os.environ.get("REDIS_ENABLED", "false").lower() == "true"
    }
    
    health_status["checks"]["gmail_config"] = {
        "status": "healthy",
        "configuration": gmail_config
    }
    
    # Overall status determination
    all_healthy = all(
        check.get("status") in ["healthy", "degraded"] 
        for check in health_status["checks"].values()
    )
    health_status["status"] = "healthy" if all_healthy else "unhealthy"
    
    return health_status


async def get_performance_metrics() -> Dict[str, Any]:
    """
    Performance metrics for monitoring Gmail processing performance.
    Includes cache statistics, environment info, and processing configuration.
    """
    try:
        # Get Gmail cache statistics
        cache_stats = await get_cache_metrics()
        
        # Environment and configuration info
        env_info = {
            "max_threads": int(os.environ.get("GMAIL_BATCH_MAX_THREADS", 200)),
            "redis_enabled": os.environ.get("REDIS_ENABLED", "false").lower() == "true",
            "redis_host": _mask_sensitive_config(os.environ.get("REDIS_HOST", "not_set")),
            "port": os.environ.get("PORT", "8080"),
            "workers": 4,  # From Dockerfile
            "concurrency_limit": 100  # From Dockerfile
        }
        
        return {
            "timestamp": datetime.utcnow().isoformat(),
            "service": "gmail-processing",
            "cache": cache_stats,
            "environment": env_info,
            "deployment": {
                "platform": "cloud_run",
                "regions": ["us-central1", "us-west1", "us-east1"]  # From cloudbuild.yaml
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting performance metrics: {e}")
        return {
            "timestamp": datetime.utcnow().isoformat(),
            "service": "gmail-processing",
            "error": str(e)
        }


def _mask_sensitive_config(value: str) -> str:
    """Mask sensitive configuration values for logging/metrics."""
    if not value or value == "not_set":
        return value
    
    if len(value) > 10:
        return value[:10] + "..."
    return value[:3] + "..." 