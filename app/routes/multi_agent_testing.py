"""
Multi-Agent Testing API Routes
Handles automated test scenario execution for multi-agent coordination
"""

from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
import logging
from datetime import datetime
import uuid

from app.agents.widget_agents.widget_executor import execute_widget
from app.auth.auth_service import auth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin/multi-agent", tags=["Multi-Agent Testing"])


class TestScenarioRequest(BaseModel):
    """Test scenario execution request."""
    user_id: str = Field(..., description="User ID")
    scenario_id: str = Field(..., description="Test scenario ID")
    auto_create_project: bool = Field(True, description="Auto-create test project")
    auto_create_widget: bool = Field(True, description="Auto-create test widget")
    capture_trace: bool = Field(True, description="Capture execution trace")


class TestScenarioResponse(BaseModel):
    """Test scenario execution response."""
    success: bool
    scenario_id: str
    project_id: str
    widget_id: str
    execution_plan: Optional[Dict[str, Any]] = None
    coordination_result: Optional[Dict[str, Any]] = None
    artifacts: Optional[List[Dict[str, Any]]] = None
    dependency_graph: Optional[Dict[str, Any]] = None
    execution_trace: Optional[List[Dict[str, Any]]] = None
    error: Optional[str] = None


# Test scenario configurations
TEST_SCENARIOS = {
    "simple-sequential": {
        "name": "Simple Sequential (2 Agents)",
        "agent_roster": [
            {
                "agentId": "researcher",
                "roleName": "Research Agent",
                "personality": "Thorough and analytical",
                "responsibilities": [
                    "Gather information from project context",
                    "Identify key facts and insights",
                    "Prepare research summary"
                ],
                "spawnCondition": "always"
            },
            {
                "agentId": "synthesizer",
                "roleName": "Synthesis Agent",
                "personality": "Clear and concise",
                "responsibilities": [
                    "Synthesize research findings",
                    "Create structured output",
                    "Generate final artifact"
                ],
                "spawnCondition": "always"
            }
        ]
    },
    "conditional-specialist": {
        "name": "Conditional Specialist (3 Agents)",
        "agent_roster": [
            {
                "agentId": "researcher",
                "roleName": "Research Agent",
                "personality": "Thorough and analytical",
                "responsibilities": [
                    "Gather information from project context",
                    "Identify potential conflicts or inconsistencies"
                ],
                "spawnCondition": "always"
            },
            {
                "agentId": "fact_checker",
                "roleName": "Fact Checker Agent",
                "personality": "Skeptical and meticulous",
                "responsibilities": [
                    "Cross-reference research findings",
                    "Verify facts and identify discrepancies",
                    "Flag unverified information"
                ],
                "spawnCondition": "if_conflicting_data"
            },
            {
                "agentId": "synthesizer",
                "roleName": "Synthesis Agent",
                "personality": "Clear and concise",
                "responsibilities": [
                    "Synthesize verified findings",
                    "Create structured output",
                    "Generate final artifact"
                ],
                "spawnCondition": "always"
            }
        ]
    },
    "complex-pipeline": {
        "name": "Complex Pipeline (4+ Agents)",
        "agent_roster": [
            {
                "agentId": "data_collector",
                "roleName": "Data Collection Agent",
                "personality": "Systematic and comprehensive",
                "responsibilities": [
                    "Collect raw data from all available sources",
                    "Organize data by category"
                ],
                "spawnCondition": "always"
            },
            {
                "agentId": "analyzer",
                "roleName": "Analysis Agent",
                "personality": "Analytical and detail-oriented",
                "responsibilities": [
                    "Analyze collected data",
                    "Identify patterns and trends",
                    "Extract key insights"
                ],
                "spawnCondition": "always"
            },
            {
                "agentId": "validator",
                "roleName": "Validation Agent",
                "personality": "Critical and thorough",
                "responsibilities": [
                    "Validate analysis findings",
                    "Check for logical consistency",
                    "Flag potential issues"
                ],
                "spawnCondition": "if_complex"
            },
            {
                "agentId": "synthesizer",
                "roleName": "Synthesis Agent",
                "personality": "Clear and structured",
                "responsibilities": [
                    "Synthesize validated insights",
                    "Create final output",
                    "Generate artifacts"
                ],
                "spawnCondition": "always"
            }
        ]
    },
    "parallel-specialists": {
        "name": "Parallel Specialists (5 Agents)",
        "agent_roster": [
            {
                "agentId": "coordinator",
                "roleName": "Coordination Agent",
                "personality": "Organized and systematic",
                "responsibilities": [
                    "Coordinate multi-specialist analysis",
                    "Define analysis scope",
                    "Prepare context for specialists"
                ],
                "spawnCondition": "always"
            },
            {
                "agentId": "technical_specialist",
                "roleName": "Technical Specialist",
                "personality": "Technical and precise",
                "responsibilities": [
                    "Analyze technical aspects",
                    "Identify technical requirements"
                ],
                "spawnCondition": "if_complex"
            },
            {
                "agentId": "business_specialist",
                "roleName": "Business Specialist",
                "personality": "Strategic and practical",
                "responsibilities": [
                    "Analyze business implications",
                    "Identify business value"
                ],
                "spawnCondition": "if_complex"
            },
            {
                "agentId": "quality_specialist",
                "roleName": "Quality Specialist",
                "personality": "Meticulous and critical",
                "responsibilities": [
                    "Assess quality and completeness",
                    "Identify gaps or issues"
                ],
                "spawnCondition": "if_artifact_exceeds"
            },
            {
                "agentId": "synthesizer",
                "roleName": "Synthesis Agent",
                "personality": "Holistic and clear",
                "responsibilities": [
                    "Merge specialist outputs",
                    "Create unified perspective",
                    "Generate final artifacts"
                ],
                "spawnCondition": "always"
            }
        ]
    }
}


