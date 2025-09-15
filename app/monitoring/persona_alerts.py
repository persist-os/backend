"""Simple alerting functions for token dam system health monitoring."""
import logging
from .token_dam_monitor import get_dam_statistics

logger = logging.getLogger(__name__)

def check_dam_health() -> bool:
    """Check overall dam system health based on basic metrics."""
    try:
        stats = get_dam_statistics()
        is_healthy = stats["avg_efficiency"] > 20 and stats["avg_tokens_processed"] < 50000
        if not is_healthy:
            logger.warning(f"Dam health check failed: efficiency={stats['avg_efficiency']}%, avg_tokens={stats['avg_tokens_processed']}")
        return is_healthy
    except Exception as e:
        logger.error(f"Dam health check error: {e}")
        return False

def alert_if_high_token_usage(threshold=10000):
    """Alert if average token usage exceeds threshold."""
    try:
        stats = get_dam_statistics()
        if stats["avg_tokens_processed"] > threshold:
            logger.warning(f"HIGH TOKEN USAGE ALERT: {stats['avg_tokens_processed']} tokens > {threshold} threshold")
    except Exception as e:
        logger.error(f"Token usage alert error: {e}")

def alert_if_processing_errors(error_count):
    """Alert if processing error count exceeds safe levels."""
    try:
        if error_count > 5:
            logger.critical(f"PROCESSING ERRORS ALERT: {error_count} errors detected - system may be unstable")
        elif error_count > 2:
            logger.warning(f"Processing errors detected: {error_count} errors")
    except Exception as e:
        logger.error(f"Error count alert failed: {e}")
