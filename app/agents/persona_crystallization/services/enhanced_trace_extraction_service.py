"""
Enhanced Trace Extraction Service for Persona Crystallization System.

This enhanced service builds upon the base TraceExtractionService to include
enhanced psychological analysis, improved storage capabilities, and comprehensive
validation using the enhanced utilities from Task 3A.
"""

import uuid
import time
import logging
from typing import List, Dict, Any, Optional

from app.models.persona_crystallization import PersonaTrace
from app.agents.persona_crystallization.services.trace_extraction_service import TraceExtractionService
from app.agents.persona_crystallization.storage.convex_enhanced_storage import (
    store_enhanced_trace, batch_store_enhanced_traces
)
from app.agents.persona_crystallization.utils.enhanced_validation_utils import (
    validate_enhanced_trace_data, validate_psychological_fields, validate_processing_context
)


class EnhancedTraceExtractionService(TraceExtractionService):
    """
    Enhanced service for extracting psychological traces with improved analysis and storage.
    
    Inherits from TraceExtractionService and adds:
    - Enhanced psychological analysis fields
    - Enhanced storage to Convex with additional metadata
    - Comprehensive validation using enhanced utilities
    - Improved processing context tracking
    """
    
    def __init__(self):
        """Initialize enhanced trace extraction service."""
        super().__init__()
        self.logger = logging.getLogger(f"{__name__}.EnhancedTraceExtractionService")
        
        # Enhanced processing configuration
        self.enable_enhanced_storage = True
        self.enable_psychological_validation = True
        self.enhancement_version = "1.0.0"
    
    async def extract_traces_from_conversation(
        self,
        conversation_data: Dict[str, Any],
        user_id: str,
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Enhanced trace extraction with improved psychological analysis and storage.
        
        Args:
            conversation_data: Conversation data including messages
            user_id: User identifier
            session_id: Optional session identifier
            
        Returns:
            Dictionary with extraction results and enhanced metadata
        """
        self.logger.info(f"Starting enhanced trace extraction for user {user_id}")
        
        # Call base extraction method
        base_result = await super().extract_traces_from_conversation(
            conversation_data, user_id, session_id
        )
        
        if not base_result.get("success", False):
            return base_result
        
        # Enhance traces with additional psychological analysis
        enhanced_traces = []
        traces = base_result.get("traces", [])
        
        for trace in traces:
            enhanced_trace = await self._enhance_trace_with_analysis(trace, user_id)
            enhanced_traces.append(enhanced_trace)
        
        # Store enhanced traces if enabled
        if self.enable_enhanced_storage and enhanced_traces:
            try:
                await self._store_enhanced_traces(enhanced_traces, user_id)
                self.logger.info(f"Successfully stored {len(enhanced_traces)} enhanced traces")
            except Exception as e:
                self.logger.warning(f"Enhanced storage failed but continuing: {str(e)}")
        
        # Update result with enhanced traces
        base_result["traces"] = enhanced_traces
        base_result["enhancement_metadata"] = {
            "enhanced_count": len(enhanced_traces),
            "enhancement_version": self.enhancement_version,
            "storage_enabled": self.enable_enhanced_storage,
            "processing_timestamp": time.time()
        }
        
        return base_result
    
    async def _enhance_trace_with_analysis(self, trace: PersonaTrace, user_id: str) -> PersonaTrace:
        """
        Enhance a trace with additional psychological analysis.
        
        Args:
            trace: Base trace to enhance
            user_id: User identifier for context
            
        Returns:
            Enhanced PersonaTrace with additional fields
        """
        try:
            # Add enhanced psychological markers
            enhanced_data = {
                "psychological_markers": {
                    "emotional_indicators": self._extract_emotional_indicators(trace),
                    "behavioral_patterns": self._extract_behavioral_patterns(trace),
                    "cognitive_style": self._extract_cognitive_style(trace)
                },
                "processing_metadata": {
                    "processing_timestamp": time.time(),
                    "analysis_version": self.enhancement_version,
                    "data_sources": ["conversation_analysis", "linguistic_patterns"]
                },
                "enhancement_confidence": self._calculate_enhancement_confidence(trace)
            }
            
            # Validate enhanced data
            if self.enable_psychological_validation:
                validation_result = validate_enhanced_trace_data(enhanced_data)
                if not validation_result.is_valid:
                    self.logger.warning(f"Enhanced validation failed: {validation_result.error_message}")
            
            # Create enhanced trace (for now, add as metadata)
            trace.metadata = trace.metadata or {}
            trace.metadata.update(enhanced_data)
            
            return trace
            
        except Exception as e:
            self.logger.warning(f"Failed to enhance trace: {str(e)}")
            return trace
    
    def _extract_emotional_indicators(self, trace: PersonaTrace) -> List[str]:
        """Extract emotional indicators from trace content."""
        # Simple emotional indicator extraction
        emotional_keywords = {
            "positive": ["happy", "excited", "love", "great", "amazing", "wonderful"],
            "negative": ["sad", "angry", "frustrated", "disappointed", "worried"],
            "neutral": ["think", "believe", "consider", "perhaps", "maybe"]
        }
        
        indicators = []
        content = trace.content.lower()
        
        for emotion, keywords in emotional_keywords.items():
            if any(keyword in content for keyword in keywords):
                indicators.append(emotion)
        
        return indicators
    
    def _extract_behavioral_patterns(self, trace: PersonaTrace) -> List[str]:
        """Extract behavioral patterns from trace content."""
        patterns = []
        content = trace.content.lower()
        
        # Simple pattern detection
        if any(word in content for word in ["always", "usually", "often"]):
            patterns.append("habitual_behavior")
        if any(word in content for word in ["prefer", "like", "enjoy"]):
            patterns.append("preference_expression")
        if "?" in trace.content:
            patterns.append("question_asking")
        
        return patterns
    
    def _extract_cognitive_style(self, trace: PersonaTrace) -> str:
        """Extract cognitive style indicators from trace content."""
        content = trace.content.lower()
        
        if any(word in content for word in ["analyze", "think", "consider", "evaluate"]):
            return "analytical"
        elif any(word in content for word in ["feel", "sense", "intuition"]):
            return "intuitive"
        elif any(word in content for word in ["practical", "useful", "efficient"]):
            return "pragmatic"
        else:
            return "balanced"
    
    def _calculate_enhancement_confidence(self, trace: PersonaTrace) -> float:
        """Calculate confidence score for enhancement quality."""
        # Simple confidence calculation based on content length and complexity
        content_length = len(trace.content)
        base_confidence = min(content_length / 100, 1.0)  # Normalize by length
        
        # Adjust based on trace confidence
        if hasattr(trace, 'confidence') and trace.confidence:
            return min((base_confidence + trace.confidence) / 2, 1.0)
        
        return base_confidence
    
    async def _store_enhanced_traces(self, traces: List[PersonaTrace], user_id: str) -> None:
        """
        Store enhanced traces using the enhanced storage system.
        
        Args:
            traces: List of enhanced traces to store
            user_id: User identifier for context
        """
        try:
            if len(traces) == 1:
                await store_enhanced_trace(traces[0])
            else:
                await batch_store_enhanced_traces(traces)
                
            self.logger.info(f"Successfully stored {len(traces)} enhanced traces for user {user_id}")
            
        except Exception as e:
            self.logger.error(f"Failed to store enhanced traces: {str(e)}")
            raise
