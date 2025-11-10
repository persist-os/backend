"""
Minimal EntityProcessor implementation for compatibility.

This is a minimal implementation to maintain compatibility with existing
stardust lifecycle management while the unified intelligence system is
being fully integrated.
"""

import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)


class EntityProcessor:
    """
    Minimal entity processor for compatibility.
    
    This is a placeholder implementation that will be replaced by the
    unified intelligence system in the future.
    """
    
    def __init__(self, entity_type: str):
        self.entity_type = entity_type
        logger.info(f"[ENTITY_PROCESSOR] Initialized for entity type: {entity_type}")
    
    async def process_entities(self, entities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Minimal entity processing.
        
        Args:
            entities: List of entity dictionaries
            
        Returns:
            Processed entities (currently just returns as-is)
        """
        logger.info(f"[ENTITY_PROCESSOR] Processing {len(entities)} {self.entity_type} entities")
        # For now, just return the entities as-is
        return entities
