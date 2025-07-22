"""
Refinement Type Mapping Configuration.

Maps frontend refinement commands to backend processing instructions with 
note-type specific variations and intensity modifiers for surgical text editing.
"""

from typing import Dict, List, Optional, Union
from enum import Enum

class RefinementIntensity(str, Enum):
    """Refinement intensity levels."""
    LIGHT = "light"
    MEDIUM = "medium"
    HEAVY = "heavy"

# Core refinement type mappings with note-type specific variations
REFINEMENT_TYPE_PROMPTS = {
    # === Core Refinements ===
    "boost-clarity": {
        "base_instruction": "Make this text clearer and easier to understand by replacing ambiguous words with precise alternatives, restructuring confusing sentence patterns, and adding necessary context words where needed.",
        "note_type_variations": {
            "email_draft": "Focus on professional clarity - ensure the message is unambiguous and action-oriented for business communication.",
            "content_script": "Focus on audience comprehension - make concepts accessible and engaging for your specific viewer demographic.",
            "analytics_insight": "Focus on data clarity - ensure insights are actionable and business implications are crystal clear.",
            "collaboration_note": "Focus on project clarity - ensure roles, responsibilities, and next steps are unambiguous.",
            "reflection_journal": "Focus on personal clarity - help articulate thoughts and insights more precisely while maintaining authentic voice."
        },
        "intensity_modifiers": {
            "light": "Make minimal clarifications only where meaning is genuinely unclear.",
            "medium": "Improve clarity while preserving the natural flow and voice.",
            "heavy": "Significantly enhance clarity and comprehension while maintaining original meaning."
        }
    },
    
    "make-concise": {
        "base_instruction": "Remove redundant phrases and filler words, combine related sentences when it improves flow, and replace wordy phrases with concise alternatives while preserving all essential meaning.",
        "note_type_variations": {
            "email_draft": "Focus on business efficiency - remove unnecessary words while maintaining professional tone and complete information.",
            "content_script": "Focus on retention - eliminate filler that doesn't add value while keeping engagement and personality.",
            "task_checklist": "Focus on actionability - make each item as concise and executable as possible.",
            "idea_bank": "Focus on essence - distill ideas to their core while preserving creative energy.",
            "analytics_insight": "Focus on impact - present insights efficiently while maintaining analytical rigor."
        },
        "intensity_modifiers": {
            "light": "Remove only obvious redundancy and filler words.",
            "medium": "Streamline expression while maintaining readability and flow.",
            "heavy": "Maximize concision while ensuring no essential information is lost."
        }
    },
    
    "improve-flow": {
        "base_instruction": "Improve sentence rhythm and variety, add transitional phrases where connections are unclear, adjust sentence structure for better readability, and ensure parallel structure in lists and series.",
        "note_type_variations": {
            "content_script": "Focus on spoken flow - optimize for natural delivery and audience engagement.",
            "email_draft": "Focus on professional flow - ensure smooth, logical progression that guides reader to action.",
            "reflection_journal": "Focus on thought flow - help ideas connect naturally while maintaining personal voice.",
            "collaboration_note": "Focus on logical flow - ensure information builds coherently toward clear outcomes.",
            "analytics_insight": "Focus on analytical flow - structure insights to build compelling business narrative."
        },
        "intensity_modifiers": {
            "light": "Add minimal transitions and smooth obvious rough spots.",
            "medium": "Improve overall rhythm and connection between ideas.",
            "heavy": "Restructure for optimal flow while preserving meaning and voice."
        }
    },
    
    "add-detail": {
        "base_instruction": "Expand on key points with relevant details, examples, or explanations that enhance understanding without changing the core message or adding unnecessary complexity.",
        "note_type_variations": {
            "content_script": "Add engaging examples and relatable details that enhance audience connection.",
            "analytics_insight": "Add relevant context and implications that strengthen the business case.",
            "collaboration_note": "Add necessary context for project understanding and successful execution.",
            "idea_bank": "Add inspiring details that enhance the creative potential and execution possibilities.",
            "email_draft": "Add professional context that supports your message and builds credibility."
        },
        "intensity_modifiers": {
            "light": "Add minimal detail only where essential for understanding.",
            "medium": "Enhance with relevant details that add value without overwhelming.",
            "heavy": "Significantly expand with rich, relevant detail while maintaining focus."
        }
    },

    # === Note-Specific Refinements ===
    "professional-tone": {
        "base_instruction": "Adjust language to be more professional and business-appropriate while maintaining authenticity and clarity.",
        "note_type_variations": {
            "email_draft": "Ensure appropriate business formality, confident language, and clear action orientation.",
            "collaboration_note": "Maintain professional courtesy while being direct about expectations and boundaries.",
            "analytics_insight": "Use authoritative, data-driven language that builds confidence in recommendations.",
            "content_script": "Balance professionalism with platform authenticity and audience connection.",
            "reflection_journal": "Maintain personal voice while elevating language for potential sharing or reference."
        },
        "intensity_modifiers": {
            "light": "Remove obviously casual language while preserving natural voice.",
            "medium": "Elevate tone to consistently professional standard.",
            "heavy": "Maximize professional polish while maintaining personality and authenticity."
        }
    },
    
    "boost-engagement": {
        "base_instruction": "Enhance engagement through more dynamic language, compelling hooks, and audience-focused phrasing while preserving the core message.",
        "note_type_variations": {
            "content_script": "Optimize for platform engagement with hooks, retention elements, and audience interaction.",
            "email_draft": "Increase engagement through compelling subject line elements and action-driving language.",
            "idea_bank": "Enhance creative appeal and viral potential while maintaining authenticity.",
            "analytics_insight": "Make data insights more compelling and actionable for stakeholders.",
            "collaboration_note": "Increase buy-in through persuasive, collaborative language."
        },
        "intensity_modifiers": {
            "light": "Add subtle engagement elements without changing tone significantly.",
            "medium": "Enhance engagement while maintaining appropriate formality level.",
            "heavy": "Maximize engagement potential while preserving professionalism and authenticity."
        }
    },
    
    "set-boundaries": {
        "base_instruction": "Strengthen boundary-setting language to be clear and firm while remaining professional and respectful.",
        "note_type_variations": {
            "email_draft": "Ensure clear expectations and professional boundaries without being confrontational.",
            "collaboration_note": "Define scope, roles, and limits clearly while maintaining collaborative spirit.",
            "task_checklist": "Clarify responsibilities and limitations for each task or project element.",
            "analytics_insight": "Set clear parameters around data interpretation and recommendation scope.",
            "reflection_journal": "Articulate personal boundaries and standards more clearly for self-reference."
        },
        "intensity_modifiers": {
            "light": "Gently clarify boundaries without changing overall tone significantly.",
            "medium": "Strengthen boundary language while maintaining professional relationships.",
            "heavy": "Establish firm, clear boundaries while preserving respect and collaboration."
        }
    },

    # === Advanced Refinements ===
    "platform-optimize": {
        "base_instruction": "Optimize language and structure for the specific platform while maintaining authentic voice and core message.",
        "note_type_variations": {
            "content_script": "Adapt for platform algorithms, audience expectations, and engagement patterns.",
            "email_draft": "Optimize for email best practices including subject line impact and mobile readability.",
            "idea_bank": "Structure ideas for easy sharing and platform-specific content creation.",
            "analytics_insight": "Format for executive consumption and decision-making contexts.",
            "collaboration_note": "Optimize for team communication tools and workflow integration."
        },
        "intensity_modifiers": {
            "light": "Make subtle platform-appropriate adjustments.",
            "medium": "Optimize for platform while maintaining voice and message.",
            "heavy": "Fully adapt for platform success while preserving authenticity."
        }
    },
    
    "match-voice": {
        "base_instruction": "Align the text more closely with the author's established voice and style patterns while making requested improvements.",
        "note_type_variations": {
            "content_script": "Match creator's established personality and audience relationship style.",
            "email_draft": "Align with professional communication style and brand voice.",
            "reflection_journal": "Strengthen personal voice consistency while improving expression.",
            "collaboration_note": "Match team communication style while maintaining professional effectiveness.",
            "analytics_insight": "Align with data storytelling approach and executive communication style."
        },
        "intensity_modifiers": {
            "light": "Subtle voice alignment without major changes.",
            "medium": "Strengthen voice consistency while improving quality.",
            "heavy": "Maximize voice authenticity while achieving refinement goals."
        }
    },

    # === Grammar and Technical ===
    "fix-grammar": {
        "base_instruction": "Correct grammatical errors while preserving the author's stylistic choices and natural voice.",
        "note_type_variations": {
            "email_draft": "Ensure professional grammar standards while maintaining business communication style.",
            "content_script": "Fix errors that distract from message while preserving conversational authenticity.",
            "analytics_insight": "Ensure technical accuracy and professional presentation of data insights.",
            "collaboration_note": "Correct errors that could cause misunderstanding while preserving clarity.",
            "reflection_journal": "Fix distracting errors while maintaining personal expression and authenticity."
        },
        "intensity_modifiers": {
            "light": "Fix only obvious errors that distract from meaning.",
            "medium": "Correct grammar while preserving style and natural expression.",
            "heavy": "Achieve grammatical excellence while maintaining voice and readability."
        }
    },

    "casual-tone": {
        "base_instruction": "Make language more conversational and approachable while maintaining professionalism appropriate for the context.",
        "note_type_variations": {
            "content_script": "Enhance conversational authenticity and audience connection.",
            "email_draft": "Add warmth and approachability while maintaining business appropriateness.",
            "collaboration_note": "Foster collaborative, friendly communication while staying professional.",
            "idea_bank": "Enhance creative energy and brainstorming enthusiasm.",
            "reflection_journal": "Strengthen natural, personal expression and authentic voice."
        },
        "intensity_modifiers": {
            "light": "Add subtle conversational elements without major tone shift.",
            "medium": "Warm up language while maintaining appropriate formality.",
            "heavy": "Maximize approachability while preserving context-appropriate professionalism."
        }
    },

    # === Fallback/Unknown Type Handler ===
    "unknown-refinement": {
        "base_instruction": "Improve the text based on the context and intent while preserving the author's voice and original meaning. Focus on general quality improvements including clarity, flow, and appropriate tone.",
        "note_type_variations": {
            "email_draft": "Apply general business writing improvements - clarity, professionalism, and action orientation.",
            "content_script": "Apply general content improvements - engagement, clarity, and audience connection.",
            "analytics_insight": "Apply general analytical writing improvements - clarity, data presentation, and business relevance.",
            "collaboration_note": "Apply general collaboration improvements - clarity, professional tone, and actionable content.",
            "reflection_journal": "Apply general personal writing improvements - clarity, authentic voice, and thoughtful expression.",
            "general": "Apply general text improvements focusing on clarity, readability, and appropriate tone."
        },
        "intensity_modifiers": {
            "light": "Make minimal improvements focusing on the most obvious areas for enhancement.",
            "medium": "Apply balanced improvements across clarity, tone, and structure.",
            "heavy": "Comprehensively improve the text while maintaining original intent and voice."
        }
    }
}

# Note type specific refinement availability (includes fallback)
NOTE_TYPE_REFINEMENTS = {
    "email_draft": ["boost-clarity", "make-concise", "improve-flow", "professional-tone", "set-boundaries", "fix-grammar", "unknown-refinement"],
    "content_script": ["boost-clarity", "make-concise", "improve-flow", "boost-engagement", "platform-optimize", "match-voice", "casual-tone", "unknown-refinement"],
    "collaboration_note": ["boost-clarity", "make-concise", "improve-flow", "professional-tone", "set-boundaries", "fix-grammar", "unknown-refinement"],
    "analytics_insight": ["boost-clarity", "make-concise", "improve-flow", "add-detail", "professional-tone", "fix-grammar", "unknown-refinement"],
    "idea_bank": ["boost-clarity", "add-detail", "boost-engagement", "platform-optimize", "match-voice", "casual-tone", "unknown-refinement"],
    "task_checklist": ["boost-clarity", "make-concise", "set-boundaries", "fix-grammar", "unknown-refinement"],
    "reflection_journal": ["boost-clarity", "improve-flow", "add-detail", "match-voice", "casual-tone", "fix-grammar", "unknown-refinement"],
    "meeting_notes": ["boost-clarity", "make-concise", "improve-flow", "professional-tone", "fix-grammar", "unknown-refinement"],
    "blog_post": ["boost-clarity", "make-concise", "improve-flow", "add-detail", "boost-engagement", "match-voice", "unknown-refinement"],
    "research": ["boost-clarity", "improve-flow", "add-detail", "professional-tone", "fix-grammar", "unknown-refinement"],
    "general": ["boost-clarity", "make-concise", "improve-flow", "fix-grammar", "professional-tone", "casual-tone", "unknown-refinement"]
}

# Refinement type aliases and fallback mappings
REFINEMENT_TYPE_ALIASES = {
    # Common variations and typos
    "clarity": "boost-clarity",
    "clear": "boost-clarity",
    "clearer": "boost-clarity",
    "concise": "make-concise",
    "shorten": "make-concise",
    "shorter": "make-concise",
    "flow": "improve-flow",
    "readability": "improve-flow",
    "professional": "professional-tone",
    "formal": "professional-tone",
    "business": "professional-tone",
    "casual": "casual-tone",
    "conversational": "casual-tone",
    "friendly": "casual-tone",
    "engagement": "boost-engagement",
    "engaging": "boost-engagement",
    "grammar": "fix-grammar",
    "grammar-fix": "fix-grammar",
    "correct": "fix-grammar",
    "boundaries": "set-boundaries",
    "negotiate": "set-boundaries",
    "negotiation": "set-boundaries",
    "negotiation-sharpening": "set-boundaries",  # Handle the specific case from the error
    "voice": "match-voice",
    "style": "match-voice",
    "platform": "platform-optimize",
    "optimize": "platform-optimize",
    "details": "add-detail",
    "expand": "add-detail",
    "elaborate": "add-detail",
    
    # Custom refinement patterns (anything starting with custom_refinement:)
    # These will be handled specially in the code
}

def normalize_refinement_type(refinement_type: str) -> str:
    """
    Normalize and map refinement types to known types with fallback handling.
    
    Args:
        refinement_type: The raw refinement type from the frontend
        
    Returns:
        A valid refinement type that exists in REFINEMENT_TYPE_PROMPTS
    """
    # Clean up the input
    cleaned_type = refinement_type.lower().strip().replace("_", "-")
    
    # Handle custom refinements
    if cleaned_type.startswith("custom_refinement:") or cleaned_type.startswith("custom:"):
        return "unknown-refinement"  # Use unknown-refinement for custom requests
    
    # Check direct match
    if cleaned_type in REFINEMENT_TYPE_PROMPTS:
        return cleaned_type
    
    # Check aliases
    if cleaned_type in REFINEMENT_TYPE_ALIASES:
        return REFINEMENT_TYPE_ALIASES[cleaned_type]
    
    # Fallback patterns for common variations
    # Handle compound refinement types
    if "clarity" in cleaned_type or "clear" in cleaned_type:
        return "boost-clarity"
    elif "concise" in cleaned_type or "short" in cleaned_type:
        return "make-concise"
    elif "flow" in cleaned_type or "read" in cleaned_type:
        return "improve-flow"
    elif "professional" in cleaned_type or "formal" in cleaned_type or "business" in cleaned_type:
        return "professional-tone"
    elif "casual" in cleaned_type or "conversation" in cleaned_type or "friendly" in cleaned_type:
        return "casual-tone"
    elif "engagement" in cleaned_type or "engaging" in cleaned_type:
        return "boost-engagement"
    elif "grammar" in cleaned_type or "correct" in cleaned_type:
        return "fix-grammar"
    elif "boundary" in cleaned_type or "negoti" in cleaned_type:
        return "set-boundaries"
    elif "voice" in cleaned_type or "style" in cleaned_type:
        return "match-voice"
    elif "platform" in cleaned_type or "optimize" in cleaned_type:
        return "platform-optimize"
    elif "detail" in cleaned_type or "expand" in cleaned_type or "elaborate" in cleaned_type:
        return "add-detail"
    
    # Final fallback - use unknown-refinement for anything we can't map
    return "unknown-refinement"

def get_refinement_prompt(
    refinement_type: str, 
    note_type: str = "general", 
    intensity: RefinementIntensity = RefinementIntensity.MEDIUM,
    original_refinement_type: str = None
) -> str:
    """
    Get the complete refinement prompt for a specific type, note, and intensity.
    
    Args:
        refinement_type: The normalized refinement command ID
        note_type: The type of note being refined
        intensity: The intensity level for the refinement
        original_refinement_type: The original user-requested refinement type (for unknown types)
        
    Returns:
        Complete prompt instruction for the refinement
    """
    # Normalize the refinement type
    normalized_type = normalize_refinement_type(refinement_type)
    
    if normalized_type not in REFINEMENT_TYPE_PROMPTS:
        normalized_type = "unknown-refinement"
    
    prompt_config = REFINEMENT_TYPE_PROMPTS[normalized_type]
    base_instruction = prompt_config["base_instruction"]
    
    # For unknown refinements, include the original request
    if normalized_type == "unknown-refinement" and original_refinement_type and original_refinement_type != refinement_type:
        if original_refinement_type.startswith("custom_refinement:"):
            custom_instruction = original_refinement_type.replace("custom_refinement:", "").strip()
            base_instruction = f"The user requested: '{custom_instruction}'. {base_instruction}"
        else:
            base_instruction = f"The user requested '{original_refinement_type}' refinement. {base_instruction}"
    
    # Add note-type specific guidance
    if note_type in prompt_config.get("note_type_variations", {}):
        note_specific = prompt_config["note_type_variations"][note_type]
        base_instruction += f"\n\nNote-type specific guidance: {note_specific}"
    elif "general" in prompt_config.get("note_type_variations", {}):
        note_specific = prompt_config["note_type_variations"]["general"]
        base_instruction += f"\n\nGeneral guidance: {note_specific}"
    
    # Add intensity modifier
    if intensity.value in prompt_config.get("intensity_modifiers", {}):
        intensity_guidance = prompt_config["intensity_modifiers"][intensity.value]
        base_instruction += f"\n\nIntensity guidance ({intensity.value}): {intensity_guidance}"
    
    return base_instruction

def validate_refinement_type(refinement_type: str) -> bool:
    """
    Validate that a refinement type is supported (always returns True with fallback).
    
    Args:
        refinement_type: The refinement type to validate
        
    Returns:
        Always True (we can handle any refinement type with fallbacks)
    """
    # With our fallback system, we can handle any refinement type
    return True

def get_available_refinement_types(note_type: str = "general") -> List[str]:
    """
    Get available refinement types for a specific note type.
    
    Args:
        note_type: The note type to get refinements for
        
    Returns:
        List of available refinement types
    """
    return NOTE_TYPE_REFINEMENTS.get(note_type, NOTE_TYPE_REFINEMENTS["general"])

def get_all_refinement_types() -> List[str]:
    """Get all available refinement types."""
    return list(REFINEMENT_TYPE_PROMPTS.keys())

def get_all_note_types() -> List[str]:
    """Get all supported note types."""
    return list(NOTE_TYPE_REFINEMENTS.keys())

def get_refinement_metadata(refinement_type: str) -> Optional[Dict]:
    """
    Get metadata about a specific refinement type.
    
    Args:
        refinement_type: The refinement type to get metadata for
        
    Returns:
        Metadata dictionary or None if not found
    """
    normalized_type = normalize_refinement_type(refinement_type)
    
    if normalized_type not in REFINEMENT_TYPE_PROMPTS:
        return None
    
    config = REFINEMENT_TYPE_PROMPTS[normalized_type]
    return {
        "type": normalized_type,
        "original_type": refinement_type if refinement_type != normalized_type else None,
        "has_note_variations": bool(config.get("note_type_variations")),
        "supported_note_types": list(config.get("note_type_variations", {}).keys()),
        "has_intensity_modifiers": bool(config.get("intensity_modifiers")),
        "supported_intensities": list(config.get("intensity_modifiers", {}).keys()),
        "is_fallback": normalized_type == "unknown-refinement"
    } 