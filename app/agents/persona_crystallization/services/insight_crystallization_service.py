"""
Refactored Insight Crystallization Service for Persona Crystallization System.

This service handles the crystallization of psychological traces into stable insights
through pattern recognition, contradiction resolution, and temporal analysis.

All calculations are properly delegated to specialized utility modules for confidence,
temporal stability, pattern correlations, and other mathematical operations.
Schema alignment is maintained throughout all crystallization operations.
"""

import uuid
import time
import logging
from typing import List, Dict, Any, Optional

# Set up logger
logger = logging.getLogger(__name__)

from app.models.persona_crystallization import (
    CrystallizedInsight, PersonaTrace, EvolutionEvent, 
    CrystallizationResult
)
from app.agents.persona_crystallization.traces.psychological_analysis import (
    analyze_contradiction_patterns, calculate_pattern_similarity
)
from app.convex_toolkit.api.persona_crystallization_convex import (
    get_user_insights, get_user_traces
)

# Import extracted utilities
from app.agents.persona_crystallization.crystallization.crystallization_confidence_utils import (
    calculate_aggregated_confidence, validate_confidence_score, should_update_confidence
)
from app.agents.persona_crystallization.crystallization.crystallization_temporal_utils import (
    calculate_temporal_stability
)
from app.agents.persona_crystallization.crystallization.crystallization_pattern_utils import (
    find_pattern_correlations, calculate_cross_pattern_correlations
)
from app.agents.persona_crystallization.crystallization.crystallization_storage_utils import (
    store_insight_with_retry, update_insight_with_retry, 
    CrystallizationStorageError
)
from app.agents.persona_crystallization.crystallization.crystallization_context_utils import (
    CrystallizationContext, create_crystallization_context,
    handle_partial_failure, log_context_summary
)
from app.agents.persona_crystallization.crystallization.crystallization_insight_generation_utils import (
    generate_insight_text, create_insight_structure, validate_insight_content
)
from app.agents.persona_crystallization.crystallization.crystallization_validation_utils import (
    validate_crystallization_request, validate_trace_list,
    validate_insight_for_crystallization, log_validation_errors
)


