"""
Constellation Manager Agent (Agent 2)

This agent reads fingerprint data from Convex and generates constellation state
for the frontend. It manages the visual representation of the 29 fingerprint fields.
"""

import logging
from typing import Dict, List, Optional, Any
from app.convex_toolkit.api.fingerprint_convex import get_fingerprint_convex

logger = logging.getLogger(__name__)

class fingerprint_canvas_agent:
    """
    Agent 2: Reads from Convex and generates constellation state for frontend.
    
    Responsibilities:
    - Read fingerprint data from Convex
    - Generate constellation state for frontend
    - Calculate completion percentage
    - Create visual representation of field states
    """
    
    def __init__(self):
        self.all_fields = self._load_all_fields()
        self.field_dependencies = self._load_field_dependencies()
    
    def _load_all_fields(self) -> List[str]:
        """
        Load all 29 fingerprint fields in order.
        """
        return [
            # Core Identity Fields
            "name", "description",
            
            # AI-Discovered Project Nature
            "domain", "complexity_level", "collaboration_style", "time_horizon", 
            "primary_pattern", "working_style",
            
            # AI-Generated Project Archetype
            "decision_making", "energy_patterns",
            
            # Intentions
            "core_intention", "success_vision", "value_creation", "personal_growth",
            
            # Dynamic Timeline
            "natural_rhythm", "flexibility_preference",
            
            # Output Desires
            "tangible_deliverables", "intangible_benefits", "measurement_approach", 
            "sharing_intention",
            
            # Interface Preferences
            "cognitive_load_preference", "information_density", "motivation_style", 
            "feedback_frequency",
            
            # Evolution Intelligence
            "learning_sensitivity", "stability_zones", "growth_edges",
            
            # AI Agent Coordination
            "morning_persona", "evening_persona",
            
            # AI Prompt Generation
            "base_personality", "project_voice", "question_generation_style", 
            "suggestion_approach", "clarification_method",
            
            # Contextual Awareness
            "user_constraints", "external_dependencies", "support_systems", 
            "potential_obstacles"
        ]
    
    def _load_field_dependencies(self) -> Dict[str, List[str]]:
        """
        Load field dependencies based on the FINGERPRINT_CONNECTIONS from AmbientFingerprintCanvas.
        """
        return {
            # Foundation Layer
            "name": [],
            "description": [],
            
            # Domain Layer
            "domain": ["name"],
            "core_intention": ["description"],
            
            # Nature Field Internal Dependencies
            "complexity_level": ["domain"],
            "collaboration_style": ["domain"],
            "time_horizon": ["domain"],
            "primary_pattern": ["collaboration_style"],
            "working_style": ["collaboration_style"],
            
            # Archetype to Intentions Flow
            "decision_making": ["primary_pattern"],
            "energy_patterns": ["working_style"],
            "success_vision": ["decision_making", "core_intention"],
            "value_creation": ["success_vision"],
            
            # Timeline to Outputs Flow
            "natural_rhythm": ["energy_patterns", "time_horizon"],
            "flexibility_preference": ["natural_rhythm"],
            "feedback_frequency": ["natural_rhythm"],
            "measurement_approach": ["flexibility_preference"],
            
            # Outputs Internal Flow
            "tangible_deliverables": ["value_creation"],
            "intangible_benefits": ["tangible_deliverables"],
            "sharing_intention": ["measurement_approach"],
            
            # Interface Preferences Chain
            "cognitive_load_preference": ["complexity_level"],
            "information_density": ["cognitive_load_preference"],
            "motivation_style": ["energy_patterns"],
            
            # Evolution Connections
            "learning_sensitivity": ["flexibility_preference"],
            "stability_zones": ["learning_sensitivity"],
            "growth_edges": ["stability_zones"],
            
            # Agent Coordination
            "morning_persona": ["energy_patterns"],
            "evening_persona": ["natural_rhythm"],
            
            # Prompt Generation Chain
            "base_personality": ["primary_pattern"],
            "project_voice": ["base_personality"],
            "question_generation_style": ["project_voice"],
            "suggestion_approach": ["question_generation_style"],
            "clarification_method": ["suggestion_approach"],
            
            # Context Awareness Chain
            "user_constraints": ["core_intention"],
            "support_systems": ["user_constraints"],
            "external_dependencies": ["support_systems"],
            "potential_obstacles": ["external_dependencies"]
        }
    
    async def update_constellation(
        self, 
        fingerprint_id: str, 
        user_id: str
    ) -> Dict[str, Any]:
        """
        Read from Convex and generate constellation state for frontend.
        
        Args:
            fingerprint_id: The fingerprint ID to read
            user_id: The user ID for ownership validation
            
        Returns:
            dict: Constellation state, completion data, and ready fields for Agent 1
        """
        try:
            # 1. Read from Convex (ONLY Agent 2 reads)
            fingerprint = await get_fingerprint_convex(fingerprint_id, user_id)
            
            if not fingerprint:
                logger.warning(f"Fingerprint {fingerprint_id} not found")
                return self._create_empty_constellation_state()
            
            # 2. Generate constellation state
            constellation_state = self._create_constellation_state(fingerprint)
            
            # 3. Calculate completion
            completion_percentage = self._calculate_completion(fingerprint)
            
            # 4. Get prioritized ready fields for Agent 1 feedback
            ready_fields = self._get_prioritized_ready_fields(fingerprint)
            
            logger.info(f"Generated constellation state with {completion_percentage:.1f}% completion, {len(ready_fields)} ready fields")
            
            return {
                "constellation_state": constellation_state,
                "completion_percentage": completion_percentage,
                "fingerprint_data": fingerprint,
                "ready_fields": ready_fields  # NEW: Feedback for Agent 1
            }
            
        except Exception as e:
            logger.error(f"Error updating constellation: {e}")
            return self._create_empty_constellation_state()
    
    def _create_constellation_state(self, fingerprint: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create constellation state for frontend based on fingerprint data.
        
        Args:
            fingerprint: The fingerprint data from Convex
            
        Returns:
            dict: Constellation state with node information
        """
        nodes = []
        
        for field_name in self.all_fields:
            # Determine field state based on data availability and dependencies
            field_state = self._determine_field_state(field_name, fingerprint)
            
            # Get field value
            field_value = fingerprint.get(field_name, "")
            
            # Create node for this field
            node = {
                "field_name": field_name,
                "label": self._get_field_label(field_name),
                "value": field_value,
                "state": field_state,
                "confidence": self._calculate_field_confidence(field_name, fingerprint),
                "last_updated": fingerprint.get("updatedAt", fingerprint.get("created_at", 0)),
                "dependencies": self.field_dependencies.get(field_name, [])
            }
            
            nodes.append(node)
        
        return {
            "nodes": nodes,
            "total_fields": len(self.all_fields),
            "completed_fields": len([n for n in nodes if n["state"] == "completed"]),
            "discovered_fields": len([n for n in nodes if n["state"] in ["discovered", "completed"]]),
            "last_updated": fingerprint.get("updatedAt", fingerprint.get("created_at", 0))
        }
    
    def _determine_field_state(self, field_name: str, fingerprint: Dict[str, Any]) -> str:
        """
        Determine the state of a field based on data availability and dependencies.
        
        Args:
            field_name: The field name to check
            fingerprint: The fingerprint data
            
        Returns:
            str: Field state ("unknown", "ready", "discovered", "completed")
        """
        field_value = fingerprint.get(field_name, "")
        
        # Check if field has meaningful data
        has_data = field_value and str(field_value).strip() and str(field_value).strip() != ""
        
        if not has_data:
            # Check if dependencies are met
            dependencies = self.field_dependencies.get(field_name, [])
            if not dependencies:
                return "ready"  # No dependencies, ready to discover
            else:
                # Check if all dependencies are completed
                deps_completed = all(
                    fingerprint.get(dep, "") and str(fingerprint.get(dep, "")).strip()
                    for dep in dependencies
                )
                return "ready" if deps_completed else "unknown"
        
        # Field has data
        if len(str(field_value).strip()) > 10:  # Substantial content
            return "completed"
        else:
            return "discovered"
    
    def _get_field_label(self, field_name: str) -> str:
        """
        Get human-readable label for a field.
        
        Args:
            field_name: The field name
            
        Returns:
            str: Human-readable label
        """
        labels = {
            "name": "Project Name",
            "description": "Description",
            "domain": "Domain",
            "complexity_level": "Complexity Level",
            "collaboration_style": "Collaboration Style",
            "time_horizon": "Time Horizon",
            "primary_pattern": "Primary Pattern",
            "working_style": "Working Style",
            "decision_making": "Decision Making",
            "energy_patterns": "Energy Patterns",
            "core_intention": "Core Intention",
            "success_vision": "Success Vision",
            "value_creation": "Value Creation",
            "personal_growth": "Personal Growth",
            "natural_rhythm": "Natural Rhythm",
            "flexibility_preference": "Flexibility Preference",
            "tangible_deliverables": "Tangible Deliverables",
            "intangible_benefits": "Intangible Benefits",
            "measurement_approach": "Measurement Approach",
            "sharing_intention": "Sharing Intention",
            "cognitive_load_preference": "Cognitive Load Preference",
            "information_density": "Information Density",
            "motivation_style": "Motivation Style",
            "feedback_frequency": "Feedback Frequency",
            "learning_sensitivity": "Learning Sensitivity",
            "stability_zones": "Stability Zones",
            "growth_edges": "Growth Edges",
            "morning_persona": "Morning Persona",
            "evening_persona": "Evening Persona",
            "base_personality": "Base Personality",
            "project_voice": "Project Voice",
            "question_generation_style": "Question Generation Style",
            "suggestion_approach": "Suggestion Approach",
            "clarification_method": "Clarification Method",
            "user_constraints": "User Constraints",
            "external_dependencies": "External Dependencies",
            "support_systems": "Support Systems",
            "potential_obstacles": "Potential Obstacles"
        }
        return labels.get(field_name, field_name.replace("_", " ").title())
    
    def _calculate_field_confidence(self, field_name: str, fingerprint: Dict[str, Any]) -> float:
        """
        Calculate confidence score for a field based on data quality.
        
        Args:
            field_name: The field name
            fingerprint: The fingerprint data
            
        Returns:
            float: Confidence score (0-1)
        """
        field_value = fingerprint.get(field_name, "")
        
        if not field_value or not str(field_value).strip():
            return 0.0
        
        value_str = str(field_value).strip()
        
        # Base confidence on value length and completeness
        if len(value_str) < 5:
            return 0.3
        elif len(value_str) < 20:
            return 0.6
        elif len(value_str) < 50:
            return 0.8
        else:
            return 1.0
    
    def _calculate_completion(self, fingerprint: Dict[str, Any]) -> float:
        """
        Calculate completion percentage based on fingerprint data.
        
        Args:
            fingerprint: The fingerprint data
            
        Returns:
            float: Completion percentage (0-100)
        """
        completed_fields = 0
        total_fields = len(self.all_fields)
        
        for field_name in self.all_fields:
            field_value = fingerprint.get(field_name, "")
            if field_value and str(field_value).strip() and len(str(field_value).strip()) > 5:
                completed_fields += 1
        
        return (completed_fields / total_fields) * 100
    
    def _get_prioritized_ready_fields(self, fingerprint: Dict[str, Any]) -> List[str]:
        """
        Get prioritized list of fields that are ready to be discovered.
        This provides feedback to Agent 1 about what to ask next.
        
        Args:
            fingerprint: The fingerprint data from Convex
            
        Returns:
            list: Prioritized list of field names ready for discovery
        """
        ready_fields = []
        
        # Core fields first (highest priority)
        core_fields = ["name", "description", "domain", "core_intention"]
        for field in core_fields:
            if self._is_field_ready_for_discovery(field, fingerprint):
                ready_fields.append(field)
        
        # High-impact fields second
        high_impact_fields = ["complexity_level", "collaboration_style", "time_horizon", "primary_pattern"]
        for field in high_impact_fields:
            if self._is_field_ready_for_discovery(field, fingerprint) and field not in ready_fields:
                ready_fields.append(field)
        
        # Intentions and outputs third
        intention_fields = ["success_vision", "value_creation", "personal_growth"]
        for field in intention_fields:
            if self._is_field_ready_for_discovery(field, fingerprint) and field not in ready_fields:
                ready_fields.append(field)
        
        # Timeline and working style fourth
        timeline_fields = ["natural_rhythm", "flexibility_preference", "working_style"]
        for field in timeline_fields:
            if self._is_field_ready_for_discovery(field, fingerprint) and field not in ready_fields:
                ready_fields.append(field)
        
        # Output fields fifth
        output_fields = ["tangible_deliverables", "intangible_benefits", "measurement_approach", "sharing_intention"]
        for field in output_fields:
            if self._is_field_ready_for_discovery(field, fingerprint) and field not in ready_fields:
                ready_fields.append(field)
        
        # Interface preferences sixth
        interface_fields = ["cognitive_load_preference", "information_density", "motivation_style", "feedback_frequency"]
        for field in interface_fields:
            if self._is_field_ready_for_discovery(field, fingerprint) and field not in ready_fields:
                ready_fields.append(field)
        
        # Evolution and context fields last
        remaining_fields = [field for field in self.all_fields if field not in ready_fields]
        for field in remaining_fields:
            if self._is_field_ready_for_discovery(field, fingerprint):
                ready_fields.append(field)
        
        return ready_fields
    
    def _is_field_ready_for_discovery(self, field_name: str, fingerprint: Dict[str, Any]) -> bool:
        """
        Check if a field is ready to be discovered based on dependencies and current state.
        
        Args:
            field_name: The field name to check
            fingerprint: The fingerprint data
            
        Returns:
            bool: True if field is ready for discovery
        """
        # Check if field already has data
        field_value = fingerprint.get(field_name, "")
        if field_value and str(field_value).strip() and len(str(field_value).strip()) > 5:
            return False  # Already has substantial data
        
        # Check dependencies
        dependencies = self.field_dependencies.get(field_name, [])
        if not dependencies:
            return True  # No dependencies, ready to discover
        
        # Check if all dependencies are completed
        for dep in dependencies:
            dep_value = fingerprint.get(dep, "")
            if not dep_value or not str(dep_value).strip() or len(str(dep_value).strip()) <= 5:
                return False  # Dependency not met
        
        return True  # All dependencies met, ready to discover

    def _create_empty_constellation_state(self) -> Dict[str, Any]:
        """
        Create empty constellation state when no fingerprint data is available.
        
        Returns:
            dict: Empty constellation state
        """
        return {
            "constellation_state": {
                "nodes": [],
                "total_fields": len(self.all_fields),
                "completed_fields": 0,
                "discovered_fields": 0,
                "last_updated": 0
            },
            "completion_percentage": 0.0,
            "fingerprint_data": None,
            "ready_fields": []  # NEW: Empty ready fields list
        }
