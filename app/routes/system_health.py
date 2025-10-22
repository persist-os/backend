"""
System Health Monitoring Endpoints

Provides comprehensive health checks including:
- Memory usage and resource tracking
- Connection pool statistics
- Async operation monitoring
- Resource leak detection
"""

import asyncio
import logging
from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import JSONResponse

from app.utility.async_resource_manager import (
    get_system_stats, get_resource_tracker, get_connection_pool_manager,
    get_shutdown_manager
)
from app.rate_limiter.redis_client import get_redis_client
from app.auth.dependencies import get_api_key_or_token

logger = logging.getLogger(__name__)
router = APIRouter()

@router.get("/health/system")
async def get_system_health(auth: Dict = Depends(get_api_key_or_token)):
    """
    Get comprehensive system health statistics
    """
    try:
        # Get system resource stats
        system_stats = await get_system_stats()
        
        # Get resource tracker stats
        resource_tracker = get_resource_tracker()
        memory_stats = resource_tracker.get_memory_usage()
        
        # Get connection pool stats
        pool_manager = get_connection_pool_manager()
        pool_stats = pool_manager.get_pool_stats()
        
        # Test Redis connectivity
        redis_status = await _check_redis_health()
        
        # Calculate overall health score
        health_score = _calculate_health_score(system_stats, memory_stats, redis_status)
        
        return {
            "status": "healthy" if health_score > 0.7 else "degraded" if health_score > 0.4 else "unhealthy",
            "health_score": health_score,
            "timestamp": system_stats.get("timestamp"),
            "system": system_stats,
            "memory": memory_stats,
            "connection_pools": pool_stats,
            "redis": redis_status,
            "recommendations": _get_health_recommendations(system_stats, memory_stats, pool_stats)
        }
        
    except Exception as e:
        logger.error(f"Error getting system health: {e}")
        raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")

@router.get("/health/memory")
async def get_memory_health(auth: Dict = Depends(get_api_key_or_token)):
    """
    Get detailed memory usage and resource tracking information
    """
    try:
        resource_tracker = get_resource_tracker()
        memory_stats = resource_tracker.get_memory_usage()
        
        # Check for memory pressure
        memory_pressure = await resource_tracker.check_memory_pressure()
        
        return {
            "memory_stats": memory_stats,
            "memory_pressure": memory_pressure,
            "recommendations": _get_memory_recommendations(memory_stats, memory_pressure)
        }
        
    except Exception as e:
        logger.error(f"Error getting memory health: {e}")
        raise HTTPException(status_code=500, detail=f"Memory health check failed: {str(e)}")

@router.get("/health/connections")
async def get_connection_health(auth: Dict = Depends(get_api_key_or_token)):
    """
    Get connection pool health and statistics
    """
    try:
        pool_manager = get_connection_pool_manager()
        pool_stats = pool_manager.get_pool_stats()
        
        # Analyze connection health
        connection_health = _analyze_connection_health(pool_stats)
        
        return {
            "pool_stats": pool_stats,
            "health_analysis": connection_health,
            "recommendations": _get_connection_recommendations(pool_stats, connection_health)
        }
        
    except Exception as e:
        logger.error(f"Error getting connection health: {e}")
        raise HTTPException(status_code=500, detail=f"Connection health check failed: {str(e)}")

@router.post("/health/cleanup")
async def trigger_resource_cleanup(auth: Dict = Depends(get_api_key_or_token)):
    """
    Manually trigger resource cleanup (admin only)
    """
    try:
        # Check if user has admin privileges (implement your auth logic)
        if not auth.get("user_id"):
            raise HTTPException(status_code=401, detail="Authentication required")
        
        # Get stats before cleanup
        before_stats = await get_system_stats()
        
        # Trigger cleanup
        resource_tracker = get_resource_tracker()
        await resource_tracker.cleanup_all()
        
        # Get stats after cleanup
        after_stats = await get_system_stats()
        
        return {
            "status": "cleanup_completed",
            "before": before_stats,
            "after": after_stats,
            "memory_freed_mb": before_stats.get("memory", {}).get("rss_mb", 0) - after_stats.get("memory", {}).get("rss_mb", 0)
        }
        
    except Exception as e:
        logger.error(f"Error during resource cleanup: {e}")
        raise HTTPException(status_code=500, detail=f"Cleanup failed: {str(e)}")

