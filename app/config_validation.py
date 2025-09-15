"""
Backend Configuration Validation Module

This module provides comprehensive validation for environment variables
and service configurations on backend startup.
"""

import os
import logging
from typing import Dict, List, Tuple, Any, Optional
from urllib.parse import urlparse
import httpx
import asyncio
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class ValidationResult:
    """Result of configuration validation"""
    is_valid: bool
    errors: List[str]
    warnings: List[str]
    config: Dict[str, Any]

@dataclass
class ServiceHealthResult:
    """Result of service health check"""
    service_name: str
    is_healthy: bool
    response_time_ms: int
    error: Optional[str] = None
    details: Optional[Dict[str, Any]] = None

class BackendConfigValidator:
    """Validates backend configuration and service connectivity"""
    
    # Required environment variables for basic operation
    REQUIRED_ENV_VARS = [
        "BACKEND_URL",
        "FRONTEND_URL"
    ]
    
    # Convex-related environment variables
    CONVEX_ENV_VARS = [
        "CONVEX_HTTP_URL"
    ]
    
    # Optional but recommended environment variables
    OPTIONAL_ENV_VARS = [
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "STRIPE_API_KEY",
        "RESEND_API_KEY",
        "GROQ_API_KEY",
        "REDIS_HOST",
        "REDIS_PORT"
    ]
    
    def __init__(self):
        self.config = {}
        self.environment = os.getenv("ENVIRONMENT", "development").lower()
        self.is_cloud_run = os.getenv("K_SERVICE") is not None
        
    def validate_url(self, url: str, name: str) -> Tuple[bool, Optional[str]]:
        """Validate a URL format"""
        if not url:
            return False, f"{name} is not set"
            
        if not url.startswith(('http://', 'https://')):
            return False, f"{name} must start with http:// or https://"
            
        try:
            parsed = urlparse(url)
            if not parsed.netloc:
                return False, f"{name} is not a valid URL"
        except Exception as e:
            return False, f"{name} is not a valid URL: {str(e)}"
            
        # Check for localhost in production
        if self.environment == "production" and ("localhost" in url or "127.0.0.1" in url):
            return False, f"{name} cannot use localhost in production"
            
        return True, None
    
    def validate_required_vars(self) -> Tuple[List[str], List[str]]:
        """Validate required environment variables"""
        errors = []
        warnings = []
        
        # Check required variables
        for var in self.REQUIRED_ENV_VARS:
            value = os.getenv(var)
            if not value:
                errors.append(f"Required environment variable {var} is not set")
            else:
                # Validate URLs
                if var.endswith("_URL"):
                    is_valid, error = self.validate_url(value, var)
                    if not is_valid:
                        errors.append(error)
                self.config[var] = value
        
        return errors, warnings
    
    def validate_convex_config(self) -> Tuple[List[str], List[str]]:
        """Validate Convex configuration"""
        errors = []
        warnings = []
        
        convex_url = os.getenv("CONVEX_HTTP_URL")
        
        if not convex_url:
            warnings.append("Convex configuration not found - Convex features will be disabled")
            self.config["convex_enabled"] = False
            return errors, warnings
        
        if convex_url:
            is_valid, error = self.validate_url(convex_url, "CONVEX_HTTP_URL")
            if not is_valid:
                errors.append(error)
            else:
                self.config["CONVEX_HTTP_URL"] = convex_url
            
        self.config["convex_enabled"] = bool(convex_url)
        
        return errors, warnings
    
    def validate_optional_vars(self) -> Tuple[List[str], List[str]]:
        """Validate optional environment variables"""
        errors = []
        warnings = []
        
        for var in self.OPTIONAL_ENV_VARS:
            value = os.getenv(var)
            if value:
                self.config[var] = value
            else:
                # Only warn for critical optional vars in production
                if self.environment == "production" and var in ["GOOGLE_CLIENT_ID", "STRIPE_API_KEY"]:
                    warnings.append(f"Optional but recommended variable {var} is not set in production")
        
        return errors, warnings
    
    def validate_redis_config(self) -> Tuple[List[str], List[str]]:
        """Validate Redis configuration"""
        errors = []
        warnings = []
        
        redis_enabled = os.getenv("REDIS_ENABLED", "false" if not self.is_cloud_run else "true").lower() == "true"
        redis_host = os.getenv("REDIS_HOST")
        redis_port = os.getenv("REDIS_PORT", "6379")
        
        if redis_enabled and not redis_host:
            errors.append("REDIS_ENABLED is true but REDIS_HOST is not set")
        
        if redis_host and not redis_enabled:
            warnings.append("REDIS_HOST is set but REDIS_ENABLED is false")
        
        self.config.update({
            "redis_enabled": redis_enabled,
            "redis_host": redis_host,
            "redis_port": redis_port
        })
        
        return errors, warnings
    
    def validate_environment_specific(self) -> Tuple[List[str], List[str]]:
        """Validate environment-specific requirements"""
        errors = []
        warnings = []
        
        if self.environment == "production":
            # Production-specific validations
            if not os.getenv("GOOGLE_APPLICATION_CREDENTIALS"):
                warnings.append("GOOGLE_APPLICATION_CREDENTIALS not set in production")
            
            if not os.getenv("STRIPE_API_KEY"):
                warnings.append("STRIPE_API_KEY not set in production")
                
        elif self.environment == "development":
            # Development-specific validations
            if not os.getenv("REDIS_ENABLED"):
                warnings.append("REDIS_ENABLED not explicitly set in development")
        
        self.config["environment"] = self.environment
        self.config["is_cloud_run"] = self.is_cloud_run
        
        return errors, warnings
    
    def validate_all(self) -> ValidationResult:
        """Perform complete configuration validation"""
        all_errors = []
        all_warnings = []
        
        # Validate required variables
        errors, warnings = self.validate_required_vars()
        all_errors.extend(errors)
        all_warnings.extend(warnings)
        
        # Validate Convex configuration
        errors, warnings = self.validate_convex_config()
        all_errors.extend(errors)
        all_warnings.extend(warnings)
        
        # Validate optional variables
        errors, warnings = self.validate_optional_vars()
        all_errors.extend(errors)
        all_warnings.extend(warnings)
        
        # Validate Redis configuration
        errors, warnings = self.validate_redis_config()
        all_errors.extend(errors)
        all_warnings.extend(warnings)
        
        # Validate environment-specific requirements
        errors, warnings = self.validate_environment_specific()
        all_errors.extend(errors)
        all_warnings.extend(warnings)
        
        return ValidationResult(
            is_valid=len(all_errors) == 0,
            errors=all_errors,
            warnings=all_warnings,
            config=self.config
        )

