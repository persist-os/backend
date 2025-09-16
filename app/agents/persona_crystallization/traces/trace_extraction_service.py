"""
Trace Extraction Service for Persona Crystallization System.

This service handles the extraction of psychological traces from conversation data
using LLM analysis to identify patterns, preferences, behaviors, and persona insights.
Refactored to follow established codebase patterns and modular design principles.

# Service is modular with separation of concerns: prompt building, LLM interaction,
# trace parsing, and validation are handled in separate methods.
"""

import uuid
import time
import asyncio
import logging
from typing import List, Dict, Any, Optional

from app.models.persona_crystallization import (
    PersonaTrace, TraceMetadata, TraceType
)
from app.agents.chat_engine.agent_factory import create_agent
from app.agents.persona_crystallization.traces.psychological_analysis import (
    calculate_confidence_score, detect_linguistic_markers,
    calculate_temporal_weight, calculate_preference_strength
)
from app.utility import (
    standardize_timestamp, validate_trace_data, validate_trace_for_convex,
    parse_llm_response, validate_llm_response_size,
    filter_user_messages, validate_and_truncate_conversation,
    ResourceMonitor, load_prompts
)


class TraceExtractionService:
    """
    Service for extracting psychological traces from conversation data.
    
    Follows established service patterns with clean initialization,
    modular processing, and comprehensive error handling.
    """
    
    def __init__(self):
        """Initialize trace extraction service with dependencies and configuration."""
        self.logger = logging.getLogger(f"{__name__}.TraceExtractionService")
        
        # Processing configuration
        self.min_message_length = 10
        self.batch_size = 5
        self.max_llm_response_size_kb = 100
        
        # Resource limits
        self.max_conversation_messages = 1000
        self.max_conversation_size_mb = 10
        self.max_message_size_kb = 50
        self.max_batch_processing_time = 60
        self.max_total_processing_time = 300
        self.memory_limit_mb = 350
        
        self.logger.info(f"TraceExtractionService initialized with batch_size={self.batch_size}, "
                        f"memory_limit={self.memory_limit_mb}MB")
    
    async def extract_traces_from_conversation(
        self, 
        conversation_data: Dict[str, Any], 
        user_id: str,
        session_id: Optional[str] = None,
        store_to_convex: bool = True
    ) -> Dict[str, Any]:
        """
        Extract psychological traces from conversation data using LLM analysis.
        
        Args:
            conversation_data: Dictionary containing conversation messages and metadata
            user_id: User identifier for authorization and trace ownership
            session_id: Optional session identifier for agent context
            store_to_convex: Whether to automatically store traces to Convex after extraction
            
        Returns:
            Dictionary containing extracted traces and processing results
        """
        result = {
            "success": False,
            "traces": [],
            "traces_count": 0,
            "conversation_id": None,
            "storage_result": None,
            "errors": []
        }
        
        try:
            # Initialize resource monitoring
            resource_monitor = ResourceMonitor(
                memory_limit_mb=self.memory_limit_mb,
                max_processing_time=self.max_total_processing_time,
                max_batch_time=self.max_batch_processing_time
            )
            
            self.logger.info(f"Starting trace extraction for user {user_id}")
            
            # Validate and prepare conversation data
            validation_result = validate_and_truncate_conversation(
                conversation_data,
                self.max_conversation_messages,
                self.max_conversation_size_mb,
                self.max_message_size_kb
            )
            
            if not validation_result["valid"]:
                result["errors"].extend(validation_result["warnings"])
                return result
            
            conversation_data = validation_result["conversation_data"]
            if validation_result["warnings"]:
                result["errors"].extend([f"Warning: {w}" for w in validation_result["warnings"]])
            
            # Check initial resource limits
            memory_error = resource_monitor.check_memory_limit("initial validation")
            if memory_error:
                result["errors"].append(memory_error)
                return result
            
            # Extract and filter user messages
            messages = conversation_data.get('messages', [])
            user_messages = filter_user_messages(messages, self.min_message_length)
            
            if not user_messages:
                result["errors"].append("No user messages found for analysis")
                return result
            
            # Generate conversation ID
            conversation_id = conversation_data.get('conversation_id', 
                                                  f"conv_{int(standardize_timestamp(time.time()))}")
            result["conversation_id"] = conversation_id
            
            self.logger.info(f"Processing {len(user_messages)} user messages in {conversation_id}")
            
            # Process messages in batches
            all_traces = await self._process_messages_in_batches(
                user_messages=user_messages,
                full_messages=messages,
                conversation_id=conversation_id,
                user_id=user_id,
                session_id=session_id,
                resource_monitor=resource_monitor
            )
            
            # Update result with extracted traces
            result["traces"] = all_traces
            result["traces_count"] = len(all_traces)
            
            # Store to Convex if requested
            if store_to_convex and all_traces:
                storage_result = await self._store_traces_to_convex(
                    user_id=user_id,
                    conversation_id=conversation_id,
                    traces=all_traces
                )
                result["storage_result"] = storage_result
                
                if not storage_result.get("success", False):
                    result["errors"].append(f"Storage failed: {storage_result.get('error', 'Unknown error')}")
            
            # Add performance metrics
            result["performance_metrics"] = resource_monitor.get_performance_metrics()
            result["success"] = len(all_traces) > 0 or len(result["errors"]) == 0
            
            self.logger.info(f"Extraction completed: {len(all_traces)} traces extracted")
            return result
            
        except Exception as e:
            error_msg = f"Critical error in trace extraction: {str(e)}"
            self.logger.error(error_msg, exc_info=True)
            result["errors"].append(error_msg)
            return result
    
    async def _process_messages_in_batches(
        self,
        user_messages: List[Dict[str, Any]],
        full_messages: List[Dict[str, Any]],
        conversation_id: str,
        user_id: str,
        session_id: Optional[str],
        resource_monitor: ResourceMonitor
    ) -> List[PersonaTrace]:
        """Process user messages in batches for efficiency and resource management."""
        all_traces = []
        batch_count = (len(user_messages) + self.batch_size - 1) // self.batch_size
        
        for i in range(0, len(user_messages), self.batch_size):
            try:
                # Check resource limits before processing batch
                memory_error = resource_monitor.check_memory_limit(f"batch {i//self.batch_size + 1}")
                if memory_error:
                    self.logger.warning(memory_error)
                    break
                
                time_error = resource_monitor.check_time_limit(f"batch {i//self.batch_size + 1}")
                if time_error:
                    self.logger.warning(time_error)
                    break
                
                batch_start_time = time.time()
                batch_number = i // self.batch_size + 1
                batch = user_messages[i:i + self.batch_size]
                
                self.logger.debug(f"Processing batch {batch_number}/{batch_count} ({len(batch)} messages)")
                
                # Extract traces from batch with timeout
                batch_traces = await asyncio.wait_for(
                    self._extract_traces_from_batch(
                        batch=batch,
                        conversation_id=conversation_id,
                        user_id=user_id,
                        session_id=session_id,
                        full_messages=full_messages
                    ),
                    timeout=self.max_batch_processing_time
                )
                
                all_traces.extend(batch_traces)
                
                # Log batch performance and manage resources
                resource_monitor.log_batch_performance(batch_number, len(batch), batch_start_time)
                resource_monitor.force_garbage_collection_if_needed()
                
                # Adaptive delay between batches
                if i + self.batch_size < len(user_messages):
                    batch_elapsed = time.time() - batch_start_time
                    delay = resource_monitor.calculate_adaptive_delay(batch_elapsed)
                    await asyncio.sleep(delay)
                    
            except asyncio.TimeoutError:
                self.logger.warning(f"Batch {i//self.batch_size + 1} processing timeout")
                continue
            except Exception as e:
                self.logger.error(f"Error processing batch {i//self.batch_size + 1}: {str(e)}")
                continue
        
        return all_traces
    
    def _build_extraction_prompt(self, batch: List[Dict[str, Any]], full_messages: List[Dict[str, Any]]) -> str:
        """
        Build a prompt for trace extraction from conversation messages.
        
        Args:
            batch: Batch of user messages to analyze
            full_messages: Full conversation context
            
        Returns:
            Formatted prompt string for LLM analysis
        """
        try:
            # Optimized for minimum token usage and maximum LLM comprehension
            # Load the trace extraction prompts (description and instructions)
            prompts = load_prompts("trace_extraction")
            
            # Format conversation for analysis
            conversation_text = self._format_conversation_for_analysis(full_messages)
            
            # Format user messages to focus on
            user_messages_text = self._format_user_messages(batch)
            
            # Build the complete prompt
            prompt = f"""{prompts['instructions']}

        ## CONVERSATION CONTEXT
        {conversation_text}
        
        ## USER MESSAGES TO ANALYZE
        Focus your trace extraction on these specific user messages:
        
        {user_messages_text}
        
        ## TASK
        Extract 3-5 high-quality psychological traces from the user messages above. Use the conversation context to understand the setting, but focus your trace extraction specifically on authentic user expression. Remember to ignore AI responses unless the user directly agrees or disagrees with them.
        
        Return your analysis in the specified JSON format."""

            return prompt
            
        except Exception as e:
            self.logger.error(f"Error building extraction prompt: {str(e)}")
            # Fallback to a basic prompt if file loading fails
            return self._create_fallback_prompt(batch, full_messages)

    def _format_conversation_for_analysis(self, messages: List[Dict[str, Any]]) -> str:
        """Format the full conversation for context."""
        formatted_messages = []
        
        for i, msg in enumerate(messages):
            role = msg.get('role', 'unknown')
            content = msg.get('content', '').strip()
            timestamp = standardize_timestamp(msg.get('timestamp', 0))
            
            if content:
                role_label = "USER" if role == "user" else "ASSISTANT"
                formatted_messages.append(f"[{timestamp}] {role_label}: {content}")
        
        return "\n".join(formatted_messages)

    def _format_user_messages(self, batch: List[Dict[str, Any]]) -> str:
        """Format the specific user messages to be analyzed."""
        formatted_messages = []
        
        for i, msg in enumerate(batch):
            content = msg.get('content', '').strip()
            timestamp = standardize_timestamp(msg.get('timestamp', 0))
            
            if content:
                formatted_messages.append(f"Message {i+1} [{timestamp}]: {content}")
        
        return "\n".join(formatted_messages)

    def _create_fallback_prompt(self, batch: List[Dict[str, Any]], full_messages: List[Dict[str, Any]]) -> str:
        """Create a fallback prompt if the main prompt template fails to load."""
        # Fallback prompt aligned with current schema requirements
        
        user_messages_text = self._format_user_messages(batch)
        
        return f"""Extract psychological traces from the following user messages. Focus on authentic user expression that reveals:

- Preferences and patterns
- Behaviors and habits  
- Goals and constraints
- Values and communication style
- Temporal preferences and emotional patterns

USER MESSAGES TO ANALYZE:
{user_messages_text}

Return 3-5 traces in JSON format with fields:
- trace_type (preference|behavior|goal|constraint|pattern|value|workflow|communication_style|temporal_preference|emotional_pattern)
- verbatim_quote (exact user words)
- extracted_insight (natural observation about the user)
- confidence (0.7-1.0)
- context (conversation summary)
- temporal_weight (0.0-1.0)
- preference_strength (0.0-1.0)
- linguistic_markers (array of strings)

JSON format:
{{
  "traces": [
    {{
      "trace_type": "pattern",
      "verbatim_quote": "exact user words",
      "extracted_insight": "natural observation",
      "confidence": 0.9,
      "context": "conversation summary",
      "temporal_weight": 0.8,
      "preference_strength": 0.9,
      "linguistic_markers": ["marker1", "marker2"]
    }}
  ]
}}"""
    
    async def _extract_traces_from_batch(
        self,
        batch: List[Dict[str, Any]],
        conversation_id: str,
        user_id: str,
        session_id: Optional[str],
        full_messages: List[Dict[str, Any]]
    ) -> List[PersonaTrace]:
        """Extract traces from a batch of messages using LLM analysis."""
        # Notepad content and agent prompt loading handled by agent factory
        # Agent prompts are robust and properly configured for trace extraction
        try:
            # Create agent for trace extraction
            agent = create_agent(
                user_id=user_id,
                session_id=session_id or f"trace_extraction_{hash(str(batch))}",
                notepad_context=None,
                agent_type="trace_extraction"
            )
            
            # Build extraction prompt
            prompt = self._build_extraction_prompt(batch, full_messages)
            
            # Generate LLM response
            response = agent.run(input=prompt, stream=False, add_to_memory=False)
            response_content = response.get_content_as_string() if response else ""
            
            # Validate and potentially truncate response
            validated_response = validate_llm_response_size(response_content, self.max_llm_response_size_kb)
            
            # Parse LLM response
            llm_result = parse_llm_response(validated_response)
            
            # Create PersonaTrace objects
            traces = self._create_trace_objects(
                llm_result=llm_result,
                batch=batch,
                conversation_id=conversation_id,
                user_id=user_id
            )
            
            self.logger.debug(f"Created {len(traces)} traces from batch")
            return traces
            
        except Exception as e:
            self.logger.error(f"Error processing batch: {str(e)}")
            return []
    
    def _create_trace_objects(
        self,
        llm_result,
        batch: List[Dict[str, Any]],
        conversation_id: str,
        user_id: str
    ) -> List[PersonaTrace]:
        """Convert parsed LLM data into PersonaTrace objects."""
        traces = []
        
        for i, trace_data in enumerate(llm_result.parsed_traces):
            try:
                # Validate trace data
                validation_errors = validate_trace_data(trace_data)
                if validation_errors:
                    self.logger.warning(f"Validation errors for trace {i}: {validation_errors}")
                    continue
                
                # Generate unique trace ID
                trace_id = self._generate_trace_id(user_id, conversation_id)
                
                # Find source message timestamp
                message_timestamp = standardize_timestamp(time.time())
                for message in batch:
                    if trace_data['verbatim_quote'] in message.get('content', ''):
                        raw_timestamp = message.get('timestamp', time.time())
                        message_timestamp = standardize_timestamp(raw_timestamp)
                        break
                
                # Enhance scores using utility functions
                enhanced_confidence = calculate_confidence_score(
                    verbatim_quote=trace_data['verbatim_quote'],
                    base_confidence=trace_data['confidence'],
                    linguistic_markers=trace_data.get('linguistic_markers', [])
                )
                
                enhanced_temporal_weight = calculate_temporal_weight(
                    trace_type=trace_data['trace_type'],
                    base_weight=trace_data['temporal_weight'],
                    context=trace_data['context']
                )
                
                enhanced_preference_strength = calculate_preference_strength(
                    verbatim_quote=trace_data['verbatim_quote'],
                    base_strength=trace_data['preference_strength']
                )
                
                # Create metadata with float for context_length (Convex requirement)
                metadata = TraceMetadata(
                    conversation_id=conversation_id,
                    message_timestamp=message_timestamp,
                    extraction_timestamp=standardize_timestamp(time.time()),
                    linguistic_markers=detect_linguistic_markers(trace_data['verbatim_quote']),
                    context_length=float(len(trace_data['context'])),
                    user_id=user_id
                )
                
                # Calculate enhanced fields for new schema
                behavioral_consistency = self._calculate_behavioral_consistency(trace_data, enhanced_confidence)
                contextual_relevance = self._calculate_contextual_relevance(trace_data, batch)
                crystallization_priority = self._calculate_crystallization_priority(trace_data, enhanced_confidence)
                emotional_valence = self._calculate_emotional_valence(trace_data['verbatim_quote'])
                quality_score = self._calculate_quality_score(trace_data, enhanced_confidence, enhanced_temporal_weight)
                semantic_tags = self._generate_semantic_tags(trace_data)
                source_message_index = self._find_source_message_index(trace_data['verbatim_quote'], batch)
                
                # Create PersonaTrace object with all required fields
                trace = PersonaTrace(
                    trace_id=trace_id,
                    user_id=user_id,
                    conversation_id=conversation_id,
                    trace_type=TraceType(trace_data['trace_type']),
                    verbatim_quote=trace_data['verbatim_quote'],
                    extracted_insight=trace_data['extracted_insight'],
                    confidence=enhanced_confidence,
                    context=trace_data['context'],
                    temporal_weight=enhanced_temporal_weight,
                    preference_strength=enhanced_preference_strength,
                    metadata=metadata,
                    # Enhanced fields
                    behavioral_consistency=behavioral_consistency,
                    contextual_relevance=contextual_relevance,
                    crystallization_priority=crystallization_priority,
                    emotional_valence=emotional_valence,
                    last_accessed=standardize_timestamp(time.time()),  # Set to current time
                    quality_score=quality_score,
                    semantic_tags=semantic_tags,
                    source_message_index=source_message_index,
                    processing_version="v1.2.0"
                )
                
                traces.append(trace)
                self.logger.debug(f"Created trace {trace_id} of type {trace_data['trace_type']}")
                
            except Exception as e:
                self.logger.error(f"Error creating trace {i}: {str(e)}")
                continue
        
        return traces
    
    def _generate_trace_id(self, user_id: str, conversation_id: str) -> str:
        """Generate a standardized, unique trace ID."""
        timestamp_sec = int(standardize_timestamp(time.time()))
        user_hash_int = abs(hash(user_id)) % (16**8)
        user_hash = f"{user_hash_int:08x}"
        unique_id = uuid.uuid4().hex[:8]
        
        return f"trace_{timestamp_sec}_{user_hash}_{unique_id}"
    
    async def _store_traces_to_convex(
        self,
        user_id: str,
        conversation_id: str,
        traces: List[PersonaTrace]
    ) -> Dict[str, Any]:
        """Store extracted traces to Convex with validation."""
        try:
            # Validate traces before storage
            validated_traces = []
            for trace in traces:
                if validate_trace_for_convex(trace):
                    validated_traces.append(trace)
                else:
                    self.logger.warning(f"Skipping invalid trace {trace.trace_id}")
            
            if not validated_traces:
                return {"success": False, "error": "No valid traces to store after validation"}
            
            # Note: Storage handled by internal Convex mutations, not HTTP calls
            self.logger.info(f"Extracted {len(validated_traces)} traces successfully - storage handled by internal mutations")
            
            return {
                "success": True,
                "tracesStored": len(validated_traces),
                "message": "Traces extracted successfully - storage handled by internal mutations",
                "errors": []
            }
            
        except Exception as e:
            error_msg = f"Error storing traces to Convex: {str(e)}"
            self.logger.error(error_msg, exc_info=True)
            return {"success": False, "error": error_msg}
    
    def _calculate_behavioral_consistency(self, trace_data: Dict[str, Any], confidence: float) -> Optional[float]:
        """Calculate behavioral consistency score based on trace type and confidence."""
        try:
            # Behavioral traces get higher consistency scores for strong linguistic markers
            trace_type = trace_data.get('trace_type', '')
            linguistic_markers = trace_data.get('linguistic_markers', [])
            
            base_score = confidence * 0.8  # Start with confidence-based score
            
            # Boost for behavioral patterns with strong markers
            if trace_type in ['behavior', 'pattern', 'workflow']:
                if any(marker in ['always', 'never', 'consistently', 'regularly'] for marker in linguistic_markers):
                    base_score += 0.15
            
            # Boost for preference consistency
            if trace_type == 'preference' and 'prefer' in linguistic_markers:
                base_score += 0.1
                
            return min(base_score, 1.0)
            
        except Exception as e:
            self.logger.warning(f"Error calculating behavioral consistency: {str(e)}")
            return None
    
    def _calculate_contextual_relevance(self, trace_data: Dict[str, Any], batch: List[Dict[str, Any]]) -> Optional[float]:
        """Calculate how relevant this trace is within the conversation context."""
        try:
            quote = trace_data.get('verbatim_quote', '').lower()
            context = trace_data.get('context', '').lower()
            
            # Base relevance from context length and quote presence
            base_score = 0.6
            
            # Boost if quote appears in multiple messages (recurring theme)
            quote_appearances = sum(1 for msg in batch if quote in msg.get('content', '').lower())
            if quote_appearances > 1:
                base_score += 0.2
            
            # Boost for detailed context
            if len(context) > 100:
                base_score += 0.1
            
            # Boost for emotional or personal language
            personal_markers = ['i feel', 'i think', 'my', 'personally', 'for me']
            if any(marker in quote for marker in personal_markers):
                base_score += 0.15
                
            return min(base_score, 1.0)
            
        except Exception as e:
            self.logger.warning(f"Error calculating contextual relevance: {str(e)}")
            return None
    
    def _calculate_crystallization_priority(self, trace_data: Dict[str, Any], confidence: float) -> Optional[float]:
        """Calculate priority for crystallization processing."""
        try:
            trace_type = trace_data.get('trace_type', '')
            preference_strength = trace_data.get('preference_strength', 0)
            
            # Higher priority for strong preferences and core personality traits
            base_score = (confidence + preference_strength) / 2
            
            # Boost priority for fundamental trace types
            high_priority_types = ['value', 'goal', 'constraint', 'pattern']
            if trace_type in high_priority_types:
                base_score += 0.15
            
            # Boost for emotional content
            emotional_markers = ['love', 'hate', 'passionate', 'frustrated', 'excited']
            quote = trace_data.get('verbatim_quote', '').lower()
            if any(marker in quote for marker in emotional_markers):
                base_score += 0.1
                
            return min(base_score, 1.0)
            
        except Exception as e:
            self.logger.warning(f"Error calculating crystallization priority: {str(e)}")
            return None
    
    def _calculate_emotional_valence(self, verbatim_quote: str) -> Optional[float]:
        """Calculate emotional valence (-1 to 1) of the verbatim quote."""
        try:
            quote_lower = verbatim_quote.lower()
            
            # Positive emotional markers
            positive_markers = [
                'love', 'enjoy', 'excited', 'happy', 'great', 'amazing', 'wonderful',
                'passionate', 'thrilled', 'delighted', 'fantastic', 'brilliant'
            ]
            
            # Negative emotional markers  
            negative_markers = [
                'hate', 'frustrated', 'annoyed', 'terrible', 'awful', 'horrible',
                'disappointed', 'angry', 'sad', 'worried', 'stressed', 'anxious'
            ]
            
            positive_count = sum(1 for marker in positive_markers if marker in quote_lower)
            negative_count = sum(1 for marker in negative_markers if marker in quote_lower)
            
            if positive_count == 0 and negative_count == 0:
                return 0.0  # Neutral
            
            # Calculate valence (-1 to 1)
            total_emotional = positive_count + negative_count
            if total_emotional == 0:
                return 0.0
                
            valence = (positive_count - negative_count) / total_emotional
            
            # Scale to reasonable range
            return max(-1.0, min(1.0, valence))
            
        except Exception as e:
            self.logger.warning(f"Error calculating emotional valence: {str(e)}")
            return None
    
    def _calculate_quality_score(self, trace_data: Dict[str, Any], confidence: float, temporal_weight: float) -> Optional[float]:
        """Calculate overall quality score for the trace."""
        try:
            # Base quality from confidence and temporal weight
            base_score = (confidence + temporal_weight) / 2
            
            # Quality factors
            quote = trace_data.get('verbatim_quote', '')
            insight = trace_data.get('extracted_insight', '')
            linguistic_markers = trace_data.get('linguistic_markers', [])
            
            # Boost for detailed insights
            if len(insight) > 50:
                base_score += 0.1
            
            # Boost for rich linguistic markers
            if len(linguistic_markers) >= 2:
                base_score += 0.1
            
            # Boost for substantial quotes (not too short, not too long)
            if 20 <= len(quote) <= 200:
                base_score += 0.1
            
            # Penalty for very short quotes
            if len(quote) < 10:
                base_score -= 0.2
                
            return max(0.0, min(base_score, 1.0))
            
        except Exception as e:
            self.logger.warning(f"Error calculating quality score: {str(e)}")
            return None
    
    def _generate_semantic_tags(self, trace_data: Dict[str, Any]) -> Optional[List[str]]:
        """Generate semantic tags for the trace."""
        try:
            tags = []
            trace_type = trace_data.get('trace_type', '')
            quote = trace_data.get('verbatim_quote', '').lower()
            insight = trace_data.get('extracted_insight', '').lower()
            
            # Add trace type as primary tag
            tags.append(trace_type)
            
            # Domain-specific tags based on content
            if any(word in quote or word in insight for word in ['work', 'job', 'career', 'professional']):
                tags.append('work_related')
            
            if any(word in quote or word in insight for word in ['morning', 'evening', 'night', 'early', 'late']):
                tags.append('temporal_pattern')
            
            if any(word in quote or word in insight for word in ['creative', 'art', 'design', 'music', 'writing']):
                tags.append('creativity')
            
            if any(word in quote or word in insight for word in ['people', 'social', 'team', 'together', 'alone']):
                tags.append('social_pattern')
            
            if any(word in quote or word in insight for word in ['organize', 'plan', 'structure', 'system', 'process']):
                tags.append('organization')
            
            # Emotional tags
            if any(word in quote for word in ['love', 'passionate', 'excited', 'enjoy']):
                tags.append('positive_emotion')
            
            if any(word in quote for word in ['hate', 'frustrated', 'annoyed', 'dislike']):
                tags.append('negative_emotion')
            
            return tags[:5] if tags else None  # Limit to 5 tags
            
        except Exception as e:
            self.logger.warning(f"Error generating semantic tags: {str(e)}")
            return None
    
    def _find_source_message_index(self, verbatim_quote: str, batch: List[Dict[str, Any]]) -> Optional[float]:
        """Find the index of the message that contains the verbatim quote."""
        try:
            for i, message in enumerate(batch):
                if verbatim_quote in message.get('content', ''):
                    return float(i)
            return None
        except Exception as e:
            self.logger.warning(f"Error finding source message index: {str(e)}")
            return None
