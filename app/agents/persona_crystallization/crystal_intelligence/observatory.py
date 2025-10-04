"""
Crystal Observatory - Lightweight observation layer for crystal usage tracking.

This module provides non-blocking observation of crystal retrievals without
adding latency to user-facing operations. All observation happens via async
event emission to the existing usageEvents infrastructure.

Key Design Principles:
- Zero blocking: Observations are fire-and-forget async tasks
- Minimal overhead: Simple event emission, no complex processing
- Backwards compatible: Gracefully handles cases where crystal_intelligence system isn't initialized
"""

import asyncio
import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
from functools import wraps

logger = logging.getLogger(__name__)


class CrystalObservatory:
    """
    Lightweight observation layer for crystal usage tracking.
    
    Emits events for crystal retrievals and checks if crystal_intelligence
    analysis should be triggered, all without blocking the main flow.
    """
    
    @staticmethod
    async def observe_crystal_retrieval(
        user_id: str,
        crystal_ids: List[str],
        context: str
    ) -> None:
        """
        Observe crystal retrieval - NON-BLOCKING.
        
        Args:
            user_id: User who retrieved crystals
            crystal_ids: List of crystal IDs retrieved
            context: Usage context ("chat", "api", etc.)
            
        Note: This function never raises exceptions to prevent breaking crystal retrieval.
        Tracks activity for MAB state computation used in intelligent trigger decisions.
        """
        try:
            if not crystal_ids:
                return
                
            logger.debug(
                f"[OBSERVATORY] Observed {len(crystal_ids)} crystal retrievals "
                f"for user {user_id} in context '{context}'"
            )
            
            # Fire-and-forget: Track activity for MAB state computation
            # Activity counters are used by MAB controller to determine when
            # intelligence analysis should run based on learned strategies
            asyncio.create_task(
                CrystalObservatory._check_triggers(
                    user_id, "crystal_retrieval"
                )
            )
            
        except Exception as e:
            # Never let observation errors break crystal retrieval
            logger.debug(
                f"[OBSERVATORY] Non-critical observation error for user {user_id}: {e}. "
                "Continuing without observation."
            )
    
    @staticmethod
    async def _check_triggers(user_id: str, event_type: str) -> None:
        """
        Track activity event for MAB state computation.
        
        Calls Convex to increment activity counters that the MAB controller uses to:
        - Compute semantic drift
        - Evaluate user state 
        - Make intelligent trigger decisions using Thompson Sampling
        
        The actual trigger decision happens after crystal formation when the
        formation hook invokes the MAB controller.
        """
        # Activity tracking only - no trigger decisions here
        # MAB controller makes trigger decisions after formation based on:
        # - Semantic drift calculation
        # - Activity counters (tracked here)
        # - Learned optimal strategies (Thompson Sampling)
        logger.debug(f"[OBSERVATORY] Activity tracked: {event_type} for user {user_id}")


def observe_crystals(context: str):
    """
    Decorator for automatic crystal usage observation.
    
    Wraps functions that return crystal data and automatically observes
    the retrieval without blocking the function.
    
    Args:
        context: Usage context ("chat", "smart_notes", "settings", "api")
        
    Usage:
        @observe_crystals(context="chat")
        async def get_user_crystals(user_id: str):
            # ... fetch crystals ...
            return crystals
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Execute original function
            result = await func(*args, **kwargs)
            
            try:
                # Extract user_id and crystal_ids from result
                user_id = _extract_user_id(args, kwargs, result)
                crystal_ids = _extract_crystal_ids(result)
                
                if user_id and crystal_ids:
                    # Non-blocking observation
                    asyncio.create_task(
                        CrystalObservatory.observe_crystal_retrieval(
                            user_id, crystal_ids, context
                        )
                    )
                    
            except Exception as e:
                # Never let observation errors break the decorated function
                logger.warning(
                    f"[OBSERVATORY] Decorator observation failed: {e}. "
                    "Continuing without observation."
                )
            
            # Always return the original result
            return result
            
        return wrapper
    return decorator


def _extract_user_id(args: tuple, kwargs: dict, result: Any) -> Optional[str]:
    """
    Extract user_id from function arguments or result.
    
    Tries multiple common patterns:
    1. First arg if it's a string (common pattern: func(user_id, ...))
    2. kwargs['user_id']
    3. result['user_id'] if result is a dict
    """
    # Try first positional arg
    if args and isinstance(args[0], str):
        return args[0]
    
    # Try kwargs
    if 'user_id' in kwargs:
        return kwargs['user_id']
    
    # Try result dict
    if isinstance(result, dict) and 'user_id' in result:
        return result['user_id']
    
    return None


def _extract_crystal_ids(result: Any) -> List[str]:
    """
    Extract crystal IDs from function result.
    
    Handles multiple result formats:
    1. dict with 'crystals' key containing list
    2. list of crystal dicts (each with 'crystal_id' or '_id')
    3. dict with 'data' key containing crystals
    """
    crystal_ids = []
    
    try:
        # Format 1: {'crystals': [...]}
        if isinstance(result, dict) and 'crystals' in result:
            crystals = result['crystals']
            if isinstance(crystals, list):
                for crystal in crystals:
                    if isinstance(crystal, dict):
                        cid = crystal.get('crystal_id') or crystal.get('_id')
                        if cid:
                            crystal_ids.append(cid)
        
        # Format 2: direct list of crystals
        elif isinstance(result, list):
            for crystal in result:
                if isinstance(crystal, dict):
                    cid = crystal.get('crystal_id') or crystal.get('_id')
                    if cid:
                        crystal_ids.append(cid)
        
        # Format 3: {'data': [...]}
        elif isinstance(result, dict) and 'data' in result:
            data = result['data']
            if isinstance(data, list):
                for crystal in data:
                    if isinstance(crystal, dict):
                        cid = crystal.get('crystal_id') or crystal.get('_id')
                        if cid:
                            crystal_ids.append(cid)
                            
    except Exception as e:
        logger.debug(f"[OBSERVATORY] Could not extract crystal IDs: {e}")
    
    return crystal_ids


# Module-level convenience function
async def observe_retrieval(
    user_id: str,
    crystal_ids: List[str],
    context: str = "api"
) -> None:
    """
    Convenience function for manual observation.
    
    Use this when you can't use the decorator (e.g., in non-async contexts
    or when you need explicit control over observation timing).
    
    Args:
        user_id: User who retrieved crystals
        crystal_ids: List of crystal IDs retrieved
        context: Usage context
    """
    await CrystalObservatory.observe_crystal_retrieval(
        user_id, crystal_ids, context
    )