@router.post("/run-test-scenario", response_model=TestScenarioResponse)
async def run_test_scenario(request: TestScenarioRequest, http_request: Request):
    """
    Execute automated test scenario for multi-agent coordination.
    
    This endpoint:
    1. Creates a test project (if auto_create_project=True)
    2. Creates a test widget with the scenario's agent roster (if auto_create_widget=True)
    3. Executes the widget using multi-agent coordination
    4. Captures detailed execution traces
    5. Returns comprehensive test results
    
    Args:
        request: Test scenario request
        http_request: FastAPI request (for auth)
    
    Returns:
        Test execution results with execution plan, coordination details, and artifacts
    """
    try:
        # Authenticate user (admin check could be added here)
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)

        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
        
        logger.info(
            f"[MULTI_AGENT_TEST] Starting test scenario: {request.scenario_id}, "
            f"user={user_id}"
        )
        
        # Get scenario configuration
        if request.scenario_id not in TEST_SCENARIOS:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown scenario: {request.scenario_id}"
            )
        
        scenario_config = TEST_SCENARIOS[request.scenario_id]
        
        # Step 1: Create test project
        project_id = await _create_test_project(user_id)
        logger.info(f"[MULTI_AGENT_TEST] Created test project: {project_id}")
        
        # Step 2: Create test widget with agent roster
        widget_id = await _create_test_widget(
            user_id=user_id,
            project_id=project_id,
            scenario_id=request.scenario_id,
            scenario_config=scenario_config
        )
        logger.info(f"[MULTI_AGENT_TEST] Created test widget: {widget_id}")
        
        # Step 3: Build widget config for execution
        widget_config = {
            "_id": widget_id,
            "widget_id": widget_id,
            "projectId": project_id,
            "title": f"Test Widget: {scenario_config['name']}",
            "widget_type": "multi_agent_test",
            "familyIdentity": {
                "familyName": scenario_config['name'],
                "mission": f"Test multi-agent coordination with scenario: {request.scenario_id}",
                "personality": "Testing and validation focused",
                "collaboration": "Full multi-agent coordination with dependency graphs"
            },
            "agentRoster": scenario_config['agent_roster']
        }
        
        # Step 4: Execute widget (skip information check for testing)
        logger.info(f"[MULTI_AGENT_TEST] Executing widget with multi-agent coordination")
        
        # For testing, we bypass the normal widget executor flow and go directly
        # to multi-agent execution to avoid user input checks
        execution_result = await _execute_test_widget(
            widget_id=widget_id,
            widget_config=widget_config,
            user_id=user_id,
            project_id=project_id
        )
        
        logger.info(
            f"[MULTI_AGENT_TEST] Execution complete: "
            f"status={execution_result.get('status')}"
        )
        
        # Step 5: Build comprehensive response
        return TestScenarioResponse(
            success=execution_result.get("status") == "completed",
            scenario_id=request.scenario_id,
            project_id=project_id,
            widget_id=widget_id,
            execution_plan=execution_result.get("execution_plan"),
            coordination_result=execution_result.get("coordination_result"),
            artifacts=execution_result.get("artifacts", []),
            dependency_graph=None,  # Could be built from execution_plan if needed
            execution_trace=None,  # Could be built from coordination_result if needed
            error=None if execution_result.get("status") == "completed" else "Execution did not complete"
        )
        
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(
            f"[MULTI_AGENT_TEST] Test scenario failed: {e}",
            exc_info=True
        )
        raise HTTPException(status_code=500, detail=str(e))