@router.get("/health/async-operations")
async def get_async_operations_health(auth: Dict = Depends(get_api_key_or_token)):
    """
    Get information about running async operations and potential issues
    """
    try:
        # Get current event loop info
        loop = asyncio.get_event_loop()
        
        # Get running tasks
        running_tasks = [task for task in asyncio.all_tasks() if not task.done()]
        
        # Analyze task health
        task_analysis = _analyze_running_tasks(running_tasks)
        
        return {
            "event_loop_running": loop.is_running(),
            "total_tasks": len(asyncio.all_tasks()),
            "running_tasks": len(running_tasks),
            "task_analysis": task_analysis,
            "recommendations": _get_async_recommendations(task_analysis)
        }
        
    except Exception as e:
        logger.error(f"Error getting async operations health: {e}")
        raise HTTPException(status_code=500, detail=f"Async health check failed: {str(e)}")

async def _check_redis_health() -> Dict[str, Any]:
    """Check Redis connectivity and performance"""
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return {"status": "disabled", "available": False}
        
        # Test basic operations with timeout
        start_time = asyncio.get_event_loop().time()
        await asyncio.wait_for(redis_client.ping(), timeout=5.0)
        ping_time = (asyncio.get_event_loop().time() - start_time) * 1000  # ms
        
        # Get Redis info
        info = await asyncio.wait_for(redis_client.info(), timeout=5.0)
        
        return {
            "status": "healthy",
            "available": True,
            "ping_time_ms": ping_time,
            "connected_clients": info.get("connected_clients", 0),
            "used_memory_mb": info.get("used_memory", 0) / (1024 * 1024),
            "uptime_seconds": info.get("uptime_in_seconds", 0)
        }
        
    except asyncio.TimeoutError:
        return {"status": "timeout", "available": False, "error": "Redis operations timed out"}
    except Exception as e:
        return {"status": "error", "available": False, "error": str(e)}

def _calculate_health_score(system_stats: Dict, memory_stats: Dict, redis_status: Dict) -> float:
    """Calculate overall system health score (0.0 to 1.0)"""
    score = 1.0
    
    # Memory health (30% weight)
    if "rss_mb" in memory_stats:
        memory_mb = memory_stats["rss_mb"]
        if memory_mb > 1000:  # > 1GB
            score -= 0.3
        elif memory_mb > 500:  # > 500MB
            score -= 0.15
    
    # Redis health (20% weight)
    if not redis_status.get("available", False):
        score -= 0.2
    elif redis_status.get("ping_time_ms", 0) > 100:  # > 100ms ping
        score -= 0.1
    
    # Connection pools health (25% weight)
    connection_pools = system_stats.get("connection_pools", {})
    for pool_name, pool_info in connection_pools.items():
        if pool_info.get("is_closed", True):
            score -= 0.1
        elif pool_info.get("age_seconds", 0) > 3600:  # > 1 hour old
            score -= 0.05
    
    # Resource tracking (25% weight)
    tracked_resources = memory_stats.get("tracked_resources", 0)
    if tracked_resources > 100:  # Too many tracked resources
        score -= 0.15
    elif tracked_resources > 50:
        score -= 0.1
    
    return max(0.0, score)

def _get_health_recommendations(system_stats: Dict, memory_stats: Dict, pool_stats: Dict) -> list:
    """Generate health recommendations based on current stats"""
    recommendations = []
    
    # Memory recommendations
    if "rss_mb" in memory_stats and memory_stats["rss_mb"] > 800:
        recommendations.append({
            "type": "memory",
            "severity": "high",
            "message": f"High memory usage: {memory_stats['rss_mb']:.1f}MB. Consider triggering cleanup.",
            "action": "POST /health/cleanup"
        })
    
    # Resource tracking recommendations
    tracked_resources = memory_stats.get("tracked_resources", 0)
    if tracked_resources > 75:
        recommendations.append({
            "type": "resources",
            "severity": "medium",
            "message": f"High number of tracked resources: {tracked_resources}. May indicate resource leaks.",
            "action": "Review resource cleanup in application code"
        })
    
    # Connection pool recommendations
    for pool_name, pool_info in pool_stats.items():
        if pool_info.get("age_seconds", 0) > 7200:  # > 2 hours
            recommendations.append({
                "type": "connections",
                "severity": "low",
                "message": f"Connection pool '{pool_name}' is {pool_info['age_seconds']/3600:.1f}h old. Consider recycling.",
                "action": "Restart application or trigger pool cleanup"
            })
    
    return recommendations