class InsightCrystallizationService:
    """Refactored service for crystallizing psychological traces into stable insights"""
    
    def __init__(self):
        self.min_traces_for_insight = 2  # Allow single traces to become insights
        self.similarity_threshold = 0.4  # Lower threshold for better grouping
        self.contradiction_threshold = 0.6
        self.min_confidence_threshold = 0.3
        self.max_confidence_threshold = 0.95
        self.quality_update_threshold = 0.5
        self.max_evolution_history_size = 50
        self.max_supporting_traces = 100
        self.partial_failure_threshold = 0.7
        
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")

    async def crystallize_insights(
        self,
        user_id: str,
        trace_ids: Optional[List[str]] = None,
        min_confidence: float = 0.6
    ) -> CrystallizationResult:
        """
        Crystallize psychological traces into stable insights.
        
        Args:
            user_id: User identifier for authorization
            trace_ids: Optional list of specific trace IDs to process
            min_confidence: Minimum confidence threshold for processing
            
        Returns:
            CrystallizationResult containing new and updated insights
        """
        # Create operation context
        context = create_crystallization_context(user_id, "crystallization")
        
        try:
            self.logger.info(f"Starting crystallization for user {user_id} (operation: {context.operation_id})")
            
            # Validate input parameters
            is_valid, errors = validate_crystallization_request(user_id, trace_ids, min_confidence)
            if not is_valid:
                log_validation_errors(errors, "crystallization request")
                return CrystallizationResult()
            
            # Fetch and validate traces
            traces = await self._fetch_and_validate_traces(user_id, trace_ids, min_confidence)
            if not traces:
                self.logger.info(f"No valid traces found for crystallization for user {user_id}")
                return CrystallizationResult()
            
            self.logger.info(f"Processing {len(traces)} traces for user {user_id}")
            
            # Group traces and analyze contradictions
            trace_groups = self._group_similar_traces(traces)
            contradiction_analysis = analyze_contradiction_patterns([trace.dict() for trace in traces])
            
            # Process trace groups into insights
            new_insights, updated_insights, pattern_correlations = await self._process_trace_groups(
                user_id, trace_groups, traces, contradiction_analysis, context
            )
            
            # Calculate cross-pattern correlations
            all_insights = new_insights + updated_insights
            calculate_cross_pattern_correlations(all_insights, pattern_correlations)
            
            # Log context summary
            log_context_summary(context)
            
            return CrystallizationResult(
                new_insights=new_insights,
                updated_insights=updated_insights,
                processing_metadata=self._create_processing_metadata(
                    context, traces, trace_groups, new_insights, updated_insights
                )
            )
            
        except Exception as e:
            self.logger.error(f"Crystallization failed for user {user_id}: {str(e)}", exc_info=True)
            return CrystallizationResult(
                processing_metadata={
                    "error": str(e),
                    "operation_id": context.operation_id,
                    "processing_timestamp": time.time()
                }
            )

    async def get_user_insights(
        self,
        user_id: str,
        min_confidence: Optional[float] = None,
        limit: Optional[int] = None
    ) -> List[CrystallizedInsight]:
        """Get crystallized insights for a user with optional filtering"""
        try:
            self.logger.info(f"Fetching insights for user {user_id}")
            
            insights = await get_user_insights(user_id)
            
            # Apply confidence filter
            if min_confidence is not None:
                insights = [
                    insight for insight in insights 
                    if validate_confidence_score(insight.confidence, min_confidence)
                ]
            
            # Apply limit
            if limit is not None:
                insights = insights[:limit]
            
            self.logger.info(f"Returning {len(insights)} insights for user {user_id}")
            return insights
            
        except Exception as e:
            self.logger.error(f"Error fetching insights for user {user_id}: {str(e)}", exc_info=True)
            return []

    async def _fetch_and_validate_traces(
        self,
        user_id: str,
        trace_ids: Optional[List[str]],
        min_confidence: float
    ) -> List[PersonaTrace]:
        """Fetch traces and validate them for crystallization"""
        try:
            # Fetch traces from Convex
            traces_response = await get_user_traces(user_id, trace_ids)
            
            if not traces_response or not traces_response.get("success", False):
                logger.error(f"Failed to fetch traces or empty response: {traces_response}")
                return []
            
            # Extract traces data from Convex response
            logger.warning(f"⚠️ RAW RESPONSE: type = {type(traces_response)}")
            logger.warning(f"⚠️ RAW RESPONSE: keys = {list(traces_response.keys()) if isinstance(traces_response, dict) else 'not dict'}")
            
            traces_data = traces_response.get("data", {})
            logger.warning(f"⚠️ TRACES DATA: type = {type(traces_data)}")
            if isinstance(traces_data, dict):
                logger.warning(f"⚠️ TRACES DATA: keys = {list(traces_data.keys())}")
            elif isinstance(traces_data, list):
                logger.warning(f"⚠️ TRACES DATA: list length = {len(traces_data)}")
            
            # Try multiple ways to extract traces
            traces_list = []
            
            # First check if traces_data itself is the traces array
            if isinstance(traces_data, list):
                traces_list = traces_data
                logger.warning(f"⚠️ EXTRACTION: traces_data is directly a list = {len(traces_list)} items")
            elif isinstance(traces_data, dict):
                # Check for traces key in traces_data
                if "traces" in traces_data:
                    traces_list = traces_data["traces"]
                    logger.warning(f"⚠️ EXTRACTION: Found traces in traces_data['traces'] = {len(traces_list)} items")
                # Check all keys in traces_data to see what's available
                else:
                    logger.warning(f"⚠️ EXTRACTION: traces_data keys = {list(traces_data.keys())}")
                    # Try to find traces in any key that might contain them
                    for key, value in traces_data.items():
                        if isinstance(value, list) and len(value) > 0:
                            # Check if this looks like traces data
                            if isinstance(value[0], dict) and "trace_id" in value[0]:
                                traces_list = value
                                logger.warning(f"⚠️ EXTRACTION: Found traces in traces_data['{key}'] = {len(traces_list)} items")
                                break
            
            # Also check if traces are directly in response
            if not traces_list and "traces" in traces_response:
                traces_list = traces_response["traces"]
                logger.warning(f"⚠️ EXTRACTION: Found traces directly in response = {len(traces_list)} items")
            
            # Final fallback - look in the full response data (including nested structures)
            if not traces_list:
                logger.warning(f"⚠️ EXTRACTION: No traces found yet, checking full response structure")
                if isinstance(traces_response.get("data"), dict):
                    data_dict = traces_response["data"]
                    for key, value in data_dict.items():
                        logger.warning(f"⚠️ EXTRACTION: Checking data['{key}'] = {type(value)} (length: {len(value) if isinstance(value, (list, dict)) else 'N/A'})")
                        
                        # Check if this is a list of traces
                        if isinstance(value, list) and len(value) > 0 and isinstance(value[0], dict):
                            if "trace_id" in value[0] or "extracted_insight" in value[0]:
                                traces_list = value
                                logger.warning(f"⚠️ EXTRACTION: FOUND! Using data['{key}'] with {len(traces_list)} items")
                                break
                        
                        # Check if this is a nested dict that might contain traces
                        elif isinstance(value, dict):
                            logger.warning(f"⚠️ EXTRACTION: Checking nested dict data['{key}'] with keys: {list(value.keys())}")
                            for nested_key, nested_value in value.items():
                                logger.warning(f"⚠️ EXTRACTION: Checking data['{key}']['{nested_key}'] = {type(nested_value)} (length: {len(nested_value) if isinstance(nested_value, (list, dict)) else 'N/A'})")
                                
                                # Check if this is the traces array
                                if isinstance(nested_value, list):
                                    if nested_key == "traces":
                                        traces_list = nested_value
                                        logger.warning(f"⚠️ EXTRACTION: FOUND! Using data['{key}']['{nested_key}'] with {len(traces_list)} items")
                                        break
                                    elif len(nested_value) > 0 and isinstance(nested_value[0], dict):
                                        if "trace_id" in nested_value[0] or "extracted_insight" in nested_value[0]:
                                            traces_list = nested_value
                                            logger.warning(f"⚠️ EXTRACTION: FOUND! Using data['{key}']['{nested_key}'] with {len(traces_list)} items")
                                            break
                                
                                # Check nested dicts more deeply
                                elif isinstance(nested_value, dict):
                                    logger.warning(f"⚠️ EXTRACTION: Checking deeper nested dict data['{key}']['{nested_key}'] with keys: {list(nested_value.keys())}")
                                    for deep_key, deep_value in nested_value.items():
                                        if deep_key == "traces" and isinstance(deep_value, list):
                                            traces_list = deep_value
                                            logger.warning(f"⚠️ EXTRACTION: FOUND! Using data['{key}']['{nested_key}']['{deep_key}'] with {len(traces_list)} items")
                                            break
                                    if traces_list:  # Break if found in deeper level
                                        break
                            if traces_list:  # Break outer loop if found
                                break
            
            logger.warning(f"⚠️ FINAL TRACES LIST: {len(traces_list)} traces extracted")
            
            if not traces_list:
                logger.warning(f"No traces found in response for user {user_id}")
                logger.warning(f"⚠️ DEBUG: Full response keys = {list(traces_response.keys()) if isinstance(traces_response, dict) else 'not dict'}")
                return []
            
            logger.info(f"Fetched {len(traces_list)} traces for user {user_id}")
            logger.warning(f"⚠️ TRACE PROCESSING: Processing {len(traces_list)} traces for user {user_id}")
            logger.warning(f"⚠️ TRACE PROCESSING: Min confidence threshold: {min_confidence}")
            
            # Convert dict traces to PersonaTrace objects and filter by confidence
            valid_traces = []
            for i, trace_dict in enumerate(traces_list):
                try:
                    # Handle both dict and object formats
                    if isinstance(trace_dict, dict):
                        confidence = trace_dict.get("confidence", 0)
                        trace_id = trace_dict.get("trace_id", f"unknown_{i}")
                    else:
                        confidence = getattr(trace_dict, "confidence", 0)
                        trace_id = getattr(trace_dict, "trace_id", f"unknown_{i}")
                    
                    logger.warning(f"⚠️ TRACE {i+1}/{len(traces_list)} ({trace_id}): raw confidence={confidence} (type: {type(confidence)})")
                    
                    # Ensure confidence is a number
                    if isinstance(confidence, str):
                        try:
                            original_confidence = confidence
                            confidence = float(confidence)
                            logger.warning(f"⚠️ TRACE {trace_id}: Converted confidence from '{original_confidence}' to {confidence}")
                        except (ValueError, TypeError):
                            logger.warning(f"⚠️ TRACE {trace_id}: SKIPPED - Invalid confidence value '{confidence}'")
                            continue
                    
                    # Validate confidence threshold
                    confidence_valid = validate_confidence_score(confidence, min_confidence)
                    logger.warning(f"⚠️ TRACE {trace_id}: validate_confidence_score({confidence}, {min_confidence}) = {confidence_valid}")
                    
                    if confidence_valid:
                        # Convert dict to PersonaTrace object if needed
                        if isinstance(trace_dict, dict):
                            try:
                                from app.models.persona_crystallization import PersonaTrace, TraceType, TraceMetadata
                                
                                # Convert trace_type string to enum
                                trace_type_str = trace_dict.get("trace_type", "other")
                                trace_type = TraceType(trace_type_str) if trace_type_str in [t.value for t in TraceType] else TraceType.OTHER
                                
                                # Create metadata object
                                metadata_dict = trace_dict.get("metadata", {})
                                metadata = TraceMetadata(
                                    conversation_id=metadata_dict.get("conversation_id", ""),
                                    message_timestamp=metadata_dict.get("message_timestamp", 0),
                                    extraction_timestamp=metadata_dict.get("extraction_timestamp", 0),
                                    linguistic_markers=metadata_dict.get("linguistic_markers", []),
                                    context_length=metadata_dict.get("context_length", 0),
                                    user_id=metadata_dict.get("user_id", user_id)
                                )
                                
                                # Create PersonaTrace object
                                trace_obj = PersonaTrace(
                                    trace_id=trace_dict.get("trace_id", ""),
                                    user_id=user_id,
                                    conversation_id=trace_dict.get("conversation_id", ""),
                                    convex_id=trace_dict.get("_id", ""),  # Capture Convex document ID
                                    trace_type=trace_type,
                                    verbatim_quote=trace_dict.get("verbatim_quote", ""),
                                    extracted_insight=trace_dict.get("extracted_insight", ""),
                                    confidence=confidence,
                                    context=trace_dict.get("context", ""),
                                    temporal_weight=float(trace_dict.get("temporal_weight", 1.0)),
                                    preference_strength=float(trace_dict.get("preference_strength", 1.0)),
                                    metadata=metadata,
                                    last_accessed=time.time()  # Set to current time
                                )
                                valid_traces.append(trace_obj)
                                logger.warning(f"⚠️ TRACE {trace_id}: ACCEPTED - Successfully added PersonaTrace object")
                            except Exception as conversion_error:
                                logger.warning(f"⚠️ TRACE {trace_id}: SKIPPED - Failed to convert trace dict to PersonaTrace object: {conversion_error}")
                                logger.warning(f"⚠️ TRACE {trace_id}: Trace dict: {trace_dict}")
                                continue
                        else:
                            valid_traces.append(trace_dict)
                            logger.warning(f"⚠️ TRACE {trace_id}: ACCEPTED - Using existing trace object")
                    else:
                        logger.warning(f"⚠️ TRACE {trace_id}: SKIPPED - Trace filtered out due to low confidence: {confidence} < {min_confidence}")
                        
                except Exception as e:
                    logger.warning(f"Error processing trace: {e}, skipping trace")
                    continue
            
            traces = valid_traces
            
            logger.warning(f"⚠️ FINAL RESULT: Found {len(valid_traces)} valid traces after filtering from {len(traces_list)} total traces")
            
            # Validate trace list
            is_valid, errors = validate_trace_list(traces, self.min_traces_for_insight)
            if not is_valid:
                log_validation_errors(errors, "trace validation")
                return []
            
            return traces
            
        except Exception as e:
            self.logger.error(f"Error fetching traces for user {user_id}: {str(e)}", exc_info=True)
            return []

    def _group_similar_traces(self, traces: List[PersonaTrace]) -> Dict[str, List[PersonaTrace]]:
        """Group similar traces together for crystallization"""
        groups = {}
        
        for trace in traces:
            # Find best matching group
            best_group_id = None
            best_similarity = 0.0
            
            for group_id, group_traces in groups.items():
                # Calculate similarity with group representative (first trace)
                # Convert PersonaTrace objects to dictionaries for similarity calculation
                trace1_dict = {
                    'trace_type': trace.trace_type.value if hasattr(trace.trace_type, 'value') else str(trace.trace_type),
                    'extracted_insight': trace.extracted_insight,
                    'verbatim_quote': trace.verbatim_quote,
                    'context': trace.context,
                    'confidence': trace.confidence,
                    'preference_strength': trace.preference_strength
                }
                trace2_dict = {
                    'trace_type': group_traces[0].trace_type.value if hasattr(group_traces[0].trace_type, 'value') else str(group_traces[0].trace_type),
                    'extracted_insight': group_traces[0].extracted_insight,
                    'verbatim_quote': group_traces[0].verbatim_quote,
                    'context': group_traces[0].context,
                    'confidence': group_traces[0].confidence,
                    'preference_strength': group_traces[0].preference_strength
                }
                
                similarity = calculate_pattern_similarity(trace1_dict, trace2_dict)
                
                if similarity > best_similarity and similarity >= self.similarity_threshold:
                    best_similarity = similarity
                    best_group_id = group_id
            
            # Add to best group or create new group
            if best_group_id:
                groups[best_group_id].append(trace)
            else:
                new_group_id = f"group_{len(groups) + 1}"
                groups[new_group_id] = [trace]
        
        self.logger.info(f"Formed {len(groups)} trace groups")
        return groups

    async def _process_trace_groups(
        self,
        user_id: str,
        trace_groups: Dict[str, List[PersonaTrace]],
        all_traces: List[PersonaTrace],
        contradiction_analysis: Dict[str, Any],
        context: CrystallizationContext
    ) -> tuple[List[CrystallizedInsight], List[CrystallizedInsight], Dict[str, List[str]]]:
        """Process trace groups into insights with error handling"""
        new_insights = []
        updated_insights = []
        pattern_correlations = {}
        
        total_operations = sum(
            1 for group_traces in trace_groups.values() 
            if len(group_traces) >= self.min_traces_for_insight
        )
        
        # Log group statistics
        group_sizes = [len(group_traces) for group_traces in trace_groups.values()]
        eligible_groups = sum(1 for size in group_sizes if size >= self.min_traces_for_insight)
        logger.warning(f"⚠️ GROUP ANALYSIS: {len(trace_groups)} total groups, {eligible_groups} eligible for insight creation")
        logger.warning(f"⚠️ GROUP SIZES: min={min(group_sizes)}, max={max(group_sizes)}, avg={sum(group_sizes)/len(group_sizes):.1f}")
        
        for group_id, group_traces in trace_groups.items():
            if len(group_traces) < self.min_traces_for_insight:
                logger.warning(f"⚠️ SKIPPING GROUP {group_id}: {len(group_traces)} traces < {self.min_traces_for_insight} minimum")
                continue
            
            try:
                # Check for existing insight
                existing_insight = await self._find_existing_insight(user_id, group_traces)
                
                if existing_insight:
                    # Update existing insight
                    updated_insight = await self._update_existing_insight(
                        existing_insight, group_traces, contradiction_analysis, context
                    )
                    if updated_insight:
                        updated_insights.append(updated_insight)
                else:
                    # Create new insight
                    new_insight = await self._create_new_insight(
                        user_id, group_traces, contradiction_analysis, context
                    )
                    if new_insight:
                        new_insights.append(new_insight)
                
                # Track pattern correlations
                insight_id = (existing_insight.insight_id if existing_insight 
                            else new_insights[-1].insight_id if new_insights else None)
                if insight_id:
                    pattern_correlations[insight_id] = find_pattern_correlations(
                        group_traces, all_traces
                    )
                
            except CrystallizationStorageError as e:
                self.logger.error(f"Storage error for group {group_id}: {e}")
                context.add_failed_operation("storage", group_id, str(e))
                
            except Exception as e:
                self.logger.error(f"Unexpected error processing group {group_id}: {str(e)}", exc_info=True)
                context.add_failed_operation("processing", group_id, str(e))
        
        # Handle partial failures
        stats = context.get_success_statistics()
        if stats["failed_operations"] > 0:
            accept_partial = await handle_partial_failure(context, self.partial_failure_threshold)
            if not accept_partial:
                self.logger.warning("Partial failure threshold not met, operation may be rolled back")
        
        return new_insights, updated_insights, pattern_correlations

    async def _find_existing_insight(
        self,
        user_id: str,
        group_traces: List[PersonaTrace]
    ) -> Optional[CrystallizedInsight]:
        """Find existing insight that matches the trace group"""
        try:
            existing_insights_response = await get_user_insights(user_id)
            
            # Parse response structure (similar to traces parsing)
            if not existing_insights_response.get("success", False):
                return None
                
            # Extract insights data from nested response
            insights_data = existing_insights_response.get("data", {})
            if isinstance(insights_data, dict) and "data" in insights_data:
                insights_data = insights_data["data"]
            
            insights_list = insights_data.get("insights", []) if isinstance(insights_data, dict) else []
            
            if not insights_list:
                return None
            
            # Convert dict insights to CrystallizedInsight objects
            for insight_dict in insights_list:
                try:
                    # Create CrystallizedInsight object from dict
                    insight = CrystallizedInsight(**insight_dict)
                    
                    # Check for trace overlap using Convex IDs
                    convex_ids = [trace.convex_id for trace in group_traces if trace.convex_id]
                    overlap = len(set(insight.supporting_traces) & set(convex_ids))
                    
                    # If significant overlap, consider this an update
                    if overlap >= len(convex_ids) * 0.5:  # 50% overlap threshold
                        return insight
                except Exception as e:
                    logger.warning(f"Failed to parse insight dict: {e}")
                    continue
            
            return None
            
        except Exception as e:
            self.logger.error(f"Error finding existing insights: {str(e)}")
            return None

    async def _create_new_insight(
        self,
        user_id: str,
        group_traces: List[PersonaTrace],
        contradiction_analysis: Dict[str, Any],
        context: CrystallizationContext
    ) -> Optional[CrystallizedInsight]:
        """Create a new crystallized insight from traces"""
        try:
            # Create insight structure (now includes LLM generation)
            insight = await create_insight_structure(
                user_id=user_id,
                group_traces=group_traces,
                max_confidence_threshold=self.max_confidence_threshold
            )
            
            # Generate and validate insight content via LLM
            insight_data = await generate_insight_text(group_traces, user_id)
            
            # Validate LLM-generated insight content
            if not validate_insight_content(insight_data):
                self.logger.warning("LLM-generated insight failed validation")
                return None
            
            # Validate insight
            is_valid, errors = validate_insight_for_crystallization(insight)
            if not is_valid:
                log_validation_errors(errors, f"new insight {insight.insight_id}")
                return None
            
            # Store insight
            await store_insight_with_retry(insight)
            context.add_stored_insight(insight.insight_id)
            
            self.logger.info(f"Created new insight {insight.insight_id}")
            return insight
            
        except Exception as e:
            self.logger.error(f"Error creating new insight: {str(e)}", exc_info=True)
            return None

    async def _update_existing_insight(
        self,
        existing_insight: CrystallizedInsight,
        group_traces: List[PersonaTrace],
        contradiction_analysis: Dict[str, Any],
        context: CrystallizationContext
    ) -> Optional[CrystallizedInsight]:
        """Update an existing insight with new trace data"""
        try:
            # Calculate new confidence
            new_confidence = calculate_aggregated_confidence(
                group_traces, self.max_confidence_threshold
            )
            
            # Check if update is worthwhile
            if not should_update_confidence(
                existing_insight.confidence, new_confidence, self.quality_update_threshold
            ):
                self.logger.info(f"Insight {existing_insight.insight_id} does not meet update threshold")
                return existing_insight
            
            # Create evolution event
            evolution_event = EvolutionEvent(
                event_id=f"evolution_{uuid.uuid4().hex[:8]}",
                event_type="trace_integration",
                timestamp=time.time(),
                changes={
                    "confidence": {"old": existing_insight.confidence, "new": new_confidence},
                    "supporting_traces_added": len(group_traces),
                    "temporal_stability": calculate_temporal_stability(group_traces)
                }
            )
            
            # Update insight
            existing_insight.confidence = new_confidence
            existing_insight.supporting_traces = list(set(
                existing_insight.supporting_traces + [trace.trace_id for trace in group_traces]
            ))[:self.max_supporting_traces]
            existing_insight.evolution_history.append(evolution_event)
            existing_insight.temporal_stability = calculate_temporal_stability(group_traces)
            
            # Validate updated insight
            is_valid, errors = validate_insight_for_crystallization(existing_insight, is_update=True)
            if not is_valid:
                log_validation_errors(errors, f"updated insight {existing_insight.insight_id}")
                return existing_insight
            
            # Store updated insight
            await update_insight_with_retry(existing_insight)
            context.add_updated_insight(existing_insight.insight_id)
            
            self.logger.info(f"Updated insight {existing_insight.insight_id}")
            return existing_insight
            
        except Exception as e:
            self.logger.error(f"Error updating insight {existing_insight.insight_id}: {str(e)}", exc_info=True)
            return existing_insight

    def _create_processing_metadata(
        self,
        context: CrystallizationContext,
        traces: List[PersonaTrace],
        trace_groups: Dict[str, List[PersonaTrace]],
        new_insights: List[CrystallizedInsight],
        updated_insights: List[CrystallizedInsight]
    ) -> Dict[str, Any]:
        """Create processing metadata for the crystallization result"""
        stats = context.get_success_statistics()
        
        return {
            "total_traces_processed": len(traces),
            "trace_groups_formed": len(trace_groups),
            "insights_created": len(new_insights),
            "insights_updated": len(updated_insights),
            "failed_operations": stats["failed_operations"],
            "success_rate": stats["success_rate"],
            "processing_timestamp": time.time(),
            "operation_id": context.operation_id,
            "operation_duration": stats["operation_duration"]
        }
