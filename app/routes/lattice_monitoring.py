"""
Lattice monitoring endpoints for admin dashboard.

Provides visibility into measurement flow, coupling topology, and agent health.
Pattern: PT:29 (Admin-only feature), PT:1 (Full-Stack API)
"""

import logging
import sys
import io
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from typing import Dict, List, Optional, Any
from datetime import datetime

from app.auth.auth_service import auth_service
from app.lattice.core.state_manager import get_state_manager
from app.convex_toolkit.api.base import call_convex_api

router = APIRouter(prefix="/admin/lattice", tags=["lattice_monitoring"])
logger = logging.getLogger(__name__)


class LatticeMetricsResponse(BaseModel):
    """Lattice metrics response."""
    measurement_count: int = Field(0, description="Total measurements emitted")
    average_latency_ms: float = Field(0.0, description="Average propagation latency (ms)")
    coupling_activation_rate: float = Field(0.0, description="Coupling activation rate (0-1)")
    active_agents: int = Field(0, description="Number of active agents")
    timestamp: float = Field(..., description="Timestamp of metrics collection")


class LatticeTopologyResponse(BaseModel):
    """Lattice topology (coupling matrix) response."""
    coupling_matrix: Dict[str, List[str]] = Field(..., description="Agent -> list of agents it listens to")
    agent_count: int = Field(..., description="Number of registered agents")
    edge_count: int = Field(..., description="Number of coupling edges")
    has_cycles: bool = Field(..., description="Whether coupling matrix has cycles")


class AgentHealth(BaseModel):
    """Individual agent health status."""
    agent_type: str = Field(..., description="Agent type/name")
    is_running: bool = Field(..., description="Whether agent is running")
    subscribed_channels: List[str] = Field(default_factory=list, description="Channels agent is subscribed to")
    last_activity: Optional[float] = Field(None, description="Last activity timestamp")


class LatticeHealthResponse(BaseModel):
    """Lattice health status response."""
    agents: List[AgentHealth] = Field(default_factory=list, description="Agent health statuses")
    lattice_enabled: bool = Field(..., description="Whether lattice is enabled")
    redis_available: bool = Field(..., description="Whether Redis is available")
    total_agents: int = Field(0, description="Total number of agents")


async def check_admin_status(user_id: str) -> bool:
    """Check if user is admin (PT:29 pattern)."""
    try:
        role_response = await call_convex_api(
            path="api/auth/getUserRole",
            method="GET",
            args={"userId": user_id}
        )
        if role_response.get("success") and role_response.get("data"):
            user_role = role_response["data"].get("role", "user")
            return user_role in ["admin", "super_admin"]
    except Exception as e:
        logger.warning(f"[LATTICE_MONITORING] Failed to check admin status: {e}")
    return False


@router.get("/metrics", response_model=LatticeMetricsResponse)
async def get_lattice_metrics(http_request: Request):
    """
    Get lattice metrics (admin only).
    
    Returns aggregate metrics about measurement flow.
    Pattern: PT:29 (Admin-only feature)
    """
    # Auth via http_request (LAW II)
    auth_result = await auth_service.authenticate_request(http_request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    # Admin check (PT:29)
    is_admin = await check_admin_status(user_id)
    if not is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin privileges required to access lattice metrics"
        )
    
    # Get state manager
    state_manager = await get_state_manager()
    coupling_matrix = state_manager.get_coupling_matrix()
    
    # Calculate metrics (simplified - real implementation would track these)
    agent_count = len(coupling_matrix)
    edge_count = sum(len(targets) for targets in coupling_matrix.values())
    
    # Placeholder metrics (real implementation would track actual measurements)
    return LatticeMetricsResponse(
        measurement_count=0,  # TODO: Track actual measurement count
        average_latency_ms=0.0,  # TODO: Track actual latency
        coupling_activation_rate=0.0,  # TODO: Track activation rate
        active_agents=agent_count,
        timestamp=datetime.now().timestamp()
    )


@router.get("/topology", response_model=LatticeTopologyResponse)
async def get_lattice_topology(http_request: Request):
    """
    Get lattice topology (coupling matrix) (admin only).
    
    Returns the current coupling matrix showing agent relationships.
    Pattern: PT:29 (Admin-only feature)
    """
    # Auth via http_request (LAW II)
    auth_result = await auth_service.authenticate_request(http_request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    # Admin check (PT:29)
    is_admin = await check_admin_status(user_id)
    if not is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin privileges required to access lattice topology"
        )
    
    # Get state manager and coupling matrix
    state_manager = await get_state_manager()
    coupling_matrix = state_manager.get_coupling_matrix()
    
    # Validate for cycles
    has_cycles = not state_manager.validate_coupling_matrix()
    
    # Calculate edge count
    edge_count = sum(len(targets) for targets in coupling_matrix.values())
    
    return LatticeTopologyResponse(
        coupling_matrix=coupling_matrix,
        agent_count=len(coupling_matrix),
        edge_count=edge_count,
        has_cycles=has_cycles
    )