def _get_memory_recommendations(memory_stats: Dict, memory_pressure: bool) -> list:
    """Generate memory-specific recommendations"""
    recommendations = []
    
    if memory_pressure:
        recommendations.append({
            "severity": "high",
            "message": "Memory pressure detected. Immediate cleanup recommended.",
            "actions": ["Trigger resource cleanup", "Review memory-intensive operations", "Consider increasing memory limits"]
        })
    
    if "rss_mb" in memory_stats:
        memory_mb = memory_stats["rss_mb"]
        if memory_mb > 1500:
            recommendations.append({
                "severity": "critical",
                "message": f"Very high memory usage: {memory_mb:.1f}MB",
                "actions": ["Immediate cleanup required", "Review for memory leaks", "Consider application restart"]
            })
    
    return recommendations

def _analyze_connection_health(pool_stats: Dict) -> Dict[str, Any]:
    """Analyze connection pool health"""
    analysis = {
        "total_pools": len(pool_stats),
        "active_pools": sum(1 for p in pool_stats.values() if not p.get("is_closed", True)),
        "old_pools": sum(1 for p in pool_stats.values() if p.get("age_seconds", 0) > 3600),
        "average_age_hours": sum(p.get("age_seconds", 0) for p in pool_stats.values()) / len(pool_stats) / 3600 if pool_stats else 0
    }
    
    # Health assessment
    if analysis["active_pools"] == analysis["total_pools"] and analysis["old_pools"] == 0:
        analysis["health"] = "excellent"
    elif analysis["active_pools"] >= analysis["total_pools"] * 0.8:
        analysis["health"] = "good"
    elif analysis["active_pools"] >= analysis["total_pools"] * 0.5:
        analysis["health"] = "fair"
    else:
        analysis["health"] = "poor"
    
    return analysis

def _get_connection_recommendations(pool_stats: Dict, health_analysis: Dict) -> list:
    """Generate connection-specific recommendations"""
    recommendations = []
    
    if health_analysis["health"] in ["fair", "poor"]:
        recommendations.append({
            "severity": "medium",
            "message": f"Connection health is {health_analysis['health']}. {health_analysis['active_pools']}/{health_analysis['total_pools']} pools active.",
            "actions": ["Check for connection leaks", "Review pool configuration", "Consider pool cleanup"]
        })
    
    if health_analysis["old_pools"] > 0:
        recommendations.append({
            "severity": "low",
            "message": f"{health_analysis['old_pools']} connection pools are over 1 hour old.",
            "actions": ["Consider periodic pool recycling", "Review connection lifecycle"]
        })
    
    return recommendations

def _analyze_running_tasks(running_tasks: list) -> Dict[str, Any]:
    """Analyze running async tasks for potential issues"""
    analysis = {
        "total_running": len(running_tasks),
        "task_types": {},
        "long_running_tasks": 0,
        "potential_issues": []
    }
    
    # Categorize tasks by name/type
    for task in running_tasks:
        task_name = task.get_name() if hasattr(task, 'get_name') else str(task)
        task_type = task_name.split('_')[0] if '_' in task_name else 'unknown'
        analysis["task_types"][task_type] = analysis["task_types"].get(task_type, 0) + 1
    
    # Check for potential issues
    if len(running_tasks) > 50:
        analysis["potential_issues"].append("High number of running tasks may indicate task accumulation")
    
    # Look for specific problematic patterns
    for task_type, count in analysis["task_types"].items():
        if count > 10:
            analysis["potential_issues"].append(f"Many {task_type} tasks running ({count})")
    
    return analysis

def _get_async_recommendations(task_analysis: Dict) -> list:
    """Generate async operation recommendations"""
    recommendations = []
    
    if task_analysis["total_running"] > 100:
        recommendations.append({
            "severity": "high",
            "message": f"Very high number of running tasks: {task_analysis['total_running']}",
            "actions": ["Review task lifecycle", "Check for task leaks", "Consider task cleanup"]
        })
    elif task_analysis["total_running"] > 50:
        recommendations.append({
            "severity": "medium",
            "message": f"High number of running tasks: {task_analysis['total_running']}",
            "actions": ["Monitor task accumulation", "Review async operation patterns"]
        })
    
    for issue in task_analysis.get("potential_issues", []):
        recommendations.append({
            "severity": "medium",
            "message": issue,
            "actions": ["Review async task management", "Check for proper task cleanup"]
        })
    
    return recommendations
