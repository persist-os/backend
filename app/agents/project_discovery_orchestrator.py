"""
Project Discovery Orchestrator

Coordinates Project Discovery Agent, Fingerprint Evolution Agent, and Project Fingerprint Agent
to build project fingerprints incrementally through conversation. Manages Redis caching,
conversation state evolution, and provides fallback to one-shot generation.

This orchestrator is the central coordination system for the project discovery workflow,
handling the entire flow from user message to response with intelligent caching and state management.
"""

import logging
import traceback
import asyncio
from typing import Dict, Any, Optional, List, Union
from datetime import datetime
import uuid

from app.agents.project_discovery_agent import create_fingerprint_aware_discovery_agent
from app.agents.fingerprint_evolution.runner import fingerprint_evolution_runner
from app.agents.project_fingerprint.runner import project_fingerprint_runner
from app.agents.project_discovery.suggestion_manager import project_discovery_suggestion_manager
from app.agents.project_fingerprint.field_mapper import project_fingerprint_field_mapper
from app.rate_limiter.redis_client import (
    cache_agent_response,
    get_cached_agent_response,
    get_or_cache_agent_response,
    cache_evolution_state,
    get_cached_evolution_state,
    cache_conversation_state,
    get_cached_conversation_state,
    generate_conversation_hash,
    invalidate_agent_responses,
    invalidate_evolution_state,
    invalidate_conversation_cache
)

logger = logging.getLogger(__name__)