async def check_service_health(url: str, service_name: str, timeout: int = 10) -> ServiceHealthResult:
    """Check health of a service endpoint"""
    start_time = asyncio.get_event_loop().time()
    
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(url)
            response_time = int((asyncio.get_event_loop().time() - start_time) * 1000)
            
            if response.status_code == 200:
                return ServiceHealthResult(
                    service_name=service_name,
                    is_healthy=True,
                    response_time_ms=response_time,
                    details={"status_code": response.status_code}
                )
            else:
                return ServiceHealthResult(
                    service_name=service_name,
                    is_healthy=False,
                    response_time_ms=response_time,
                    error=f"HTTP {response.status_code}",
                    details={"status_code": response.status_code}
                )
                
    except Exception as e:
        response_time = int((asyncio.get_event_loop().time() - start_time) * 1000)
        return ServiceHealthResult(
            service_name=service_name,
            is_healthy=False,
            response_time_ms=response_time,
            error=str(e),
            details={"error_type": type(e).__name__}
        )

async def perform_service_health_checks(config: Dict[str, Any]) -> List[ServiceHealthResult]:
    """Perform health checks on configured services"""
    health_checks = []
    
    # Check Convex if enabled
    if config.get("convex_enabled") and config.get("CONVEX_HTTP_URL"):
        convex_url = config["CONVEX_HTTP_URL"].rstrip("/") + "/api/health"
        health_checks.append(
            check_service_health(convex_url, "convex", timeout=10)
        )
    
    # Check Redis if enabled (basic connectivity)
    if config.get("redis_enabled") and config.get("redis_host"):
        # Note: This would require a Redis health check implementation
        pass
    
    if health_checks:
        return await asyncio.gather(*health_checks)
    else:
        return []

