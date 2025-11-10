"""
Convergence Preset Config Generation Endpoints

Generates Convergence optimization configurations from Convex-stored presets.
Uses the-convergence package examples as source of truth.
"""

from fastapi import APIRouter, Depends, HTTPException, status, Request
from typing import Dict, Any, List, Optional
from pydantic import BaseModel
import logging
import json
import yaml
import os
import time
from app.auth.auth_service import auth_service
from app.convex_toolkit.api.convergence_convex import ConvergenceConvex

router = APIRouter()
logger = logging.getLogger(__name__)

class PresetConfigRequest(BaseModel):
    user_id: str
    system_name: str
    preset_id: str  # "openai", "browserbase", "groq", "azure"
    overrides: Optional[Dict[str, Any]] = None

class PresetConfigResponse(BaseModel):
    success: bool
    message: str
    config_id: Optional[str] = None
    config_preview: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

async def _setup_api_keys(user_id: str, config: dict):
    """Set up environment variables for API keys from backend .env"""
    # Extract API key env var from config
    api_key_env = config['api']['auth']['token_env']
    
    # Use backend .env (all keys are already provided)
    if api_key_env in os.environ:
        logger.info(f"[CONVERGENCE] Using {api_key_env} from backend .env")
    else:
        logger.error(f"[CONVERGENCE] No API key found for {api_key_env}")
        logger.error(f"[CONVERGENCE] Available env vars: {list(os.environ.keys())}")
        return False
    
    # For Reddit presets, also validate Reddit API credentials
    if "reddit" in config.get("api", {}).get("name", "").lower() and "agent" in config:
        reddit_auth = config["agent"].get("reddit_auth", {})
        required_reddit_vars = [
            reddit_auth.get("client_id_env"),
            reddit_auth.get("client_secret_env"), 
            reddit_auth.get("username_env"),
            reddit_auth.get("password_env")
        ]
        
        missing_vars = [var for var in required_reddit_vars if var and var not in os.environ]
        if missing_vars:
            logger.error(f"[CONVERGENCE] Missing Reddit API credentials: {missing_vars}")
            return False
        else:
            logger.info(f"[CONVERGENCE] ✅ All Reddit API credentials available")
    
    return True

def _get_preset_evaluator_config(preset_id: str) -> dict:
    """Get evaluator configuration for specific preset"""
    evaluator_configs = {
        "groq": {
            "enabled": True,
            "module": "groq_responses",
            "function": "score_groq_response"
        },
        "openai": {
            "enabled": True,
            "module": "openai_responses", 
            "function": "score_openai_response"
        },
        "browserbase": {
            "enabled": True,
            "module": "browserbase_evaluator",
            "function": "score_browserbase_response"
        },
        "azure": {
            "enabled": True,
            "module": "azure_multi_model_evaluator",
            "function": "score_azure_response"
        },
        "reddit": {
            "enabled": True,
            "module": "reddit_evaluator",
            "function": "score_reddit_agent_response"
        }
    }
    
    return evaluator_configs.get(preset_id, {
        "enabled": False
    })

def _prepare_convergence_config(preset: dict, preset_id: str, overrides: Optional[Dict[str, Any]] = None) -> dict:
    """Prepare config for Convergence SDK"""
    config = preset['config'].copy()
    
    # Embed test cases directly in config
    config['evaluation']['test_cases'] = {
        'inline': preset['test_cases']['test_cases']
    }
    
    # Set evaluator config based on preset
    evaluator_config = _get_preset_evaluator_config(preset_id)
    config['evaluation']['custom_evaluator'] = evaluator_config
    
    if evaluator_config.get('enabled'):
        logger.info(f"[CONVERGENCE] Custom evaluator enabled: {evaluator_config['function']}")
    else:
        logger.info(f"[CONVERGENCE] Custom evaluator disabled for preset: {preset_id}")
    
    # Handle agent-specific configurations
    if preset_id == "reddit" and "agent" in config:
        logger.info(f"[CONVERGENCE] Agent config detected for Reddit preset")
        logger.info(f"[CONVERGENCE] Adapter enabled: {config.get('adapter_enabled', False)}")
    
    # Apply user overrides
    if overrides:
        config = _apply_overrides(config, overrides)
    
    return config

def _apply_overrides(config: dict, overrides: dict) -> dict:
    """Apply user overrides to config"""
    # Simple deep merge for now
    for key, value in overrides.items():
        if key in config:
            if isinstance(config[key], dict) and isinstance(value, dict):
                config[key].update(value)
            else:
                config[key] = value
        else:
            config[key] = value
    return config

def _generate_preview(config: dict) -> dict:
    """Generate config preview for frontend"""
    return {
        "api_name": config.get("api", {}).get("name", "N/A"),
        "endpoint": config.get("api", {}).get("endpoint", "N/A"),
        "parameters": list(config.get("search_space", {}).get("parameters", {}).keys()),
        "test_case_count": len(config.get("evaluation", {}).get("test_cases", {}).get("inline", [])),
        "algorithm": config.get("optimization", {}).get("algorithm", "N/A")
    }

@router.post("/generate-preset-config", response_model=PresetConfigResponse, tags=["Convergence"])
async def generate_preset_config(
    request: PresetConfigRequest,
    http_request: Request
):
    """Generate config from Convex-stored preset"""
    logger.info(f"Received preset config generation request for user {request.user_id} with preset {request.preset_id}")
    
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        current_user_id = auth_result["user_id"]
        # Initialize Convergence Convex client
        convergence_convex = ConvergenceConvex()

        # Fetch preset from Convex
        preset = await convergence_convex.get_preset_config(request.preset_id)
        
        if not preset:
            raise HTTPException(status_code=404, detail=f"Preset {request.preset_id} not found")


        # Set up environment variables for API keys
        await _setup_api_keys(request.user_id, preset['config'])

        # Prepare config for Convergence SDK
        convergence_config = _prepare_convergence_config(preset, request.preset_id, request.overrides)

        # Save as current config for the optimizer to use
        config_id = f"preset_{request.preset_id}_{int(time.time())}"
        
        # Save as current config so optimizer knows what to run
        await convergence_convex.set_current_config(
            user_id=request.user_id,
            config_id=config_id,
            preset_id=request.preset_id,
            name=preset.get('name', f"{request.preset_id.title()} Preset"),
            description=preset.get('description', ''),
            config=convergence_config,
            test_cases=preset['test_cases'],
            evaluator_code=preset.get('evaluator_code'),
            system_name=request.system_name,
            algorithm=convergence_config.get('optimization', {}).get('algorithm', 'mab_evolution'),
            status="ready"
        )

        logger.info(f"Generated preset config {config_id} for user {request.user_id}")

        return PresetConfigResponse(
            success=True,
            message=f"Preset configuration '{preset['name']}' generated successfully.",
            config_id=str(config_id),
            config_preview=_generate_preview(convergence_config)
        )

    except HTTPException as e:
        logger.error(f"HTTP Error during preset config generation: {e.detail}")
        return PresetConfigResponse(success=False, message=e.detail, error=e.detail)
    except Exception as e:
        logger.exception(f"Unexpected error during preset config generation for user {request.user_id}: {e}")
        return PresetConfigResponse(success=False, message="Internal server error during preset config generation.", error=str(e))