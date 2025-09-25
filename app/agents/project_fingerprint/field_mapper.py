"""
Project Fingerprint Field Mapper

This module provides field completion tracking for the project fingerprint system.
It analyzes conversation content and maps it to specific fields in the ProjectFingerprintResponse model,
providing field-based confidence scoring instead of arbitrary confidence values.

Integrates with the existing ProjectDiscoveryOrchestrator and uses the established agent infrastructure.
"""

from typing import Dict, List, Any, Optional, Set
import json
import logging
from datetime import datetime
import inspect
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts
from .agent import ProjectFingerprintResponse

logger = logging.getLogger(__name__)


class FieldCompletionStatus:
    """Enum-like class for field completion statuses."""
    EMPTY = "empty"           # No information available
    PARTIAL = "partial"       # Some information, but incomplete
    COMPLETE = "complete"     # Sufficient information for the field


class ProjectFingerprintFieldMapper:
    """
    Maps conversation content to ProjectFingerprintResponse fields and tracks completion status.
    
    Uses the existing agent infrastructure and integrates with the ProjectDiscoveryOrchestrator
    to provide field-based confidence scoring instead of arbitrary values.
    """
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        # Dynamically extract all fields from ProjectFingerprintResponse model
        self.fingerprint_fields = self._extract_fingerprint_fields()
        
        # Core fields that are most important for basic project understanding
        self.core_fields = {
            'name', 'description', 'domain', 'complexity_level', 'time_horizon',
            'core_intention', 'working_style', 'energy_patterns', 'collaboration_style'
        }
        
        # Fields that can be completed with simple information
        self.simple_fields = {
            'name', 'description', 'domain', 'complexity_level', 'collaboration_style',
            'time_horizon', 'primary_pattern', 'decision_making', 'energy_patterns',
            'core_intention', 'success_vision', 'value_creation', 'natural_rhythm',
            'flexibility_preference', 'measurement_approach', 'sharing_intention',
            'cognitive_load_preference', 'information_density', 'feedback_frequency',
            'learning_sensitivity', 'base_personality', 'project_voice',
            'question_generation_style', 'suggestion_approach', 'clarification_method'
        }
        
        # Complex fields that require more detailed information
        self.complex_fields = set(self.fingerprint_fields) - self.simple_fields
        
        # Create field analysis agent
        self._field_analysis_agent = self._create_field_analysis_agent()
        
        logger.info(f"Field mapper initialized with {len(self.fingerprint_fields)} fields")
        logger.debug(f"Core fields: {len(self.core_fields)}, Simple fields: {len(self.simple_fields)}, Complex fields: {len(self.complex_fields)}")
    
    def _extract_fingerprint_fields(self) -> Set[str]:
        """Dynamically extract all field names from ProjectFingerprintResponse model."""
        fields = set()
        
        # Get all fields from the Pydantic model
        for field_name, field_info in ProjectFingerprintResponse.model_fields.items():
            fields.add(field_name)
        
        return fields
    
    def _create_field_analysis_agent(self) -> Agent:
        """Create agent for analyzing conversation and mapping fields."""
        try:
            client = get_gemini_flash_client()
            
            # Use existing prompt loading system
            prompts = load_prompts(type="field_mapper_analysis")
            
            return Agent(
                name="Field Analysis Agent",
                model=Gemini(
                    id="gemini-2.0-flash",
                    vertexai=True,
                    project_id=GOOGLE_PROJECT_ID,
                    location=GOOGLE_LOCATION,
                    client=client
                ),
                description=prompts.get('description', "Analyzes conversation to identify completed project fingerprint fields."),
                instructions=prompts.get('instructions', "Extract field completion status from conversation content."),
                debug_mode=True
            )
        except Exception as e:
            self.logger.warning(f"Could not create field analysis agent: {e}")
            return None
    
    async def analyze_conversation_fields(
        self, 
        conversation_history: List[Dict[str, str]],
        current_fingerprint: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Dict[str, Any]]:
        """
        Analyze conversation and return field completion status for each field.
        
        Args:
            conversation_history: List of conversation messages
            current_fingerprint: Current fingerprint state to build upon
            
        Returns:
            Dict mapping field names to completion status and information
        """
        try:
            # Prepare conversation text for analysis
            conversation_text = self._prepare_conversation_text(conversation_history)
            
            # Get current field states if fingerprint exists
            current_field_states = {}
            if current_fingerprint:
                current_field_states = self._extract_current_field_states(current_fingerprint)
            
            # Analyze fields using AI agent
            field_analysis = await self._analyze_fields_with_agent(conversation_text, current_field_states)
            
            # Merge with current states
            final_field_states = self._merge_field_analysis(current_field_states, field_analysis)
            
            self.logger.info(f"Field analysis completed: {len([f for f, state in final_field_states.items() if state['status'] != FieldCompletionStatus.EMPTY])} fields have information")
            
            return final_field_states
            
        except Exception as e:
            self.logger.error(f"Field analysis failed: {e}")
            # Return empty states for all fields on failure
            return {field: {
                'status': FieldCompletionStatus.EMPTY,
                'confidence': 0.0,
                'information': None,
                'last_updated': datetime.now().isoformat()
            } for field in self.fingerprint_fields}
    
    def _prepare_conversation_text(self, conversation_history: List[Dict[str, str]]) -> str:
        """Prepare conversation text for analysis."""
        # Take last 10 messages to focus on recent context
        recent_messages = conversation_history[-10:] if len(conversation_history) > 10 else conversation_history
        
        conversation_lines = []
        for msg in recent_messages:
            role = msg.get('role', 'unknown')
            content = msg.get('content', '')
            if content.strip():
                conversation_lines.append(f"{role}: {content}")
        
        return "\n".join(conversation_lines)
    
    def _extract_current_field_states(self, current_fingerprint: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        """Extract current field states from existing fingerprint."""
        field_states = {}
        
        # Get the actual fingerprint data
        fingerprint_data = current_fingerprint.get('fingerprint', {})
        
        for field_name in self.fingerprint_fields:
            field_value = fingerprint_data.get(field_name)
            
            if field_value is None or field_value == "" or field_value == []:
                field_states[field_name] = {
                    'status': FieldCompletionStatus.EMPTY,
                    'confidence': 0.0,
                    'information': None,
                    'last_updated': current_fingerprint.get('last_updated', datetime.now().isoformat())
                }
            elif isinstance(field_value, list) and len(field_value) == 0:
                field_states[field_name] = {
                    'status': FieldCompletionStatus.EMPTY,
                    'confidence': 0.0,
                    'information': None,
                    'last_updated': current_fingerprint.get('last_updated', datetime.now().isoformat())
                }
            else:
                # Field has some information
                confidence = self._calculate_field_confidence(field_name, field_value)
                field_states[field_name] = {
                    'status': FieldCompletionStatus.COMPLETE if confidence >= 0.7 else FieldCompletionStatus.PARTIAL,
                    'confidence': confidence,
                    'information': field_value,
                    'last_updated': current_fingerprint.get('last_updated', datetime.now().isoformat())
                }
        
        return field_states
    
    def _calculate_field_confidence(self, field_name: str, field_value: Any) -> float:
        """Calculate confidence score for a specific field value."""
        if not field_value:
            return 0.0
        
        # String fields: length-based confidence
        if isinstance(field_value, str):
            if len(field_value.strip()) < 10:
                return 0.3
            elif len(field_value.strip()) < 50:
                return 0.6
            else:
                return 0.9
        
        # List fields: item count and quality
        elif isinstance(field_value, list):
            if len(field_value) == 0:
                return 0.0
            elif len(field_value) == 1:
                return 0.5
            elif len(field_value) >= 3:
                return 0.8
            else:
                return 0.6
        
        # Numeric fields: range-based confidence
        elif isinstance(field_value, (int, float)):
            if field_name == 'complexity_level':
                return 0.8 if 1 <= field_value <= 10 else 0.4
            elif field_name == 'learning_sensitivity':
                return 0.8 if 1 <= field_value <= 10 else 0.4
            else:
                return 0.7
        
        # Dict/object fields: key-based confidence
        elif isinstance(field_value, dict):
            required_keys = self._get_required_keys_for_complex_field(field_name)
            if required_keys:
                present_keys = set(field_value.keys())
                completion_ratio = len(present_keys.intersection(required_keys)) / len(required_keys)
                return min(0.9, completion_ratio + 0.3)
            else:
                return 0.6 if field_value else 0.0
        
        return 0.5  # Default confidence
    
    def _get_required_keys_for_complex_field(self, field_name: str) -> Set[str]:
        """Get required keys for complex fields."""
        complex_field_requirements = {
            'morning_persona': {'energy_match', 'focus_style', 'preparation_depth'},
            'evening_persona': {'reflection_approach', 'consolidation_style', 'transition_support'},
            'key_phases': {'name', 'essence', 'estimated_duration'},
            'change_triggers': {'condition_type', 'threshold', 'response_style'},
            'event_triggers': {'trigger_pattern', 'response_personality', 'coordination_rules'},
            'dynamic_dimensions': {'dimension_name', 'dimension_type', 'measurement_approach'}
        }
        return complex_field_requirements.get(field_name, set())
    
    async def _analyze_fields_with_agent(
        self, 
        conversation_text: str, 
        current_field_states: Dict[str, Dict[str, Any]]
    ) -> Dict[str, Dict[str, Any]]:
        """Use AI agent to analyze conversation and identify field completion."""
        
        if not self._field_analysis_agent:
            # Fallback: basic text analysis
            return self._basic_field_analysis(conversation_text)
        
        try:
            # Create analysis prompt
            prompt = self._create_field_analysis_prompt(conversation_text, current_field_states)
            
            # Run agent analysis
            result = self._field_analysis_agent.run(input=prompt)
            
            # Extract content from result
            if hasattr(result, 'content'):
                content = result.content
            else:
                content = str(result)
            
            # Parse JSON response
            analysis_result = json.loads(content)
            
            # Convert to field states format
            field_analysis = {}
            for field_name in self.fingerprint_fields:
                field_info = analysis_result.get(field_name, {})
                field_analysis[field_name] = {
                    'status': field_info.get('status', FieldCompletionStatus.EMPTY),
                    'confidence': float(field_info.get('confidence', 0.0)),
                    'information': field_info.get('information'),
                    'last_updated': datetime.now().isoformat()
                }
            
            return field_analysis
            
        except Exception as e:
            self.logger.error(f"Agent-based field analysis failed: {e}")
            # Fallback to basic analysis
            return self._basic_field_analysis(conversation_text)
    
    def _create_field_analysis_prompt(
        self, 
        conversation_text: str, 
        current_field_states: Dict[str, Dict[str, Any]]
    ) -> str:
        """Create prompt for field analysis agent."""
        
        # Identify fields that need attention
        empty_fields = [f for f, state in current_field_states.items() if state['status'] == FieldCompletionStatus.EMPTY]
        partial_fields = [f for f, state in current_field_states.items() if state['status'] == FieldCompletionStatus.PARTIAL]
        
        prompt_parts = [
            f"Analyze this conversation and determine which project fingerprint fields have been discussed or can be inferred:",
            f"",
            f"CONVERSATION:",
            f"{conversation_text}",
            f"",
            f"FIELDS TO ANALYZE: {', '.join(sorted(self.fingerprint_fields))}",
            f"",
            f"EMPTY FIELDS (need information): {', '.join(empty_fields[:10])}",  # Limit to avoid prompt length issues
            f"PARTIAL FIELDS (need more info): {', '.join(partial_fields[:10])}",
            f"",
            f"Return a JSON object where each field name maps to:",
            f"- status: 'empty', 'partial', or 'complete'",
            f"- confidence: 0.0 to 1.0",
            f"- information: extracted information (null if empty)",
            f"",
            f"Be conservative - only mark as 'complete' if there's substantial, actionable information.",
            f"Mark as 'partial' if there's some relevant information but more detail is needed."
        ]
        
        return "\n".join(prompt_parts)
    
    def _basic_field_analysis(self, conversation_text: str) -> Dict[str, Dict[str, Any]]:
        """Fallback basic field analysis using keyword matching."""
        field_analysis = {}
        
        # Simple keyword-based analysis for core fields
        conversation_lower = conversation_text.lower()
        
        # Core field keywords
        field_keywords = {
            'name': ['project', 'called', 'named', 'title'],
            'description': ['about', 'description', 'what', 'involves'],
            'domain': ['business', 'creative', 'academic', 'learning', 'skill'],
            'complexity_level': ['simple', 'complex', 'challenging', 'difficult', 'easy'],
            'time_horizon': ['months', 'weeks', 'days', 'timeline', 'deadline'],
            'energy_patterns': ['morning', 'night', 'evening', 'when', 'time'],
            'collaboration_style': ['solo', 'team', 'alone', 'together', 'group'],
            'core_intention': ['why', 'goal', 'purpose', 'want', 'achieve']
        }
        
        for field_name in self.fingerprint_fields:
            confidence = 0.0
            status = FieldCompletionStatus.EMPTY
            
            # Check for keywords
            if field_name in field_keywords:
                keywords = field_keywords[field_name]
                matches = sum(1 for keyword in keywords if keyword in conversation_lower)
                if matches > 0:
                    confidence = min(0.6, matches * 0.2)
                    status = FieldCompletionStatus.PARTIAL if confidence < 0.5 else FieldCompletionStatus.COMPLETE
            
            field_analysis[field_name] = {
                'status': status,
                'confidence': confidence,
                'information': None,
                'last_updated': datetime.now().isoformat()
            }
        
        return field_analysis
    
    def _merge_field_analysis(
        self, 
        current_field_states: Dict[str, Dict[str, Any]], 
        new_field_analysis: Dict[str, Dict[str, Any]]
    ) -> Dict[str, Dict[str, Any]]:
        """Merge new field analysis with current field states."""
        merged_states = {}
        
        for field_name in self.fingerprint_fields:
            current_state = current_field_states.get(field_name, {
                'status': FieldCompletionStatus.EMPTY,
                'confidence': 0.0,
                'information': None,
                'last_updated': datetime.now().isoformat()
            })
            
            new_state = new_field_analysis.get(field_name, {
                'status': FieldCompletionStatus.EMPTY,
                'confidence': 0.0,
                'information': None,
                'last_updated': datetime.now().isoformat()
            })
            
            # Merge logic: prefer higher confidence and more complete information
            if new_state['confidence'] > current_state['confidence']:
                merged_states[field_name] = new_state
            elif new_state['confidence'] == current_state['confidence']:
                # Same confidence, prefer more recent
                merged_states[field_name] = new_state if new_state['last_updated'] > current_state['last_updated'] else current_state
            else:
                merged_states[field_name] = current_state
        
        return merged_states
    
    def calculate_field_based_confidence(self, field_states: Dict[str, Dict[str, Any]]) -> float:
        """
        Calculate overall confidence based on field completion status.
        
        Uses weighted scoring where core fields have higher importance.
        """
        if not field_states:
            return 0.0
        
        total_weight = 0.0
        weighted_confidence = 0.0
        
        for field_name, field_state in field_states.items():
            # Weight fields based on importance
            if field_name in self.core_fields:
                weight = 2.0  # Core fields are twice as important
            elif field_name in self.simple_fields:
                weight = 1.0  # Normal weight
            else:
                weight = 0.5  # Complex fields are less critical for basic confidence
            
            confidence = field_state.get('confidence', 0.0)
            weighted_confidence += confidence * weight
            total_weight += weight
        
        return weighted_confidence / total_weight if total_weight > 0 else 0.0
    
    def get_missing_fields(self, field_states: Dict[str, Dict[str, Any]]) -> List[str]:
        """Get list of fields that need more information."""
        missing_fields = []
        
        for field_name, field_state in field_states.items():
            status = field_state.get('status', FieldCompletionStatus.EMPTY)
            confidence = field_state.get('confidence', 0.0)
            
            if status == FieldCompletionStatus.EMPTY or confidence < 0.5:
                missing_fields.append(field_name)
        
        # Prioritize core fields
        core_missing = [f for f in missing_fields if f in self.core_fields]
        other_missing = [f for f in missing_fields if f not in self.core_fields]
        
        return core_missing + other_missing
    
    def get_next_priority_field(self, field_states: Dict[str, Dict[str, Any]]) -> Optional[str]:
        """Get the next field that should be prioritized for information gathering."""
        missing_fields = self.get_missing_fields(field_states)
        
        if not missing_fields:
            return None
        
        # Return first missing field (prioritized by get_missing_fields)
        return missing_fields[0]
    
    def get_field_completion_summary(self, field_states: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        """Get summary of field completion status."""
        total_fields = len(self.fingerprint_fields)
        empty_count = sum(1 for state in field_states.values() if state.get('status') == FieldCompletionStatus.EMPTY)
        partial_count = sum(1 for state in field_states.values() if state.get('status') == FieldCompletionStatus.PARTIAL)
        complete_count = sum(1 for state in field_states.values() if state.get('status') == FieldCompletionStatus.COMPLETE)
        
        return {
            'total_fields': total_fields,
            'empty_fields': empty_count,
            'partial_fields': partial_count,
            'complete_fields': complete_count,
            'completion_percentage': (complete_count + partial_count * 0.5) / total_fields if total_fields > 0 else 0.0,
            'missing_core_fields': len([f for f in self.get_missing_fields(field_states) if f in self.core_fields]),
            'next_priority_field': self.get_next_priority_field(field_states)
        }


# Create global instance for easy access
project_fingerprint_field_mapper = ProjectFingerprintFieldMapper()
