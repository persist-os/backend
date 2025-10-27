"""
Custom Intelligence Handler Example - Advanced Python Patterns

Demonstrates how to extend the intelligence system using decorators,
descriptors, and other advanced Python patterns.
"""

import logging
import asyncio
from typing import Dict, List, Any

from app.agents.unified_intelligence.intelligence_extensions import (
    intelligence_handler,
    storage_handler,
    performance_monitor,
    retry_with_backoff,
    IntelligenceHandler,
    StorageHandler,
    CachedProperty,
    IntelligenceProcessingContext
)

logger = logging.getLogger(__name__)


# =========================================================================
# 🌟 CUSTOM ENTITY HANDLER WITH ADVANCED PATTERNS
# =========================================================================

@intelligence_handler("custom_insight")
class CustomInsightHandler(IntelligenceHandler):
    """Custom handler for insight entities using advanced patterns."""
    
    def __init__(self):
        # Use descriptor for validated fields
        self._confidence_threshold = 0.7
        self._max_insights = 10
    
    @property
    def confidence_threshold(self) -> float:
        return self._confidence_threshold
    
    @confidence_threshold.setter
    def confidence_threshold(self, value: float):
        if not 0.0 <= value <= 1.0:
            raise ValueError("Confidence threshold must be between 0.0 and 1.0")
        self._confidence_threshold = value
    
    @CachedProperty
    def processing_config(self) -> Dict[str, Any]:
        """Cached property for processing configuration."""
        return {
            "model": "gemini-2.0-flash",
            "temperature": 0.3,
            "max_tokens": 2000,
            "confidence_threshold": self.confidence_threshold
        }
    
    @performance_monitor
    @retry_with_backoff(max_retries=3, base_delay=0.5)
    async def process(self, user_id: str, content: str, **kwargs) -> List[Dict[str, Any]]:
        """
        Process content to extract custom insights.
        
        Uses advanced patterns:
        - Performance monitoring decorator
        - Retry with exponential backoff
        - Cached configuration
        - Validated parameters
        """
        logger.info(f"[CUSTOM_INSIGHT] Processing content for user {user_id}")
        
        # Simulate AI processing with retry logic
        insights = await self._extract_insights(content, **kwargs)
        
        # Filter by confidence threshold
        filtered_insights = [
            insight for insight in insights 
            if insight.get("confidence", 0) >= self.confidence_threshold
        ]
        
        # Limit number of insights
        filtered_insights = filtered_insights[:self._max_insights]
        
        logger.info(f"[CUSTOM_INSIGHT] Extracted {len(filtered_insights)} insights")
        return filtered_insights
    
    async def _extract_insights(self, content: str, **kwargs) -> List[Dict[str, Any]]:
        """Extract insights from content (simulated)."""
        # This would normally call an AI service
        await asyncio.sleep(0.1)  # Simulate processing time
        
        # Simulate AI response
        return [
            {
                "title": "Key Insight 1",
                "description": "This is a simulated insight",
                "confidence": 0.85,
                "category": "pattern_recognition",
                "metadata": {
                    "source": "custom_handler",
                    "processing_time": 0.1
                }
            },
            {
                "title": "Key Insight 2", 
                "description": "Another simulated insight",
                "confidence": 0.65,
                "category": "behavioral_analysis",
                "metadata": {
                    "source": "custom_handler",
                    "processing_time": 0.1
                }
            }
        ]


@storage_handler("custom_insight")
class CustomInsightStorageHandler(StorageHandler):
    """Custom storage handler for insight entities."""
    
    @performance_monitor
    async def store(self, user_id: str, entities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Store custom insight entities.
        
        Uses performance monitoring decorator.
        """
        logger.info(f"[CUSTOM_STORAGE] Storing {len(entities)} insights for user {user_id}")
        
        stored_entities = []
        for entity in entities:
            # Simulate storage operation
            await asyncio.sleep(0.05)  # Simulate storage time
            
            # Create stored entity with ID
            stored_entity = {
                **entity,
                "id": f"insight_{len(stored_entities) + 1}",
                "user_id": user_id,
                "stored_at": asyncio.get_event_loop().time()
            }
            stored_entities.append(stored_entity)
        
        logger.info(f"[CUSTOM_STORAGE] Successfully stored {len(stored_entities)} insights")
        return stored_entities


# =========================================================================
# 🌟 USAGE EXAMPLES
# =========================================================================

async def example_usage():
    """Example of using the advanced patterns."""
    
    user_id = "example_user"
    content = "This is example content for processing"
    
    # Example 1: Using context manager
    async with IntelligenceProcessingContext(user_id, ["custom_insight"]) as context:
        results = await context.process_content(content)
        print(f"Context results: {results}")
    
    # Example 2: Direct handler usage
    handler = CustomInsightHandler()
    handler.confidence_threshold = 0.8  # Uses descriptor validation
    
    insights = await handler.process(user_id, content)
    print(f"Handler results: {insights}")
    
    # Example 3: Storage handler usage
    storage_handler = CustomInsightStorageHandler()
    stored = await storage_handler.store(user_id, insights)
    print(f"Stored entities: {stored}")


# =========================================================================
# 🌟 PLUGIN EXAMPLE
# =========================================================================

from app.agents.unified_intelligence.intelligence_extensions import IntelligencePlugin, plugin_manager

class SentimentAnalysisPlugin(IntelligencePlugin):
    """Plugin for sentiment analysis."""
    
    def get_name(self) -> str:
        return "sentiment_analysis"
    
    def get_version(self) -> str:
        return "1.0.0"
    
    async def initialize(self) -> None:
        """Initialize the plugin."""
        logger.info("[SENTIMENT_PLUGIN] Initializing sentiment analysis plugin")
    
    async def process(self, user_id: str, content: str, **kwargs) -> Dict[str, Any]:
        """Process content for sentiment analysis."""
        # Simulate sentiment analysis
        await asyncio.sleep(0.1)
        
        return {
            "sentiment": "positive",
            "confidence": 0.75,
            "emotions": ["joy", "excitement"],
            "metadata": {
                "plugin": self.get_name(),
                "version": self.get_version()
            }
        }


# Register the plugin
plugin_manager.register_plugin(SentimentAnalysisPlugin())


# =========================================================================
# 🌟 FACTORY USAGE EXAMPLE
# =========================================================================

from app.agents.unified_intelligence.intelligence_extensions import intelligence_factory

async def factory_example():
    """Example of using the factory pattern."""
    
    # Create handler using factory
    handler = intelligence_factory.create_handler("custom_insight", {})
    
    # Create storage handler using factory
    storage_handler = intelligence_factory.create_storage_handler("custom_insight")
    
    # Use them together
    user_id = "factory_user"
    content = "Factory example content"
    
    entities = await handler.process(user_id, content)
    stored = await storage_handler.store(user_id, entities)
    
    print(f"Factory example results: {stored}")


if __name__ == "__main__":
    # Run examples
    asyncio.run(example_usage())
    asyncio.run(factory_example())