@router.get("/health", response_model=LatticeHealthResponse)
async def get_lattice_health(http_request: Request):
    """
    Get lattice health status (admin only).
    
    Returns health status of all registered agents.
    Pattern: PT:29 (Admin-only feature)
    """
    # Auth via http_request (LAW II)
    auth_result = await auth_service.authenticate_request(http_request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    # Admin check (PT:29)
    is_admin = await check_admin_status(user_id)
    if not is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin privileges required to access lattice health"
        )
    
    # Get state manager
    state_manager = await get_state_manager()
    coupling_matrix = state_manager.get_coupling_matrix()
    
    # Check Redis availability
    from app.rate_limiter.redis_client import get_redis_client
    redis_client = await get_redis_client()
    redis_available = redis_client is not None
    
    # Check lattice enabled
    import os
    lattice_enabled = os.getenv("LATTICE_ENABLED", "false").lower() == "true"
    
    # Build agent health list (simplified - real implementation would track actual status)
    agents = []
    for agent_type, coupling_targets in coupling_matrix.items():
        # Get subscriptions for this agent
        channels = state_manager.get_subscriptions(agent_type, None)
        
        agents.append(AgentHealth(
            agent_type=agent_type,
            is_running=False,  # TODO: Track actual running status
            subscribed_channels=channels,
            last_activity=None  # TODO: Track actual last activity
        ))
    
    return LatticeHealthResponse(
        agents=agents,
        lattice_enabled=lattice_enabled,
        redis_available=redis_available,
        total_agents=len(agents)
    )


class TestHarnessResponse(BaseModel):
    """Test harness execution response."""
    success: bool = Field(..., description="Whether tests passed")
    exit_code: int = Field(..., description="Pytest exit code (0 = success, non-zero = failure)")
    output: str = Field(..., description="Test output/logs")
    tests_passed: int = Field(0, description="Number of tests passed")
    tests_failed: int = Field(0, description="Number of tests failed")
    duration_seconds: float = Field(0.0, description="Test execution duration")


@router.post("/test-harness", response_model=TestHarnessResponse)
async def run_test_harness(http_request: Request):
    """
    Run lattice test harness (admin only).
    
    Executes the test harness programmatically and returns results.
    Pattern: PT:29 (Admin-only feature), PT:22 (Real integration test)
    """
    import time
    import pytest
    from pathlib import Path
    
    # Auth via http_request (LAW II)
    auth_result = await auth_service.authenticate_request(http_request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    # Admin check (PT:29)
    is_admin = await check_admin_status(user_id)
    if not is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin privileges required to run test harness"
        )
    
    # Get test file path
    test_file = Path(__file__).parent.parent.parent / "tests" / "lattice" / "test_lattice_harness.py"
    
    if not test_file.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Test file not found: {test_file}"
        )
    
    # Capture stdout/stderr
    stdout_capture = io.StringIO()
    stderr_capture = io.StringIO()
    
    start_time = time.time()
    
    try:
        # Run pytest programmatically
        # Use -v for verbose, -s for no capture (show print statements)
        # Capture output to string buffers
        # Note: pytest.main() outputs to sys.stdout/stderr, so we capture those
        old_stdout = sys.stdout
        old_stderr = sys.stderr
        sys.stdout = stdout_capture
        sys.stderr = stderr_capture
        
        try:
            exit_code = pytest.main([
                str(test_file),
                "-v",
                "-s",  # Don't capture output (show print statements)
                "--tb=short",  # Short traceback format
            ])
        finally:
            # Restore stdout/stderr
            sys.stdout = old_stdout
            sys.stderr = old_stderr
        
        duration = time.time() - start_time
        
        # Combine stdout and stderr
        output = stdout_capture.getvalue() + stderr_capture.getvalue()
        
        # Parse test results from output (basic parsing)
        tests_passed = output.count("PASSED")
        tests_failed = output.count("FAILED")
        
        success = exit_code == 0
        
        logger.info(f"[LATTICE_TEST_HARNESS] Execution completed: success={success}, duration={duration:.2f}s")
        
        return TestHarnessResponse(
            success=success,
            exit_code=exit_code,
            output=output,
            tests_passed=tests_passed,
            tests_failed=tests_failed,
            duration_seconds=duration
        )
        
    except Exception as e:
        duration = time.time() - start_time
        error_output = f"Error running test harness: {str(e)}\n\n{stdout_capture.getvalue()}\n{stderr_capture.getvalue()}"
        
        logger.error(f"[LATTICE_TEST_HARNESS] Execution failed: {e}")
        
        return TestHarnessResponse(
            success=False,
            exit_code=1,
            output=error_output,
            tests_passed=0,
            tests_failed=0,
            duration_seconds=duration
        )