def log_validation_results(result: ValidationResult):
    """Log configuration validation results"""
    logger.info("🔧 [CONFIG] Backend configuration validation:")
    logger.info(f"   Status: {'✅ Valid' if result.is_valid else '❌ Invalid'}")
    logger.info(f"   Environment: {result.config.get('environment', 'unknown')}")
    logger.info(f"   Cloud Run: {result.config.get('is_cloud_run', False)}")
    
    if result.config.get("BACKEND_URL"):
        logger.info(f"   Backend URL: {result.config['BACKEND_URL']}")
    if result.config.get("FRONTEND_URL"):
        logger.info(f"   Frontend URL: {result.config['FRONTEND_URL']}")
    if result.config.get("CONVEX_HTTP_URL"):
        logger.info(f"   Convex URL: {result.config['CONVEX_HTTP_URL']}")
    
    logger.info("   Features:")
    logger.info(f"     Convex Integration: {'✅' if result.config.get('convex_enabled') else '❌'}")
    logger.info(f"     Redis Caching: {'✅' if result.config.get('redis_enabled') else '❌'}")
    
    if result.errors:
        logger.error("❌ [CONFIG] Configuration errors:")
        for error in result.errors:
            logger.error(f"   - {error}")
    
    if result.warnings:
        logger.warning("⚠️ [CONFIG] Configuration warnings:")
        for warning in result.warnings:
            logger.warning(f"   - {warning}")

async def log_health_check_results(health_results: List[ServiceHealthResult]):
    """Log service health check results"""
    if not health_results:
        logger.info("🏥 [HEALTH] No service health checks performed")
        return
        
    logger.info("🏥 [HEALTH] Service health check results:")
    
    for result in health_results:
        status_emoji = "✅" if result.is_healthy else "❌"
        logger.info(f"   {status_emoji} {result.service_name}: {'healthy' if result.is_healthy else 'unhealthy'} ({result.response_time_ms}ms)")
        
        if result.error:
            logger.warning(f"     Error: {result.error}")
        if result.details:
            details_str = ", ".join([f"{k}={v}" for k, v in result.details.items()])
            logger.info(f"     Details: {details_str}")

def validate_startup_config() -> ValidationResult:
    """Perform startup configuration validation"""
    validator = BackendConfigValidator()
    result = validator.validate_all()
    
    log_validation_results(result)
    
    if not result.is_valid:
        error_message = f"Backend startup failed due to configuration errors:\n" + "\n".join([f"  - {e}" for e in result.errors])
        logger.error("💥 [CONFIG] " + error_message)
        raise RuntimeError(error_message)
    
    if result.warnings:
        logger.warning("⚠️ [CONFIG] Backend started with configuration warnings. Some features may not work properly.")
    else:
        logger.info("✅ [CONFIG] All configuration checks passed successfully")
    
    return result

async def validate_startup_services(config: Dict[str, Any]) -> List[ServiceHealthResult]:
    """Perform startup service validation"""
    health_results = await perform_service_health_checks(config)
    await log_health_check_results(health_results)
    
    # Check if any critical services are unhealthy
    critical_failures = [r for r in health_results if not r.is_healthy and r.service_name in ["convex"]]
    
    if critical_failures:
        logger.warning("⚠️ [HEALTH] Some critical services are unhealthy but startup will continue")
        for failure in critical_failures:
            logger.warning(f"   - {failure.service_name}: {failure.error}")
    else:
        logger.info("✅ [HEALTH] All critical services are healthy")
    
    return health_results
