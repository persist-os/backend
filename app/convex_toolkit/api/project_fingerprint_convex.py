"""
Project Fingerprint Convex API Integration

Handles all Convex operations for project fingerprints including creation, 
retrieval, updates, and deletion.
"""

from typing import Dict, Any, Optional
import logging
from .base import call_convex_api

logger = logging.getLogger(__name__)


async def create_fingerprint(
    project_id: str,
    user_id: str,
    fingerprint_data: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Create a new project fingerprint in Convex.
    
    Args:
        project_id (str): The ID of the project
        user_id (str): The ID of the user
        fingerprint_data (Dict[str, Any]): The fingerprint data from the AI agent
        
    Returns:
        Dict[str, Any]: The created fingerprint data or error
    """
    try:
        logger.info(f"[create_fingerprint] Creating fingerprint for project {project_id} by user {user_id}")
        
        # Prepare the data for Convex mutation
        # Remove userId from fingerprint_data if it exists to prevent override
        clean_fingerprint_data = {k: v for k, v in fingerprint_data.items() if k != "userId"}
        
        # Validate required fields before sending to Convex
        required_fields = ['name', 'domain', 'complexity_level', 'collaboration_style', 'time_horizon']
        for field in required_fields:
            if field not in clean_fingerprint_data or clean_fingerprint_data[field] is None:
                logger.error(f"Missing required field '{field}' in fingerprint data")
                return {
                    "success": False,
                    "error": f"Missing required field: {field}"
                }
        
        # Validate data types and ranges
        if not isinstance(clean_fingerprint_data.get('complexity_level'), int) or not (1 <= clean_fingerprint_data.get('complexity_level', 0) <= 10):
            logger.error(f"Invalid complexity_level: {clean_fingerprint_data.get('complexity_level')}")
            return {
                "success": False,
                "error": "complexity_level must be an integer between 1 and 10"
            }
        
        logger.info(f"Data validation passed for fingerprint creation")
        
        convex_args = {
            "projectId": project_id,
            "userId": user_id,
            "name": clean_fingerprint_data.get("name", "AI-Generated Project"),
            "description": clean_fingerprint_data.get("description"),
            
            # AI-Discovered Project Nature
            "domain": clean_fingerprint_data.get("domain"),
            "complexity_level": clean_fingerprint_data.get("complexity_level"),
            "collaboration_style": clean_fingerprint_data.get("collaboration_style"),
            "time_horizon": clean_fingerprint_data.get("time_horizon"),
            
            # AI-Generated Project Archetype
            "primary_pattern": clean_fingerprint_data.get("primary_pattern"),
            "working_style": clean_fingerprint_data.get("working_style", []),
            "decision_making": clean_fingerprint_data.get("decision_making"),
            "energy_patterns": clean_fingerprint_data.get("energy_patterns"),
            
            # Intentions
            "core_intention": clean_fingerprint_data.get("core_intention"),
            "success_vision": clean_fingerprint_data.get("success_vision"),
            "value_creation": clean_fingerprint_data.get("value_creation"),
            "personal_growth": clean_fingerprint_data.get("personal_growth", []),
            
            # Dynamic Timeline
            "natural_rhythm": clean_fingerprint_data.get("natural_rhythm"),
            "key_phases": clean_fingerprint_data.get("key_phases", []),
            "flexibility_preference": clean_fingerprint_data.get("flexibility_preference"),
            
            # Output Desires
            "tangible_deliverables": clean_fingerprint_data.get("tangible_deliverables", []),
            "intangible_benefits": clean_fingerprint_data.get("intangible_benefits", []),
            "measurement_approach": clean_fingerprint_data.get("measurement_approach"),
            "sharing_intention": clean_fingerprint_data.get("sharing_intention"),
            
            # Interface Preferences
            "cognitive_load_preference": clean_fingerprint_data.get("cognitive_load_preference"),
            "information_density": clean_fingerprint_data.get("information_density"),
            "motivation_style": clean_fingerprint_data.get("motivation_style", []),
            "feedback_frequency": clean_fingerprint_data.get("feedback_frequency"),
            
            # Evolution Intelligence
            "learning_sensitivity": clean_fingerprint_data.get("learning_sensitivity"),
            "change_triggers": clean_fingerprint_data.get("change_triggers", []),
            "stability_zones": clean_fingerprint_data.get("stability_zones", []),
            "growth_edges": clean_fingerprint_data.get("growth_edges", []),
            
            # AI Agent Coordination
            "morning_persona": clean_fingerprint_data.get("morning_persona", {}),
            "evening_persona": clean_fingerprint_data.get("evening_persona", {}),
            "event_triggers": clean_fingerprint_data.get("event_triggers", []),
            
            # AI Prompt Generation
            "base_personality": clean_fingerprint_data.get("base_personality"),
            "project_voice": clean_fingerprint_data.get("project_voice"),
            "question_generation_style": clean_fingerprint_data.get("question_generation_style"),
            "suggestion_approach": clean_fingerprint_data.get("suggestion_approach"),
            "clarification_method": clean_fingerprint_data.get("clarification_method"),
            
            # Dynamic Intelligence Fields
            "dynamic_dimensions": clean_fingerprint_data.get("dynamic_dimensions", []),
            
            # Contextual Awareness
            "user_constraints": clean_fingerprint_data.get("user_constraints", []),
            "external_dependencies": clean_fingerprint_data.get("external_dependencies", []),
            "support_systems": clean_fingerprint_data.get("support_systems", []),
            "potential_obstacles": clean_fingerprint_data.get("potential_obstacles", []),
            
            # Metadata
            "intelligence_version": clean_fingerprint_data.get("intelligence_version", "1.0.0"),
            "status": clean_fingerprint_data.get("status", "active"),
        }
        
        # Log the request details for debugging
        logger.info(f"[create_fingerprint] Sending request to Convex with {len(convex_args)} fields")
        logger.debug(f"[create_fingerprint] Request data keys: {list(convex_args.keys())}")
        logger.debug(f"[create_fingerprint] Project ID: {project_id}, User ID: {user_id}")
        
        # Call the Convex mutation
        result = await call_convex_api(
            path="api/project-fingerprint/createFingerprint",
            method="POST",
            args=convex_args
        )
        
        logger.info(f"[create_fingerprint] Convex response: {result}")
        logger.debug(f"[create_fingerprint] Response type: {type(result)}, Success: {result.get('success') if result else 'None'}")
        
        if result and result.get("success"):
            return {
                "success": True,
                "fingerprint_id": result.get("data"),
                "data": result.get("data")
            }
        else:
            error_msg = result.get("error", "Unknown error from Convex") if result else "Empty response from Convex"
            logger.error(f"[create_fingerprint] Failed to create fingerprint: {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }
            
    except Exception as e:
        logger.error(f"[create_fingerprint] Exception during fingerprint creation: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }


async def get_fingerprint(
    fingerprint_id: str,
    user_id: str
) -> Dict[str, Any]:
    """
    Get a project fingerprint by ID from Convex.
    
    Args:
        fingerprint_id (str): The ID of the fingerprint
        user_id (str): The ID of the user
        
    Returns:
        Dict[str, Any]: The fingerprint data or error
    """
    try:
        logger.info(f"[get_fingerprint] Getting fingerprint {fingerprint_id} for user {user_id}")
        
        result = await call_convex_api(
            path=f"api/project-fingerprint/getFingerprint",
            method="POST",
            args={
                "fingerprintId": fingerprint_id,
                "userId": user_id
            }
        )
        
        logger.info(f"[get_fingerprint] Convex response: {result}")
        
        if result and result.get("success"):
            return {
                "success": True,
                "fingerprint": result.get("data")
            }
        else:
            error_msg = result.get("error", "Fingerprint not found") if result else "Empty response from Convex"
            return {
                "success": False,
                "error": error_msg
            }
            
    except Exception as e:
        logger.error(f"[get_fingerprint] Exception during fingerprint retrieval: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }


async def get_fingerprint_by_project(
    project_id: str,
    user_id: str
) -> Dict[str, Any]:
    """
    Get a project fingerprint by project ID from Convex.
    
    Args:
        project_id (str): The ID of the project
        user_id (str): The ID of the user
        
    Returns:
        Dict[str, Any]: The fingerprint data or error
    """
    try:
        logger.info(f"[get_fingerprint_by_project] Getting fingerprint for project {project_id} by user {user_id}")
        
        result = await call_convex_api(
            path="api/project-fingerprint/getFingerprintByProject",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id
            }
        )
        
        logger.info(f"[get_fingerprint_by_project] Convex response: {result}")
        
        if result and result.get("success"):
            return {
                "success": True,
                "fingerprint": result.get("data")
            }
        else:
            # No fingerprint found for this project is not an error
            return {
                "success": True,
                "fingerprint": None
            }
            
    except Exception as e:
        logger.error(f"[get_fingerprint_by_project] Exception during fingerprint retrieval: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }


async def update_fingerprint(
    fingerprint_id: str,
    user_id: str,
    updates: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Update an existing project fingerprint in Convex.
    
    Args:
        fingerprint_id (str): The ID of the fingerprint
        user_id (str): The ID of the user
        updates (Dict[str, Any]): The updates to apply
        
    Returns:
        Dict[str, Any]: Success status or error
    """
    try:
        logger.info(f"[update_fingerprint] Updating fingerprint {fingerprint_id} for user {user_id}")
        
        result = await call_convex_api(
            path="api/project-fingerprint/updateFingerprint",
            method="POST",
            args={
                "fingerprintId": fingerprint_id,
                "userId": user_id,
                "updates": updates
            }
        )
        
        logger.info(f"[update_fingerprint] Convex response: {result}")
        
        if result and result.get("success"):
            return {
                "success": True,
                "data": result.get("data")
            }
        else:
            error_msg = result.get("error", "Failed to update fingerprint") if result else "Empty response from Convex"
            return {
                "success": False,
                "error": error_msg
            }
            
    except Exception as e:
        logger.error(f"[update_fingerprint] Exception during fingerprint update: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }


async def delete_fingerprint(
    fingerprint_id: str,
    user_id: str
) -> Dict[str, Any]:
    """
    Delete a project fingerprint from Convex.
    
    Args:
        fingerprint_id (str): The ID of the fingerprint
        user_id (str): The ID of the user
        
    Returns:
        Dict[str, Any]: Success status or error
    """
    try:
        logger.info(f"[delete_fingerprint] Deleting fingerprint {fingerprint_id} for user {user_id}")
        
        result = await call_convex_api(
            path="api/project-fingerprint/deleteFingerprint",
            method="POST",
            args={
                "fingerprintId": fingerprint_id,
                "userId": user_id
            }
        )
        
        logger.info(f"[delete_fingerprint] Convex response: {result}")
        
        if result and result.get("success"):
            return {
                "success": True,
                "data": result.get("data")
            }
        else:
            error_msg = result.get("error", "Failed to delete fingerprint") if result else "Empty response from Convex"
            return {
                "success": False,
                "error": error_msg
            }
            
    except Exception as e:
        logger.error(f"[delete_fingerprint] Exception during fingerprint deletion: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }
