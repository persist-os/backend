"""
Conversation Analyzer Agent (Agent 1)

This agent analyzes conversation messages to extract fingerprint field indicators
and writes discovered fields to Convex. It also generates questions for remaining fields.
"""

import logging
import re
from typing import Dict, List, Optional, Any
from app.convex_toolkit.api.fingerprint_convex import update_fingerprint_convex

logger = logging.getLogger(__name__)

class project_conversation_analyzer:
    """
    Agent 1: Analyzes conversation and writes discovered fields to Convex.
    
    Responsibilities:
    - Extract field indicators from user messages
    - Write discovered fields to Convex
    - Generate questions for remaining fields
    """
    
    def __init__(self):
        self.field_indicators = self._load_field_indicators()
        self.field_questions = self._load_field_questions()
    
    def _load_field_indicators(self) -> Dict[str, List[str]]:
        """
        Load keyword indicators for each of the 29 fingerprint fields.
        These keywords help identify which fields are being discussed.
        """
        return {
            # Core Identity Fields
            "name": ["name", "called", "title", "project name", "project title"],
            "description": ["description", "about", "what is", "explain", "tell me about"],
            
            # AI-Discovered Project Nature
            "domain": ["domain", "field", "industry", "category", "type of project", "area"],
            "complexity_level": ["complex", "simple", "difficult", "easy", "challenging", "level"],
            "collaboration_style": ["collaborate", "team", "solo", "work together", "alone", "group"],
            "time_horizon": ["timeline", "deadline", "when", "how long", "duration", "timeframe"],
            "primary_pattern": ["pattern", "approach", "method", "way", "style", "process"],
            "working_style": ["work style", "how I work", "working", "approach", "method"],
            
            # AI-Generated Project Archetype
            "decision_making": ["decide", "decision", "choose", "pick", "select", "judgment"],
            "energy_patterns": ["energy", "motivation", "drive", "enthusiasm", "passion"],
            
            # Intentions
            "core_intention": ["intention", "purpose", "goal", "aim", "objective", "why"],
            "success_vision": ["success", "achieve", "accomplish", "win", "victory", "triumph"],
            "value_creation": ["value", "benefit", "impact", "contribute", "help", "useful"],
            "personal_growth": ["grow", "learn", "develop", "improve", "progress", "evolve"],
            
            # Dynamic Timeline
            "natural_rhythm": ["rhythm", "pace", "speed", "tempo", "timing", "schedule"],
            "flexibility_preference": ["flexible", "rigid", "adaptable", "fixed", "change"],
            
            # Output Desires
            "tangible_deliverables": ["deliverable", "output", "result", "product", "create"],
            "intangible_benefits": ["benefit", "value", "impact", "outcome", "result"],
            "measurement_approach": ["measure", "track", "evaluate", "assess", "monitor"],
            "sharing_intention": ["share", "public", "private", "show", "reveal", "publish"],
            
            # Interface Preferences
            "cognitive_load_preference": ["load", "complexity", "simple", "detailed", "overwhelming"],
            "information_density": ["density", "information", "details", "summary", "brief"],
            "motivation_style": ["motivate", "inspire", "encourage", "drive", "push"],
            "feedback_frequency": ["feedback", "input", "response", "often", "regular"],
            
            # Evolution Intelligence
            "learning_sensitivity": ["learn", "sensitive", "adapt", "change", "evolve"],
            "stability_zones": ["stable", "consistent", "reliable", "steady", "secure"],
            "growth_edges": ["grow", "edge", "boundary", "limit", "challenge"],
            
            # AI Agent Coordination
            "morning_persona": ["morning", "start", "begin", "early", "dawn"],
            "evening_persona": ["evening", "end", "finish", "late", "night"],
            
            # AI Prompt Generation
            "base_personality": ["personality", "character", "tone", "voice", "style"],
            "project_voice": ["voice", "tone", "style", "personality", "character"],
            "question_generation_style": ["question", "ask", "inquiry", "query", "wonder"],
            "suggestion_approach": ["suggest", "recommend", "propose", "advise", "offer"],
            "clarification_method": ["clarify", "explain", "detail", "specify", "elaborate"],
            
            # Contextual Awareness
            "user_constraints": ["constraint", "limit", "restriction", "boundary", "obstacle"],
            "external_dependencies": ["depend", "rely", "external", "outside", "third party"],
            "support_systems": ["support", "help", "assist", "aid", "backup"],
            "potential_obstacles": ["obstacle", "challenge", "problem", "difficulty", "barrier"]
        }
    
    def _load_field_questions(self) -> Dict[str, str]:
        """
        Load natural questions for each fingerprint field.
        These are used to prompt users for remaining information.
        """
        return {
            "name": "What would you like to call this project?",
            "description": "Can you tell me more about what this project is about?",
            "domain": "What field or industry does this project belong to?",
            "complexity_level": "How complex do you think this project will be?",
            "collaboration_style": "Do you prefer working on this project solo or with a team?",
            "time_horizon": "What's your timeline for this project?",
            "primary_pattern": "What's your preferred approach or method for this project?",
            "working_style": "How do you like to work on projects like this?",
            "decision_making": "How do you typically make decisions for projects?",
            "energy_patterns": "What energizes you most about this project?",
            "core_intention": "What's the main purpose or goal of this project?",
            "success_vision": "What would success look like for this project?",
            "value_creation": "What value do you hope to create with this project?",
            "personal_growth": "How do you hope to grow personally through this project?",
            "natural_rhythm": "What's your natural working rhythm for projects?",
            "flexibility_preference": "How flexible do you need to be with this project?",
            "tangible_deliverables": "What specific deliverables do you want to create?",
            "intangible_benefits": "What intangible benefits do you hope to gain?",
            "measurement_approach": "How do you want to measure progress on this project?",
            "sharing_intention": "Do you plan to share this project publicly or keep it private?",
            "cognitive_load_preference": "Do you prefer simple or detailed information about this project?",
            "information_density": "How much detail do you like when discussing this project?",
            "motivation_style": "What motivates you most about this project?",
            "feedback_frequency": "How often do you like to get feedback on this project?",
            "learning_sensitivity": "How quickly do you like to learn and adapt in projects?",
            "stability_zones": "What aspects of this project need to stay stable?",
            "growth_edges": "Where do you want to push your boundaries with this project?",
            "morning_persona": "How do you like to start your work on this project?",
            "evening_persona": "How do you like to wrap up work on this project?",
            "base_personality": "What personality should I have when helping with this project?",
            "project_voice": "What tone or voice should this project have?",
            "question_generation_style": "How do you like me to ask questions about this project?",
            "suggestion_approach": "How do you like me to make suggestions for this project?",
            "clarification_method": "How do you like me to clarify things about this project?",
            "user_constraints": "What constraints or limitations do you have for this project?",
            "external_dependencies": "What external factors does this project depend on?",
            "support_systems": "What support systems do you need for this project?",
            "potential_obstacles": "What obstacles do you anticipate for this project?"
        }
    
    async def analyze_message(
        self, 
        message: str, 
        fingerprint_id: str, 
        user_id: str,
        ready_fields: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Analyze a conversation message and write discovered fields to Convex.
        
        Args:
            message: The user's message to analyze
            fingerprint_id: The fingerprint ID to update
            user_id: The user ID for ownership validation
            ready_fields: List of fields ready for discovery (feedback from Agent 2)
            
        Returns:
            dict: Analysis results including discovered fields and next question
        """
        try:
            # 1. Extract field indicators from message
            discovered_fields = self._extract_fields(message)
            
            # 2. Write to Convex (ONLY Agent 1 writes)
            if discovered_fields:
                await self._write_discovered_fields_to_convex(
                    fingerprint_id=fingerprint_id,
                    user_id=user_id,
                    discovered_fields=discovered_fields
                )
            
            # 3. Generate next question using feedback from Agent 2
            if ready_fields:
                # Use Agent 2's prioritized ready fields
                next_question = self._generate_question_for_ready_field(ready_fields)
                remaining_fields = ready_fields
            else:
                # Fallback to old logic if no feedback
                remaining_fields = self._get_remaining_fields(discovered_fields)
                next_question = self._generate_question(remaining_fields[0]) if remaining_fields else "Tell me more about your project"
            
            logger.info(f"Analyzed message, discovered {len(discovered_fields)} fields: {list(discovered_fields.keys())}")
            logger.info(f"Using {len(ready_fields) if ready_fields else 0} ready fields from Agent 2 feedback")
            
            return {
                "response": next_question,
                "discovered_fields": list(discovered_fields.keys()),
                "remaining_fields": remaining_fields,
                "completion_percentage": self._calculate_completion_percentage(discovered_fields)
            }
            
        except Exception as e:
            logger.error(f"Error analyzing message: {e}")
            return {
                "response": "I'm having trouble analyzing that. Can you tell me more about your project?",
                "discovered_fields": [],
                "remaining_fields": list(self.field_indicators.keys()),
                "completion_percentage": 0
            }
    
    def _extract_fields(self, message: str) -> Dict[str, str]:
        """
        Extract field values from message using keyword matching.
        
        Args:
            message: The user's message
            
        Returns:
            dict: Field name -> extracted value mapping
        """
        discovered_fields = {}
        message_lower = message.lower()
        
        for field_name, indicators in self.field_indicators.items():
            for indicator in indicators:
                if indicator in message_lower:
                    # Extract the value after the indicator
                    pattern = rf"{re.escape(indicator)}\s*[:.]?\s*([^.!?]*)"
                    match = re.search(pattern, message_lower)
                    if match:
                        value = match.group(1).strip()
                        if value and len(value) > 2:  # Only accept meaningful values
                            discovered_fields[field_name] = value
                            break
        
        return discovered_fields
    
    async def _write_discovered_fields_to_convex(
        self, 
        fingerprint_id: str, 
        user_id: str, 
        discovered_fields: Dict[str, str]
    ):
        """
        Write discovered field values to Convex.
        
        Args:
            fingerprint_id: The fingerprint ID to update
            user_id: The user ID for ownership validation
            discovered_fields: Field name -> value mapping
        """
        try:
            await update_fingerprint_convex(
                fingerprint_id=fingerprint_id,
                user_id=user_id,
                **discovered_fields
            )
            logger.info(f"Successfully wrote {len(discovered_fields)} fields to Convex")
        except Exception as e:
            logger.error(f"Failed to write discovered fields to Convex: {e}")
            raise
    
    def _get_remaining_fields(self, discovered_fields: Dict[str, str]) -> List[str]:
        """
        Get list of fields still needed.
        
        Args:
            discovered_fields: Fields that have been discovered
            
        Returns:
            list: List of field names still needed
        """
        all_fields = set(self.field_indicators.keys())
        discovered_set = set(discovered_fields.keys())
        remaining = list(all_fields - discovered_set)
        
        # Prioritize core fields first
        core_fields = ["name", "description", "domain", "core_intention"]
        prioritized_remaining = []
        
        # Add core fields first if they're missing
        for field in core_fields:
            if field in remaining:
                prioritized_remaining.append(field)
                remaining.remove(field)
        
        # Add remaining fields
        prioritized_remaining.extend(remaining)
        
        return prioritized_remaining
    
    def _generate_question(self, field: str) -> str:
        """
        Generate natural question for a field.
        
        Args:
            field: The field name to generate a question for
            
        Returns:
            str: Natural question for the field
        """
        return self.field_questions.get(field, f"Tell me more about {field.replace('_', ' ')}")
    
    def _generate_question_for_ready_field(self, ready_fields: List[str]) -> str:
        """
        Generate question for the highest priority ready field.
        Uses Agent 2's feedback to ask about the most important field that's ready.
        
        Args:
            ready_fields: List of fields ready for discovery (from Agent 2)
            
        Returns:
            str: Natural question for the highest priority ready field
        """
        if not ready_fields:
            return "Tell me more about your project"
        
        # Use the first field (highest priority) from Agent 2's list
        priority_field = ready_fields[0]
        return self._generate_question(priority_field)
    
    def _calculate_completion_percentage(self, discovered_fields: Dict[str, str]) -> float:
        """
        Calculate completion percentage based on discovered fields.
        
        Args:
            discovered_fields: Fields that have been discovered
            
        Returns:
            float: Completion percentage (0-100)
        """
        total_fields = len(self.field_indicators)
        discovered_count = len(discovered_fields)
        return (discovered_count / total_fields) * 100