class ProjectDiscoveryOrchestrator:
    """
    Orchestrates the project discovery workflow with three AI agents:
    1. Project Discovery Agent - Guides conversation based on missing fingerprint info
    2. Fingerprint Evolution Agent - Incrementally builds fingerprint from conversation summaries
    3. Project Fingerprint Agent - Generates complete fingerprint when ready
    
    Features:
    - Redis caching for performance optimization
    - Conversation state management and evolution
    - Comprehensive error handling and fallbacks
    - Agent coordination without blocking
    - Clear logging and monitoring
    """
    
    def __init__(self):
        """Initialize the orchestrator with agent runners."""
        self.fingerprint_evolution = fingerprint_evolution_runner
        self.project_fingerprint = project_fingerprint_runner
        self.field_mapper = project_fingerprint_field_mapper
        
        # Cache configuration
        self.cache_enabled = True
        self.max_conversation_segments = 10  # Maximum segments to keep in memory
        
        logger.info("ProjectDiscoveryOrchestrator initialized with field-based confidence tracking")
    
    async def _ensure_project_exists(self, user_id: str, project_id: str, project_name: str, project_description: Optional[str] = None) -> str:
        """Ensure project exists in Convex, create if it doesn't."""
        try:
            # Check if project_id is a valid Convex ID format
            if not project_id.startswith(('j', 'k', 'l', 'm', 'n', 'o', 'p', 'q', 'r', 's', 't', 'u', 'v', 'w', 'x', 'y', 'z')):
                # This is a manually generated ID, create a proper project
                logger.info(f"Creating new project in Convex for user {user_id}")
                
                # Import here to avoid circular imports
                from app.convex_toolkit.api.projects import create_project
                
                convex_project_id = await create_project(
                    user_id=user_id,
                    name=project_name,
                    description=project_description
                )
                
                logger.info(f"Created project in Convex with ID: {convex_project_id}")
                return convex_project_id
            else:
                # This looks like a valid Convex ID, use it
                logger.info(f"Using existing Convex project ID: {project_id}")
                return project_id
                
        except Exception as e:
            logger.error(f"Failed to ensure project exists: {str(e)}")
            # Fallback to original project_id
            return project_id
    
    async def process_message(
        self,
        user_message: str,
        user_id: str,
        project_id: str,
        conversation_history: List[Dict[str, str]],
        project_name: str = "",
        project_description: Optional[str] = None,
        user_context: Optional[Dict[str, Any]] = None,
        force_fingerprint_generation: bool = False
    ) -> Dict[str, Any]:
        """
        Process a user message through the complete project discovery workflow.
        
        Args:
            user_message: The user's message
            user_id: User identifier
            project_id: Project identifier
            conversation_history: Previous conversation messages
            project_name: Name of the project
            project_description: Optional project description
            user_context: Additional user context
            force_fingerprint_generation: Force complete fingerprint generation
            
        Returns:
            Dict containing response, fingerprint state, and metadata
        """
        try:
            logger.info(f"[ORCHESTRATOR] Processing message for user {user_id}, project {project_id}")
            
            # Ensure project exists in Convex
            valid_project_id = await self._ensure_project_exists(user_id, project_id, project_name, project_description)
            
            # Generate conversation ID for caching
            conversation_id = f"{user_id}_{valid_project_id}"
            logger.info(f"[ORCHESTRATOR] Conversation ID: {conversation_id}")
            
            # Get or create conversation state
            conversation_state = await self._get_or_create_conversation_state(
                conversation_id, user_id, valid_project_id, project_name, project_description
            )
            
            # Log initial fingerprint state
            current_fingerprint = conversation_state.get('current_fingerprint')
            initial_confidence = current_fingerprint.get('confidence_score', 0.0) if current_fingerprint else 0.0
            initial_fields = len(current_fingerprint.get('fingerprint', {})) if current_fingerprint else 0
            
            logger.info(f"[ORCHESTRATOR] Initial fingerprint confidence: {initial_confidence:.2f}")
            logger.debug(f"[ORCHESTRATOR] Initial fingerprint fields: {initial_fields} total")
            
            # Add new message to conversation history
            updated_history = conversation_history + [{
                "role": "user",
                "content": user_message,
                "timestamp": datetime.now().isoformat()
            }]
            
            # Check if we should generate complete fingerprint (fallback)
            if force_fingerprint_generation or self._should_generate_complete_fingerprint(conversation_state):
                logger.info("[ORCHESTRATOR] Generating complete fingerprint (fallback mode)")
                result = await self._generate_complete_fingerprint(
                    updated_history, user_id, valid_project_id, project_name, 
                    project_description, user_context
                )
                logger.info(f"[ORCHESTRATOR] Complete fingerprint generation completed with confidence: 1.00")
                return result
            
            # Process through incremental workflow
            result = await self._process_incremental_workflow(
                user_message, updated_history, conversation_state, 
                user_id, valid_project_id, project_name, project_description, user_context
            )
            
            # Log final confidence progression
            if result.get('success') and result.get('fingerprint_state'):
                final_confidence = result['fingerprint_state'].get('confidence_score', 0.0)
                logger.info(f"[ORCHESTRATOR] Final confidence progression: {initial_confidence:.2f} -> {final_confidence:.2f}")
                logger.info(f"[ORCHESTRATOR] Confidence change: {final_confidence - initial_confidence:+.2f}")
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to process message: {str(e)}")
            logger.error(traceback.format_exc())
            return await self._handle_error_response(str(e), user_id, valid_project_id)
    
    async def _process_incremental_workflow(
        self,
        user_message: str,
        conversation_history: List[Dict[str, str]],
        conversation_state: Dict[str, Any],
        user_id: str,
        project_id: str,
        project_name: str,
        project_description: Optional[str],
        user_context: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Process message through incremental fingerprint building workflow."""
        
        try:
            # Log workflow start with current fingerprint confidence
            conversation_id = conversation_state.get('conversation_id', 'unknown')
            current_fingerprint = conversation_state.get('current_fingerprint')
            current_confidence = current_fingerprint.get('confidence_score', 0.0) if current_fingerprint else 0.0
            current_fields = len(current_fingerprint.get('fingerprint', {})) if current_fingerprint else 0
            
            logger.info(f"[WORKFLOW] Starting incremental workflow for conversation: {conversation_id}")
            logger.info(f"[WORKFLOW] Current fingerprint confidence: {current_confidence:.2f}")
            logger.debug(f"[WORKFLOW] Current fingerprint fields: {current_fields} total")
            logger.debug(f"[WORKFLOW] Conversation history length: {len(conversation_history)} messages")
            # Step 1: Analyze field completion for better confidence tracking
            logger.info("[WORKFLOW] Step 1: Analyzing field completion from conversation")
            field_states = await self.field_mapper.analyze_conversation_fields(
                conversation_history, current_fingerprint
            )
            field_based_confidence = self.field_mapper.calculate_field_based_confidence(field_states)
            field_summary = self.field_mapper.get_field_completion_summary(field_states)
            
            logger.info(f"[WORKFLOW] Field-based confidence: {field_based_confidence:.3f}")
            logger.info(f"[WORKFLOW] Field completion: {field_summary['complete_fields']}/{field_summary['total_fields']} complete, {field_summary['partial_fields']} partial")
            
            # Step 2: Evolve fingerprint based on conversation history
            logger.info("[WORKFLOW] Step 2: Evolving fingerprint from conversation history")
            current_fingerprint = conversation_state.get('current_fingerprint')
            
            logger.debug(f"[WORKFLOW] Evolving fingerprint with current confidence: {current_confidence:.2f}")
            logger.debug(f"[WORKFLOW] Using conversation history with {len(conversation_history)} messages")
            evolution_result = await self._evolve_fingerprint_with_caching(
                conversation_history,
                current_fingerprint,
                project_name,
                project_description,
                project_id
            )
            
            if not evolution_result.get('success'):
                logger.warning(f"Fingerprint evolution failed: {evolution_result.get('error', 'Unknown error')}, falling back to complete generation")
                return await self._generate_complete_fingerprint(
                    conversation_history, user_id, project_id, project_name,
                    project_description, user_context
                )
            
            # Step 3: Generate discovery agent response with field-aware context
            logger.info("[WORKFLOW] Step 3: Generating discovery agent response")
            discovery_response = await self._generate_discovery_response(
                user_message, evolution_result['evolution'], current_fingerprint,
                conversation_state, user_context, field_states, field_summary, unified_missing_info
            )
            
            # Step 4: Update conversation state with field information
            logger.info("[WORKFLOW] Step 4: Updating conversation state")
            updated_state = await self._update_conversation_state(
                conversation_state, evolution_result['evolution'], field_states, field_based_confidence
            )
            
            # Step 5: Check if fingerprint is complete using field-based assessment
            fingerprint_complete = self._is_fingerprint_complete(evolution_result['evolution'], field_summary)
            
            # Step 6: Generate contextual suggestions based on missing fields
            logger.info("[WORKFLOW] Step 6: Generating contextual suggestions")
            missing_areas = evolution_result['evolution'].get('decision', {}).get('missing_areas', [])
            missing_fields = self.field_mapper.get_missing_fields(field_states)
            next_priority_field = self.field_mapper.get_next_priority_field(field_states)
            
            # UNIFIED CONTEXT: Combine missing areas and fields for consistent targeting
            unified_missing_info = list(set(missing_areas + missing_fields))  # Remove duplicates
            logger.info(f"[WORKFLOW] Unified missing info: {unified_missing_info}")
            
            # Use field-based confidence as primary, downweight evolution confidence
            evolution_confidence = evolution_result['evolution'].get('confidence_score', 0.0)
            confidence_score = max(
                field_based_confidence,  # Primary: real field completion
                evolution_confidence * 0.7  # Secondary: downweighted agent confidence
            )
            
            logger.info(f"[WORKFLOW] Evolution completed - New confidence: {confidence_score:.2f}")
            logger.debug(f"[WORKFLOW] Missing areas: {len(missing_areas)} items")
            logger.debug(f"[WORKFLOW] Fingerprint complete: {fingerprint_complete}")
            
            suggestions = await project_discovery_suggestion_manager.generate_confidence_aware_suggestions(
                missing_areas=unified_missing_info,  # Use unified missing info for perfect alignment
                confidence_score=confidence_score,
                is_complete=fingerprint_complete,
                conversation_context={
                    "user_message": user_message,
                    "project_name": project_name,
                    "conversation_length": len(conversation_history),
                    "field_completion": field_summary,
                    "next_priority_field": next_priority_field,
                    "missing_fields": unified_missing_info[:5],  # Use unified missing info
                    "unified_missing_info": unified_missing_info  # Pass unified context
                },
                conversation_history=conversation_history,
                user_id=user_id,
                n=3
            )
            
            logger.info(f"[WORKFLOW] Incremental workflow completed. Fingerprint complete: {fingerprint_complete}")
            logger.info(f"[WORKFLOW] Generated {len(suggestions)} contextual suggestions")
            logger.info(f"[WORKFLOW] Confidence progression: {current_confidence:.2f} -> {confidence_score:.2f}")
            
            return {
                "success": True,
                "response": discovery_response,
                "suggestions": suggestions,
                "fingerprint_state": {
                    "current_fingerprint": evolution_result['evolution'],
                    "is_complete": fingerprint_complete,
                    "confidence_score": confidence_score,
                    "field_based_confidence": field_based_confidence,
                    "missing_areas": missing_areas,
                    "missing_fields": missing_fields,
                    "next_priority_field": next_priority_field
                },
                "field_completion": {
                    "summary": field_summary,
                    "states": field_states
                },
                "conversation_state": updated_state,
                "metadata": {
                    "workflow_type": "incremental",
                    "generated_at": datetime.now().isoformat(),
                    "user_id": user_id,
                    "project_id": project_id,
                    "project_name": project_name,
                    "conversation_length": len(conversation_history),
                    "suggestions_generated": len(suggestions),
                    "field_analysis_completed": True
                }
            }
            
        except Exception as e:
            logger.error(f"Incremental workflow failed: {str(e)}")
            logger.error(traceback.format_exc())
            # Fallback to complete generation
            return await self._generate_complete_fingerprint(
                conversation_history, user_id, project_id, project_name,
                project_description, user_context
            )
    
    async def _evolve_fingerprint_with_caching(
        self,
        conversation_history: List[Dict[str, str]],
        current_fingerprint: Optional[Dict[str, Any]],
        project_name: str,
        project_description: Optional[str],
        project_id: str
    ) -> Dict[str, Any]:
        """Evolve fingerprint with Redis caching using conversation history and fingerprint state."""
        
        # Generate comprehensive cache key including conversation content and fingerprint state
        cache_key = self._generate_evolution_cache_key(
            project_id, conversation_history, current_fingerprint
        )
        logger.debug(f"[REDIS] Evolution cache key: {cache_key[:50]}...")
        
        # Try to get cached evolution result using the new cache key
        cached_evolution = await self._get_cached_evolution_by_key(cache_key)
        
        if cached_evolution and self._is_evolution_cache_valid(cached_evolution, conversation_history, current_fingerprint):
            logger.info("[REDIS] Using cached fingerprint evolution")
            cached_confidence = cached_evolution.get('evolution', {}).get('confidence_score', 0.0)
            logger.debug(f"[REDIS] Cached evolution confidence: {cached_confidence:.2f}")
            return cached_evolution
        
        logger.info("[REDIS] Generating new fingerprint evolution")
        # Generate new evolution
        evolution_result = await self.fingerprint_evolution.evolve_fingerprint(
            conversation_history=conversation_history,
            current_fingerprint=current_fingerprint,
            project_name=project_name,
            project_description=project_description
        )
        
        # Cache the evolution result with the new key
        if evolution_result.get('success'):
            # Add metadata for cache validation
            evolution_result_with_metadata = evolution_result.copy()
            if 'metadata' not in evolution_result_with_metadata:
                evolution_result_with_metadata['metadata'] = {}
            
            # Add cache validation metadata
            evolution_result_with_metadata['metadata'].update({
                'generated_at': datetime.now().isoformat(),
                'project_id': project_id,
                'conversation_hash': cache_key.split(':conv_')[1].split(':fp_')[0] if ':conv_' in cache_key else "",
                'fingerprint_state_hash': cache_key.split(':fp_')[1] if ':fp_' in cache_key else "",
                'cache_key': cache_key
            })
            
            await self._cache_evolution_by_key(cache_key, evolution_result_with_metadata)
            new_confidence = evolution_result.get('evolution', {}).get('confidence_score', 0.0)
            logger.info(f"[REDIS] Cached new evolution state with confidence: {new_confidence:.2f}")
        
        return evolution_result
    
    async def _generate_discovery_response(
        self,
        user_message: str,
        fingerprint_evolution: Dict[str, Any],
        current_fingerprint: Optional[Dict[str, Any]],
        conversation_state: Dict[str, Any],
        user_context: Optional[Dict[str, Any]],
        field_states: Optional[Dict[str, Dict[str, Any]]] = None,
        field_summary: Optional[Dict[str, Any]] = None,
        unified_missing_info: Optional[List[str]] = None
    ) -> str:
        """Generate response from Project Discovery Agent with fingerprint awareness."""
        
        try:
            # Create fingerprint-aware discovery agent with unified missing info
            agent = create_fingerprint_aware_discovery_agent(
                fingerprint_evolution=fingerprint_evolution,
                current_fingerprint=current_fingerprint,
                base_context={
                    "user_message": user_message,
                    "conversation_state": conversation_state,
                    "user_context": user_context or {},
                    "unified_missing_info": unified_missing_info or []
                }
            )
            
            # Generate response
            result = agent.run(input=user_message)
            
            # Extract response content with null checks
            if hasattr(result, 'content') and result.content is not None:
                response = result.content
            elif isinstance(result, str) and result:
                response = result
            elif result is not None:
                response = str(result)
            else:
                logger.warning("Agent returned null or empty result, using fallback response")
                response = "I'm here to help you explore your project. Could you tell me more about what you're working on?"
            
            logger.info("Generated discovery agent response")
            return response
            
        except Exception as e:
            logger.error(f"Failed to generate discovery response: {str(e)}")
            # Fallback to simple response
            return "I'm here to help you explore your project. Could you tell me more about what you're working on?"
    
    async def _generate_complete_fingerprint(
        self,
        conversation_history: List[Dict[str, str]],
        user_id: str,
        project_id: str,
        project_name: str,
        project_description: Optional[str],
        user_context: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Generate complete fingerprint as fallback."""
        
        try:
            logger.info("Generating complete project fingerprint")
            
            # Prepare user context for fingerprint generation
            fingerprint_context = {
                "user_id": user_id,
                "project_id": project_id
            }
            if user_context:
                fingerprint_context.update(user_context)
            
            # Generate complete fingerprint
            fingerprint_result = await self.project_fingerprint.generate_fingerprint(
                conversation_transcript=conversation_history,
                project_name=project_name,
                project_description=project_description,
                user_context=fingerprint_context
            )
            
            if fingerprint_result.get('success'):
                logger.info("Complete fingerprint generated successfully")
                
                # Generate suggestions for completed fingerprint
                # Calculate real field-based confidence for forced generation
                field_states = await self.field_mapper.analyze_conversation_fields(
                    conversation_history, fingerprint_result['fingerprint']
                )
                field_summary = self.field_mapper.get_field_completion_summary(field_states)
                real_confidence = min(0.8, field_summary.get('completion_percentage', 0.0))  # Cap at 0.8 for forced generation
                
                # Get missing fields for suggestions
                missing_fields = self.field_mapper.get_missing_fields(field_states)
                
                suggestions = await project_discovery_suggestion_manager.generate_confidence_aware_suggestions(
                    missing_areas=missing_fields,
                    confidence_score=real_confidence,
                    is_complete=False,  # Don't mark as complete just because we forced generation
                    conversation_context={
                        "project_name": project_name,
                        "conversation_length": len(conversation_history),
                        "field_completion": field_summary,
                        "missing_fields": missing_fields[:5]
                    },
                    conversation_history=conversation_history,
                    user_id=user_id,
                    n=3
                )
                
                # Get the latest user message from conversation history
                latest_user_message = ""
                if conversation_history:
                    for msg in reversed(conversation_history):
                        if msg.get('role') == 'user':
                            latest_user_message = msg.get('content', '')
                            break
                
                # Generate natural AI response using the discovery agent
                discovery_response = await self._generate_discovery_response(
                    latest_user_message, 
                    {"decision": {"missing_areas": missing_fields}, "confidence_score": real_confidence}, 
                    fingerprint_result['fingerprint'],
                    {},  # conversation_state
                    {},  # user_context
                    field_states,
                    field_summary,
                    missing_fields  # unified_missing_info
                )
                
                return {
                    "success": True,
                    "response": discovery_response,
                    "suggestions": suggestions,
                    "fingerprint_state": {
                        "current_fingerprint": fingerprint_result['fingerprint'],
                        "is_complete": False,  # Don't mark as complete just because we forced generation
                        "confidence_score": real_confidence,  # Use real field-based confidence
                        "field_based_confidence": field_summary.get('completion_percentage', 0.0),
                        "missing_areas": missing_fields
                    },
                    "conversation_state": {
                        "fingerprint_complete": True,
                        "completion_method": "one_shot_generation"
                    },
                    "metadata": {
                        "workflow_type": "complete_generation",
                        "generated_at": datetime.now().isoformat(),
                        "user_id": user_id,
                        "project_id": project_id,
                        "project_name": project_name,
                        "fingerprint_id": fingerprint_result.get('fingerprint_id'),
                        "conversation_length": len(conversation_history),
                        "suggestions_generated": len(suggestions)
                    }
                }
            else:
                raise Exception(f"Fingerprint generation failed: {fingerprint_result.get('error')}")
                
        except Exception as e:
            logger.error(f"Complete fingerprint generation failed: {str(e)}")
            return await self._handle_error_response(str(e), user_id, project_id)
    
    async def _get_or_create_conversation_state(
        self,
        conversation_id: str,
        user_id: str,
        project_id: str,
        project_name: str,
        project_description: Optional[str]
    ) -> Dict[str, Any]:
        """Get or create conversation state with Redis caching."""
        
        logger.info(f"[STATE_MGMT] Conversation state key: {conversation_id}")
        
        # Try to get cached conversation state
        cached_state = await get_cached_conversation_state(conversation_id)
        
        if cached_state:
            # Log existing state details
            current_fingerprint = cached_state.get('current_fingerprint')
            confidence_score = current_fingerprint.get('confidence_score', 0.0) if current_fingerprint else 0.0
            fingerprint_fields = len(current_fingerprint.get('fingerprint', {})) if current_fingerprint else 0
            segments_count = len(cached_state.get('conversation_segments', []))
            
            logger.info(f"[STATE_MGMT] Retrieved existing conversation state")
            logger.debug(f"[STATE_MGMT] Current confidence: {confidence_score:.2f}")
            logger.debug(f"[STATE_MGMT] Fingerprint fields: {fingerprint_fields} total")
            logger.debug(f"[STATE_MGMT] Conversation segments: {segments_count}")
            logger.debug(f"[STATE_MGMT] Last updated: {cached_state.get('last_updated')}")
            
            return cached_state
        
        # Create new conversation state
        new_state = {
            "conversation_id": conversation_id,
            "user_id": user_id,
            "project_id": project_id,
            "project_name": project_name,
            "project_description": project_description,
            "current_fingerprint": None,
            "conversation_segments": [],
            "created_at": datetime.now().isoformat(),
            "last_updated": datetime.now().isoformat(),
            "fingerprint_complete": False
        }
        
        # Cache the new state
        await cache_conversation_state(conversation_id, new_state)
        logger.info(f"[STATE_MGMT] Created new conversation state")
        logger.debug(f"[STATE_MGMT] Initial confidence: 0.00")
        logger.debug(f"[STATE_MGMT] Initial fingerprint fields: 0 total")
        
        return new_state
    
    async def _update_conversation_state(
        self,
        current_state: Dict[str, Any],
        fingerprint_evolution: Dict[str, Any],
        field_states: Optional[Dict[str, Dict[str, Any]]] = None,
        field_based_confidence: float = 0.0
    ) -> Dict[str, Any]:
        """Update conversation state with new fingerprint evolution, ensuring confidence only increases."""
        
        conversation_id = current_state.get('conversation_id', 'unknown')
        logger.info(f"[STATE_MGMT] Updating conversation state for key: {conversation_id}")
        
        # Get current fingerprint state
        current_fingerprint = current_state.get('current_fingerprint')
        old_confidence = current_fingerprint.get('confidence_score', 0.0) if current_fingerprint else 0.0
        old_fields = len(current_fingerprint.get('fingerprint', {})) if current_fingerprint else 0
        
        # Get new evolution data
        evolution_confidence = fingerprint_evolution.get('confidence_score', 0.0)
        evolution_fields = fingerprint_evolution.get('fingerprint', {})
        evolution_missing_areas = fingerprint_evolution.get('decision', {}).get('missing_areas', [])
        
        logger.debug(f"[STATE_MGMT] Previous confidence: {old_confidence:.2f}")
        logger.debug(f"[STATE_MGMT] Evolution confidence: {evolution_confidence:.2f}")
        logger.debug(f"[STATE_MGMT] Previous fingerprint fields: {old_fields} total")
        logger.debug(f"[STATE_MGMT] Evolution fingerprint fields: {len(evolution_fields)} total")
        
        # Ensure confidence only increases (monotonic increase)
        final_confidence = max(old_confidence, evolution_confidence)
        
        # Merge fingerprint data instead of replacing it
        merged_fingerprint = self._merge_fingerprint_data(current_fingerprint, fingerprint_evolution)
        
        # Update confidence in merged fingerprint
        merged_fingerprint['confidence_score'] = final_confidence
        
        # Track confidence progression
        confidence_change = final_confidence - old_confidence
        logger.info(f"[STATE_MGMT] Confidence progression: {old_confidence:.2f} -> {final_confidence:.2f} (change: {confidence_change:+.2f})")
        
        if confidence_change < 0:
            logger.warning(f"[STATE_MGMT] Confidence decreased by {abs(confidence_change):.2f} - this should not happen!")
        elif confidence_change == 0:
            logger.debug(f"[STATE_MGMT] Confidence unchanged")
        else:
            logger.info(f"[STATE_MGMT] Confidence increased by {confidence_change:.2f}")
        
        # Log final merged data
        final_fields = len(merged_fingerprint.get('fingerprint', {}))
        final_missing_areas = merged_fingerprint.get('decision', {}).get('missing_areas', [])
        
        logger.debug(f"[STATE_MGMT] Final fingerprint fields: {final_fields} total")
        logger.debug(f"[STATE_MGMT] Final missing areas: {len(final_missing_areas)} items")
        
        # Update conversation state with merged fingerprint and field information
        updated_state = current_state.copy()
        updated_state.update({
            "current_fingerprint": merged_fingerprint,
            "last_updated": datetime.now().isoformat(),
            "fingerprint_complete": self._is_fingerprint_complete(merged_fingerprint),
            "field_based_confidence": field_based_confidence,
            "field_states": field_states if field_states else {},
            "field_completion_tracking": True
        })
        
        # Add confidence history tracking
        if 'confidence_history' not in updated_state:
            updated_state['confidence_history'] = []
        
        confidence_entry = {
            "timestamp": datetime.now().isoformat(),
            "previous_confidence": old_confidence,
            "evolution_confidence": evolution_confidence,
            "final_confidence": final_confidence,
            "change": confidence_change,
            "fields_before": old_fields,
            "fields_after": final_fields
        }
        updated_state['confidence_history'].append(confidence_entry)
        
        # Keep only recent confidence history (last 10 entries)
        if len(updated_state['confidence_history']) > 10:
            updated_state['confidence_history'] = updated_state['confidence_history'][-10:]
        
        # Add conversation segment (simplified without summary)
        segment = {
            "timestamp": datetime.now().isoformat(),
            "evolution": fingerprint_evolution,
            "confidence_progression": confidence_entry
        }
        updated_state["conversation_segments"].append(segment)
        
        # Keep only recent segments
        segments_before = len(updated_state["conversation_segments"])
        if len(updated_state["conversation_segments"]) > self.max_conversation_segments:
            updated_state["conversation_segments"] = updated_state["conversation_segments"][-self.max_conversation_segments:]
            logger.debug(f"[STATE_MGMT] Trimmed conversation segments from {segments_before} to {len(updated_state['conversation_segments'])}")
        
        # Cache updated state
        await cache_conversation_state(updated_state["conversation_id"], updated_state)
        logger.info(f"[STATE_MGMT] Successfully cached updated conversation state")
        
        # Log final state summary
        fingerprint_complete = updated_state.get('fingerprint_complete', False)
        logger.info(f"[STATE_MGMT] Final confidence: {final_confidence:.2f}")
        logger.debug(f"[STATE_MGMT] Final fingerprint fields: {final_fields} total")
        logger.debug(f"[STATE_MGMT] Fingerprint complete: {fingerprint_complete}")
        logger.debug(f"[STATE_MGMT] Confidence history entries: {len(updated_state.get('confidence_history', []))}")
        
        return updated_state
    
    def _merge_fingerprint_data(
        self, 
        current_fingerprint: Optional[Dict[str, Any]], 
        fingerprint_evolution: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Merge fingerprint data instead of replacing it, preserving existing information
        while adding new insights from the evolution.
        
        Args:
            current_fingerprint: The existing fingerprint data (can be None)
            fingerprint_evolution: The new evolution data to merge
            
        Returns:
            Merged fingerprint data with preserved and enhanced information
        """
        
        # Start with the evolution data as base
        merged = fingerprint_evolution.copy()
        
        if not current_fingerprint:
            logger.debug("[MERGE] No existing fingerprint, using evolution data as-is")
            return merged
        
        # Merge fingerprint fields (preserve existing, add new, update with more detailed info)
        current_fields = current_fingerprint.get('fingerprint', {})
        evolution_fields = fingerprint_evolution.get('fingerprint', {})
        
        if current_fields and evolution_fields:
            # Merge field data intelligently
            merged_fields = current_fields.copy()
            
            for field_key, field_value in evolution_fields.items():
                if field_key not in merged_fields:
                    # New field, add it
                    merged_fields[field_key] = field_value
                    logger.debug(f"[MERGE] Added new field: {field_key}")
                else:
                    # Existing field, merge if evolution has more detail
                    current_value = merged_fields[field_key]
                    if self._is_more_detailed(field_value, current_value):
                        merged_fields[field_key] = field_value
                        logger.debug(f"[MERGE] Enhanced field: {field_key}")
                    else:
                        logger.debug(f"[MERGE] Preserved existing field: {field_key}")
            
            merged['fingerprint'] = merged_fields
        elif current_fields:
            # Only current fields exist, preserve them
            merged['fingerprint'] = current_fields
            logger.debug("[MERGE] Preserved existing fingerprint fields")
        
        # Merge decision data (combine missing areas)
        current_decision = current_fingerprint.get('decision', {})
        evolution_decision = fingerprint_evolution.get('decision', {})
        
        if current_decision or evolution_decision:
            merged_decision = current_decision.copy()
            
            # Merge missing areas (remove duplicates, preserve unique ones)
            current_missing = set(current_decision.get('missing_areas', []))
            evolution_missing = set(evolution_decision.get('missing_areas', []))
            
            # Combine missing areas and remove any that might have been resolved
            all_missing = current_missing.union(evolution_missing)
            merged_decision['missing_areas'] = list(all_missing)
            
            # Preserve should_continue decision (use evolution if available, otherwise current)
            if 'should_continue' in evolution_decision:
                merged_decision['should_continue'] = evolution_decision['should_continue']
            elif 'should_continue' not in merged_decision:
                merged_decision['should_continue'] = True
            
            merged['decision'] = merged_decision
            logger.debug(f"[MERGE] Merged missing areas: {len(current_missing)} + {len(evolution_missing)} = {len(all_missing)} unique areas")
        
        # Preserve metadata from current fingerprint
        current_metadata = current_fingerprint.get('metadata', {})
        evolution_metadata = fingerprint_evolution.get('metadata', {})
        
        if current_metadata:
            merged_metadata = current_metadata.copy()
            merged_metadata.update(evolution_metadata)
            merged['metadata'] = merged_metadata
            logger.debug("[MERGE] Preserved and updated metadata")
        
        # Log merge summary
        current_field_count = len(current_fingerprint.get('fingerprint', {}))
        evolution_field_count = len(fingerprint_evolution.get('fingerprint', {}))
        merged_field_count = len(merged.get('fingerprint', {}))
        
        logger.debug(f"[MERGE] Field count progression: {current_field_count} -> {evolution_field_count} -> {merged_field_count}")
        
        return merged
    
    def _is_more_detailed(self, new_value: Any, current_value: Any) -> bool:
        """
        Determine if the new value is more detailed than the current value.
        
        Args:
            new_value: The new value to evaluate
            current_value: The current value to compare against
            
        Returns:
            True if new_value is more detailed than current_value
        """
        
        # If current is empty/None, new is definitely more detailed
        if not current_value or current_value in ['', 'N/A', 'Unknown']:
            return bool(new_value and new_value not in ['', 'N/A', 'Unknown'])
        
        # If new is empty/None, current is better
        if not new_value or new_value in ['', 'N/A', 'Unknown']:
            return False
        
        # String length comparison (longer is generally more detailed)
        if isinstance(new_value, str) and isinstance(current_value, str):
            return len(new_value.strip()) > len(current_value.strip())
        
        # List comparison (more items is more detailed)
        if isinstance(new_value, list) and isinstance(current_value, list):
            return len(new_value) > len(current_value)
        
        # Dict comparison (more keys is more detailed)
        if isinstance(new_value, dict) and isinstance(current_value, dict):
            return len(new_value) > len(current_value)
        
        # Default: prefer new value if it's different
        return new_value != current_value
    
    def _should_generate_complete_fingerprint(self, conversation_state: Dict[str, Any]) -> bool:
        """Determine if we should generate complete fingerprint instead of incremental."""
        
        # Check if fingerprint is already complete
        if conversation_state.get('fingerprint_complete', False):
            return False
        
        # Check conversation length - if very long, use complete generation
        segments = conversation_state.get('conversation_segments', [])
        if len(segments) > 8:  # More than 8 segments
            return True
        
        # REMOVED: The broken confidence < 0.3 trigger that caused false 0% → 100% jumps
        # Low confidence should drive more questions, not escape to complete generation
        
        return False
    
    def _is_fingerprint_complete(self, fingerprint_evolution: Dict[str, Any], field_summary: Optional[Dict[str, Any]] = None) -> bool:
        """Check if fingerprint is complete based on evolution data and field completion."""
        
        if not fingerprint_evolution:
            return False
        
        decision = fingerprint_evolution.get('decision', {})
        confidence_score = fingerprint_evolution.get('confidence_score', 0.0)
        
        # Use field-based completion if available
        if field_summary:
            completion_percentage = field_summary.get('completion_percentage', 0.0)
            missing_core_fields = field_summary.get('missing_core_fields', 0)
            
            # Consider complete if:
            # 1. High completion percentage (>= 80%)
            # 2. No missing core fields
            # 3. High confidence score
            field_complete = completion_percentage >= 0.8 and missing_core_fields == 0
            
            logger.debug(f"[COMPLETION] Field-based assessment: {completion_percentage:.1%} complete, {missing_core_fields} missing core fields")
            
            return field_complete and confidence_score >= 0.7
        
        # Fallback to original logic
        return (
            confidence_score >= 0.8 and 
            not decision.get('should_continue', True)
        )
    
    def _generate_evolution_cache_key(
        self,
        project_id: str,
        conversation_history: List[Dict[str, str]],
        current_fingerprint: Optional[Dict[str, Any]]
    ) -> str:
        """Generate a comprehensive cache key for evolution state.
        
        Args:
            project_id: Project identifier
            conversation_history: Current conversation messages
            current_fingerprint: Current fingerprint state
            
        Returns:
            str: Cache key that includes conversation content and fingerprint state
        """
        import hashlib
        
        # Create conversation hash from recent messages (last 5 messages for performance)
        recent_messages = conversation_history[-5:] if len(conversation_history) > 5 else conversation_history
        conversation_content = "|".join([
            f"{msg.get('role', '')}:{msg.get('content', '')}" 
            for msg in recent_messages
        ])
        conversation_hash = hashlib.sha256(conversation_content.encode('utf-8')).hexdigest()[:12]
        
        # Create fingerprint state hash
        fingerprint_state = ""
        if current_fingerprint:
            # Include confidence score and key fingerprint fields for state tracking
            confidence = current_fingerprint.get('confidence_score', 0.0)
            fingerprint_fields = current_fingerprint.get('fingerprint', {})
            # Create a stable representation of fingerprint state
            fingerprint_state = f"{confidence:.2f}_{len(fingerprint_fields)}"
            # Include first few field keys for uniqueness
            field_keys = sorted(fingerprint_fields.keys())[:3]
            fingerprint_state += f"_{'_'.join(field_keys)}"
        
        fingerprint_hash = hashlib.sha256(fingerprint_state.encode('utf-8')).hexdigest()[:8]
        
        # Combine all components into cache key
        cache_key = f"evolution:{project_id}:conv_{conversation_hash}:fp_{fingerprint_hash}"
        
        logger.debug(f"[CACHE_KEY] Generated key components - conv_hash: {conversation_hash}, fp_hash: {fingerprint_hash}")
        return cache_key
    
    async def _get_cached_evolution_by_key(self, cache_key: str) -> Optional[Dict[str, Any]]:
        """Get cached evolution state using custom cache key.
        
        Args:
            cache_key: Custom cache key
            
        Returns:
            dict: Cached evolution data or None if not found
        """
        try:
            # Use the existing Redis client functions with custom key
            from app.rate_limiter.redis_client import _get_cache_entry
            
            cached_data = await _get_cache_entry(cache_key)
            if cached_data:
                logger.debug(f"[REDIS] Cache hit for evolution key: {cache_key[:50]}...")
                return cached_data
            else:
                logger.debug(f"[REDIS] Cache miss for evolution key: {cache_key[:50]}...")
                return None
                
        except Exception as e:
            logger.warning(f"[REDIS] Error retrieving cached evolution: {str(e)}")
            return None
    
    async def _cache_evolution_by_key(self, cache_key: str, evolution_data: Dict[str, Any]) -> bool:
        """Cache evolution state using custom cache key.
        
        Args:
            cache_key: Custom cache key
            evolution_data: Evolution data to cache
            
        Returns:
            bool: True if successfully cached, False otherwise
        """
        try:
            # Use the existing Redis client functions with custom key
            from app.rate_limiter.redis_client import _store_cache_entry, EVOLUTION_STATE_CACHE_TTL
            
            success = await _store_cache_entry(cache_key, evolution_data, EVOLUTION_STATE_CACHE_TTL)
            if success:
                logger.debug(f"[REDIS] Successfully cached evolution with key: {cache_key[:50]}...")
            else:
                logger.warning(f"[REDIS] Failed to cache evolution with key: {cache_key[:50]}...")
            return success
            
        except Exception as e:
            logger.warning(f"[REDIS] Error caching evolution: {str(e)}")
            return False
    
    def _is_evolution_cache_valid(
        self, 
        cached_evolution: Dict[str, Any], 
        conversation_history: List[Dict[str, str]],
        current_fingerprint: Optional[Dict[str, Any]]
    ) -> bool:
        """Check if cached evolution is still valid for current conversation and fingerprint state."""
        
        # Check timestamp validity (within 10 minutes for evolution state)
        cached_timestamp = cached_evolution.get('metadata', {}).get('generated_at')
        if not cached_timestamp:
            logger.debug("[CACHE_VALID] No timestamp in cached evolution")
            return False
        
        try:
            cached_time = datetime.fromisoformat(cached_timestamp.replace('Z', '+00:00'))
            current_time = datetime.now()
            time_diff = (current_time - cached_time).total_seconds()
            
            # Evolution state cache is valid for 10 minutes
            if time_diff > 600:  # 10 minutes
                logger.debug(f"[CACHE_VALID] Cache expired (age: {time_diff:.1f}s)")
                return False
                
        except Exception as e:
            logger.warning(f"[CACHE_VALID] Error parsing timestamp: {str(e)}")
            return False
        
        # Check if conversation has changed significantly
        cached_conversation_hash = cached_evolution.get('metadata', {}).get('conversation_hash')
        if cached_conversation_hash:
            # Generate current conversation hash
            current_cache_key = self._generate_evolution_cache_key(
                cached_evolution.get('metadata', {}).get('project_id', ''),
                conversation_history,
                current_fingerprint
            )
            current_conv_hash = current_cache_key.split(':conv_')[1].split(':fp_')[0] if ':conv_' in current_cache_key else ""
            
            if cached_conversation_hash != current_conv_hash:
                logger.debug(f"[CACHE_VALID] Conversation changed - cached: {cached_conversation_hash[:8]}..., current: {current_conv_hash[:8]}...")
                return False
        
        # Check if fingerprint state has changed significantly
        cached_fingerprint_state = cached_evolution.get('metadata', {}).get('fingerprint_state_hash')
        if cached_fingerprint_state and current_fingerprint:
            # Generate current fingerprint state hash
            current_confidence = current_fingerprint.get('confidence_score', 0.0)
            current_fields = current_fingerprint.get('fingerprint', {})
            current_state = f"{current_confidence:.2f}_{len(current_fields)}"
            field_keys = sorted(current_fields.keys())[:3]
            current_state += f"_{'_'.join(field_keys)}"
            
            import hashlib
            current_fp_hash = hashlib.sha256(current_state.encode('utf-8')).hexdigest()[:8]
            
            if cached_fingerprint_state != current_fp_hash:
                logger.debug(f"[CACHE_VALID] Fingerprint state changed - cached: {cached_fingerprint_state}, current: {current_fp_hash}")
                return False
        
        logger.debug("[CACHE_VALID] Cache is valid")
        return True
    
    async def _clear_evolution_cache_for_project(self, project_id: str) -> int:
        """Clear all evolution cache entries for a specific project using pattern matching.
        
        Args:
            project_id: Project identifier
            
        Returns:
            int: Number of cache entries cleared
        """
        try:
            from app.rate_limiter.redis_client import get_redis_client, execute_with_retry
            
            redis_client = await get_redis_client()
            if not redis_client:
                logger.warning("[REDIS] Cannot clear evolution cache - Redis client not available")
                return 0
            
            async def _clear_operation(client):
                # Pattern match for evolution cache keys for this project
                pattern = f"evolution:{project_id}:*"
                keys = await client.keys(pattern)
                
                if keys:
                    deleted_count = await client.delete(*keys)
                    logger.debug(f"[REDIS] Cleared {deleted_count} evolution cache entries for project {project_id}")
                    return deleted_count
                else:
                    logger.debug(f"[REDIS] No evolution cache entries found for project {project_id}")
                    return 0
            
            cleared_count = await execute_with_retry(_clear_operation, redis_client, max_retries=2)
            return cleared_count or 0
            
        except Exception as e:
            logger.warning(f"[REDIS] Error clearing evolution cache for project {project_id}: {str(e)}")
            return 0
    
    async def _handle_error_response(self, error_message: str, user_id: str, project_id: str) -> Dict[str, Any]:
        """Handle error responses with fallback."""
        
        logger.error(f"Error in orchestrator: {error_message}")
        
        return {
            "success": False,
            "response": "I apologize, but I'm having trouble processing your request right now. Please try again in a moment.",
            "error": error_message,
            "fingerprint_state": {
                "current_fingerprint": None,
                "is_complete": False,
                "confidence_score": 0.0,
                "missing_areas": []
            },
            "conversation_state": {
                "fingerprint_complete": False,
                "error_occurred": True
            },
            "metadata": {
                "workflow_type": "error_fallback",
                "generated_at": datetime.now().isoformat(),
                "user_id": user_id,
                "project_id": project_id
            }
        }
    
    async def clear_conversation_cache(self, user_id: str, project_id: str) -> bool:
        """Clear all cached data for a conversation."""
        
        try:
            conversation_id = f"{user_id}_{project_id}"
            logger.info(f"[REDIS] Clearing all caches for conversation: {conversation_id}")
            
            # Clear conversation state cache
            await invalidate_conversation_cache(conversation_id)
            logger.debug(f"[REDIS] Cleared conversation state cache: {conversation_id}")
            
            # Clear evolution state cache using pattern matching for new cache keys
            await self._clear_evolution_cache_for_project(project_id)
            logger.debug(f"[REDIS] Cleared evolution state cache for project: {project_id}")
            
            # Clear agent response caches
            await invalidate_agent_responses("project_discovery")
            logger.debug("[REDIS] Cleared agent response caches")
            
            logger.info(f"[REDIS] Successfully cleared all caches for conversation {conversation_id}")
            return True
            
        except Exception as e:
            logger.error(f"[REDIS] Failed to clear conversation cache: {str(e)}")
            return False
    
    async def get_conversation_status(self, user_id: str, project_id: str) -> Dict[str, Any]:
        """Get current status of a conversation."""
        
        try:
            conversation_id = f"{user_id}_{project_id}"
            conversation_state = await get_cached_conversation_state(conversation_id)
            
            if not conversation_state:
                return {
                    "exists": False,
                    "status": "not_found"
                }
            
            current_fingerprint = conversation_state.get('current_fingerprint')
            confidence_score = current_fingerprint.get('confidence_score', 0.0) if current_fingerprint else 0.0
            missing_areas = current_fingerprint.get('decision', {}).get('missing_areas', []) if current_fingerprint else []
            confidence_history = conversation_state.get('confidence_history', [])
            
            return {
                "exists": True,
                "status": "active",
                "fingerprint_complete": conversation_state.get('fingerprint_complete', False),
                "confidence_score": confidence_score,
                "missing_areas": missing_areas,
                "conversation_segments": len(conversation_state.get('conversation_segments', [])),
                "confidence_history": confidence_history,
                "confidence_history_count": len(confidence_history),
                "last_updated": conversation_state.get('last_updated'),
                "project_name": conversation_state.get('project_name', '')
            }
            
        except Exception as e:
            logger.error(f"Failed to get conversation status: {str(e)}")
            return {
                "exists": False,
                "status": "error",
                "error": str(e)
            }


# Create a global instance for easy access
project_discovery_orchestrator = ProjectDiscoveryOrchestrator()


# Convenience functions for external use
async def process_project_discovery_message(
    user_message: str,
    user_id: str,
    project_id: str,
    conversation_history: List[Dict[str, str]],
    project_name: str = "",
    project_description: Optional[str] = None,
    user_context: Optional[Dict[str, Any]] = None,
    force_fingerprint_generation: bool = False
) -> Dict[str, Any]:
    """
    Convenience function to process a project discovery message.
    
    Args:
        user_message: The user's message
        user_id: User identifier
        project_id: Project identifier
        conversation_history: Previous conversation messages
        project_name: Name of the project
        project_description: Optional project description
        user_context: Additional user context
        force_fingerprint_generation: Force complete fingerprint generation
        
    Returns:
        Dict containing response, fingerprint state, and metadata
    """
    return await project_discovery_orchestrator.process_message(
        user_message=user_message,
        user_id=user_id,
        project_id=project_id,
        conversation_history=conversation_history,
        project_name=project_name,
        project_description=project_description,
        user_context=user_context,
        force_fingerprint_generation=force_fingerprint_generation
    )


async def clear_project_discovery_cache(user_id: str, project_id: str) -> bool:
    """
    Convenience function to clear project discovery cache.
    
    Args:
        user_id: User identifier
        project_id: Project identifier
        
    Returns:
        bool: True if successful, False otherwise
    """
    return await project_discovery_orchestrator.clear_conversation_cache(user_id, project_id)


async def get_project_discovery_status(user_id: str, project_id: str) -> Dict[str, Any]:
    """
    Convenience function to get project discovery status.
    
    Args:
        user_id: User identifier
        project_id: Project identifier
        
    Returns:
        Dict containing conversation status information
    """
    return await project_discovery_orchestrator.get_conversation_status(user_id, project_id)