async def _execute_test_widget(
    widget_id: str,
    widget_config: Dict[str, Any],
    user_id: str,
    project_id: str
) -> Dict[str, Any]:
    """
    Execute test widget using REAL execute_widget function from widget_executor.
    Creates actual artifacts in Convex via the real production flow.
    """
    from app.agents.widget_agents.widget_executor import execute_widget
    from app.agents.widget_agents.widget_question import NeedsUserInputException
    from datetime import datetime
    
    try:
        agent_roster = widget_config.get("agentRoster", [])
        
        if not agent_roster or len(agent_roster) < 2:
            raise ValueError(f"Test widget must have 2+ agents, got {len(agent_roster)}")
        
        logger.info(
            f"[TEST_WIDGET] Executing test widget with {len(agent_roster)} agents using REAL execute_widget"
        )
        
        # Build realistic execution prompt with enough context to bypass information check
        family_identity = widget_config.get("familyIdentity", {})
        family_name = family_identity.get("familyName", "Test Family")
        mission = family_identity.get("mission", "Test mission")
        
        execution_prompt = f"""
# Test Execution Context

**Project Type:** Product Launch Planning
**Domain:** Technology Product Development
**Primary Focus:** Coordinating multi-functional team for new AI product launch
**Timeline:** Q1 2024 launch target

**Project Goals:**
1. Develop comprehensive go-to-market strategy
2. Coordinate engineering, marketing, and sales teams
3. Track launch milestones and dependencies
4. Ensure quality standards across all deliverables

**Current Phase:** Planning & Coordination
**Team Size:** 15 people across 4 departments
**Budget:** $500K allocated for launch activities

**Success Criteria:**
- All launch materials ready 2 weeks before launch date
- Marketing campaign generates 10K qualified leads
- Engineering delivers stable v1.0 with <5% critical bugs
- Sales team trained and ready with demo materials

**Key Stakeholders:**
- Product Manager: Sarah Chen
- Engineering Lead: Michael Rodriguez  
- Marketing Director: Jessica Thompson
- Sales VP: David Kim

**Known Challenges:**
- Tight timeline with holiday season overlap
- Cross-functional coordination complexity
- Need for rapid iteration based on beta feedback
- Resource constraints in design team

This is a test execution to validate the {family_name} can handle this scenario.
Please generate appropriate artifacts for tracking and managing this product launch.
"""
        
        # Get conversation_id from project (stored when conversation is created)
        from app.convex_toolkit.api.projects import get_project_by_id
        project = await get_project_by_id(project_id, user_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
        
        conversation_id = project.get("conversationId")
        if not conversation_id:
            raise HTTPException(status_code=400, detail=f"Project {project_id} has no conversationId - conversation must be created first")
        
        # Call the REAL execute_widget function
        result = await execute_widget(
            widget_id=widget_id,
            widget_config=widget_config,
            user_id=user_id,
            project_id=project_id,
            conversation_id=conversation_id,  # From project (stored when conversation created)
            execution_prompt=execution_prompt
        )
        
        logger.info(
            f"[TEST_WIDGET] Real execution complete: "
            f"{len(result.get('artifacts', []))} artifacts created"
        )
        
        return result
        
    except NeedsUserInputException as e:
        # Widget needs more info - this is actually GOOD for testing the information check
        logger.info(f"[TEST_WIDGET] Widget correctly identified it needs more info: {e}")
        return {
            "output_id": f"{widget_id}_{int(datetime.now().timestamp())}",
            "artifacts": [],
            "project_id": project_id,
            "widget_id": widget_id,
            "status": "needs_input",
            "question": str(e),
            "message": "Widget correctly identified it needs user input - information check working!"
        }
    except Exception as e:
        logger.error(f"[TEST_WIDGET] Execution failed: {e}", exc_info=True)
        raise


async def _create_test_project(user_id: str) -> str:
    """Generate test project ID for multi-agent testing."""
    # For testing, we just generate a unique ID
    # In a production implementation, this would create a real project in Convex
    test_project_id = f"test_ma_{uuid.uuid4().hex[:12]}"
    
    logger.info(f"[MULTI_AGENT_TEST] Generated test project ID: {test_project_id}")
    
    return test_project_id


async def _create_test_widget(
    user_id: str,
    project_id: str,
    scenario_id: str,
    scenario_config: Dict[str, Any]
) -> str:
    """Generate test widget ID for the scenario."""
    # For testing, we just generate a unique ID
    # In a production implementation, this would create a real widget in Convex
    test_widget_id = f"test_widget_{scenario_id}_{uuid.uuid4().hex[:8]}"
    
    logger.info(
        f"[MULTI_AGENT_TEST] Generated test widget ID: {test_widget_id} "
        f"for scenario: {scenario_id}"
    )
    
    return test_widget_id

