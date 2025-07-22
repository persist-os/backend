"""
Text Refinement Agent for Smart Notes.

Performs surgical text improvements on selected text while preserving 
the author's original voice, tone, and intent. Designed for precision 
editing rather than general content generation.
"""
import re
import json
from typing import Dict, Any
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt, extract_agent_output
from app.utility.refinement_mapping import get_refinement_prompt, RefinementIntensity
from app.models.text_refinement import (
    RefinementRequest, 
    RefinementResponse, 
    RefinementError,
    SurroundingContext,
    ChangeCount
)

# Initialize Gemini client
client = get_gemini_flash_client()

text_refinement_agent = Agent(
    name="Text Refinement Agent",
    model=Gemini(
        id="gemini-2.0-flash",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    response_model=RefinementResponse,
    parse_response=True,
    markdown=True,
    description=load_prompt("text_refinement/description"),
    instructions=load_prompt("text_refinement/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
)


def get_refinement_context(surrounding_context: SurroundingContext, selected_text: str) -> str:
    """
    Format the surrounding context clearly for the AI to understand exactly 
    where the selected text sits within the broader document.
    
    Args:
        surrounding_context: The context before and after the selection
        selected_text: The text to be refined
        
    Returns:
        A clearly formatted context string
    """
    context_parts = []
    
    # Add note title if available
    if surrounding_context.note_title:
        context_parts.append(f"**Document Title:** {surrounding_context.note_title}")
        context_parts.append("")
    
    # Add position information
    pos = surrounding_context.selection_position
    position_info = (
        f"**Selection Position:** Paragraph {pos.start_paragraph + 1}"
        + (f" to {pos.end_paragraph + 1}" if pos.end_paragraph != pos.start_paragraph else "")
        + f" of {pos.paragraph_total} total paragraphs"
    )
    if pos.is_full_paragraph:
        position_info += " (full paragraph selection)"
    
    context_parts.append(position_info)
    context_parts.append("")
    
    # Format the context with clear delineation
    context_parts.append("**Context:**")
    context_parts.append("")
    
    if surrounding_context.before_text.strip():
        context_parts.append("[BEFORE TEXT]")
        context_parts.append(surrounding_context.before_text.strip())
        context_parts.append("")
    
    context_parts.append("[SELECTED TEXT TO REFINE]")
    context_parts.append(selected_text.strip())
    context_parts.append("")
    
    if surrounding_context.after_text.strip():
        context_parts.append("[AFTER TEXT]")
        context_parts.append(surrounding_context.after_text.strip())
        context_parts.append("")
    
    return "\n".join(context_parts)


def calculate_change_count(original_text: str, refined_text: str) -> ChangeCount:
    """
    Calculate detailed change statistics between original and refined text.
    
    Args:
        original_text: The original text
        refined_text: The refined text
        
    Returns:
        ChangeCount object with detailed statistics
    """
    # Split into words, preserving whitespace context
    original_words = re.findall(r'\S+', original_text.lower())
    refined_words = re.findall(r'\S+', refined_text.lower())
    
    # Simple word-level diff calculation
    original_set = set(original_words)
    refined_set = set(refined_words)
    
    # Calculate approximate changes
    words_added = len([w for w in refined_words if w not in original_set])
    words_removed = len([w for w in original_words if w not in refined_set])
    
    # Modified words are harder to calculate precisely, so estimate
    # based on length difference and overlap
    overlap = len(original_set & refined_set)
    total_unique_original = len(original_set)
    total_unique_refined = len(refined_set)
    
    # Estimate modified words as the minimum of potential changes
    words_modified = min(
        abs(len(original_words) - len(refined_words)), 
        max(0, (total_unique_original + total_unique_refined - 2 * overlap) // 2)
    )
    
    total_changes = words_added + words_removed + words_modified
    
    return ChangeCount(
        words_added=words_added,
        words_removed=words_removed,
        words_modified=words_modified,
        total_changes=total_changes
    )


def validate_refinement(original_text: str, refined_text: str, request: RefinementRequest) -> Dict[str, Any]:
    """
    Validate that the refinement meets quality standards with flexible constraints.
    
    Args:
        original_text: The original text
        refined_text: The refined text  
        request: The original refinement request
        
    Returns:
        Dict with validation results and any errors
    """
    errors = []
    warnings = []
    
    original_len = len(original_text)
    refined_len = len(refined_text)
    
    # More flexible length constraints based on refinement type
    refinement_type = request.refinement_type.lower()
    
    # Determine appropriate length constraints based on refinement type
    if refinement_type in ['make-concise', 'concise', 'shorten', 'shorter']:
        # For concision refinements, allow much shorter text (down to 20% of original)
        min_allowed_len = max(5, int(original_len * 0.2))
        max_allowed_len = int(original_len * 1.2)  # Only slight expansion allowed
    elif refinement_type in ['add-detail', 'expand', 'elaborate', 'details']:
        # For expansion refinements, allow much longer text
        min_allowed_len = max(1, int(original_len * 0.8))
        max_allowed_len = int(original_len * 2.5)
    elif refinement_type in ['unknown-refinement']:
        # For unknown refinements, be very flexible
        min_allowed_len = max(3, int(original_len * 0.1))
        max_allowed_len = int(original_len * 3.0)
    else:
        # For other refinements (clarity, flow, tone, etc.), use moderate constraints
        min_allowed_len = max(3, int(original_len * 0.3))
        max_allowed_len = int(original_len * 2.0)
    
    # Only enforce length constraints as warnings for most cases, errors for extreme cases
    if refined_len > max_allowed_len * 1.5:  # Only error if WAY too long
        errors.append(f"Refined text extremely long ({refined_len} chars vs {max_allowed_len} reasonable max)")
    elif refined_len > max_allowed_len:
        warnings.append(f"Refined text longer than expected ({refined_len} chars vs {max_allowed_len} typical max)")
    
    if refined_len < max(1, min_allowed_len // 2):  # Only error if WAY too short
        errors.append(f"Refined text extremely short ({refined_len} chars vs {min_allowed_len // 2} absolute min)")
    elif refined_len < min_allowed_len:
        warnings.append(f"Refined text shorter than typical ({refined_len} chars vs {min_allowed_len} typical min)")
    
    # Check for empty or whitespace-only result (this is always an error)
    if not refined_text.strip():
        errors.append("Refined text cannot be empty")
    
    # Check for excessive similarity (no changes made) - only a warning
    if original_text.strip() == refined_text.strip():
        warnings.append("No changes detected between original and refined text")
    
    # Check for completely different content (too many changes) - more lenient
    original_words = set(re.findall(r'\S+', original_text.lower()))
    refined_words = set(re.findall(r'\S+', refined_text.lower()))
    overlap_ratio = len(original_words & refined_words) / max(len(original_words), 1)
    
    # More lenient overlap checking - only warn if very little overlap
    if overlap_ratio < 0.15:  # Less than 15% word overlap (was 30%)
        warnings.append("Refined text appears significantly different from original")
    elif overlap_ratio < 0.3:
        warnings.append("Refined text has moderate changes from original")
    
    return {
        "is_valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "original_length": original_len,
            "refined_length": refined_len,
            "length_ratio": refined_len / max(original_len, 1),
            "word_overlap_ratio": overlap_ratio,
            "refinement_type": refinement_type,
            "length_constraints": {
                "min_allowed": min_allowed_len,
                "max_allowed": max_allowed_len,
                "absolute_min": max(1, min_allowed_len // 2),
                "absolute_max": max_allowed_len * 1.5
            }
        }
    }


async def refine_text(request: RefinementRequest, original_refinement_type: str = None) -> RefinementResponse:
    """
    Main function to refine text using the Text Refinement Agent.
    
    Args:
        request: The refinement request with all context
        
    Returns:
        RefinementResponse with the refined text and metadata
        
    Raises:
        RefinementError: If refinement fails validation or processing
    """
    try:
        # Format the context for the AI
        formatted_context = get_refinement_context(request.surrounding_context, request.selected_text)
        
        # Get the appropriate refinement instruction using the mapping system
        refinement_instruction = get_refinement_prompt(
            request.refinement_type,
            request.note_type,
            RefinementIntensity(request.refinement_intensity),
            original_refinement_type
        )
        
        # Prepare the comprehensive prompt
        prompt = f"""
Please refine the selected text according to the following specifications:

**Refinement Instructions:**
{refinement_instruction}

**Context Details:**
- Refinement Type: {request.refinement_type}
- Note Type: {request.note_type}
- Refinement Intensity: {request.refinement_intensity}

{formatted_context}

**Important Guidelines:**
1. Return ONLY the refined version of the [SELECTED TEXT TO REFINE]
2. Preserve the author's voice and original meaning
3. Make surgical changes focused on the specific refinement instructions above
4. Ensure the refined text flows naturally with the surrounding context
5. Match the appropriate tone for the note type and context
6. Follow the refinement intensity guidance (light/medium/heavy)
"""

        # Run the agent
        response = text_refinement_agent.run(
            message=prompt,
            stream=False,
            add_to_memory=False
        )
        
        if not response:
            raise RefinementError(
                error_type="agent_failure",
                error_message="Agent returned no response",
                recoverable=True,
                suggested_action="Please try again or check your input text"
            )
        
        # Extract the response content using existing utility function
        try:
            # Use the proven extract_agent_output utility that handles RunResponse correctly
            agent_output = extract_agent_output(response)
            
            # Handle different types of agent output
            if isinstance(agent_output, RefinementResponse):
                # Agent output is already a RefinementResponse object - perfect!
                refined_response = agent_output
            elif hasattr(response, 'response_model') and response.response_model:
                # Response has a response_model attribute
                refined_response = response.response_model
            elif isinstance(agent_output, dict):
                # Agent output is a dictionary - create RefinementResponse from it
                refined_response = RefinementResponse(**agent_output)
            elif isinstance(agent_output, str):
                # Agent output is a string - parse JSON
                output_str = agent_output.strip()
                
                # Look for JSON block
                json_start = output_str.find('{')
                json_end = output_str.rfind('}') + 1
                
                if json_start >= 0 and json_end > json_start:
                    json_str = output_str[json_start:json_end]
                    parsed_json = json.loads(json_str)
                    refined_response = RefinementResponse(**parsed_json)
                elif output_str.startswith('{'):
                    parsed_json = json.loads(output_str)
                    refined_response = RefinementResponse(**parsed_json)
                else:
                    raise ValueError("No valid JSON found in agent output")
            else:
                raise ValueError(f"Unexpected agent output type: {type(agent_output)}")
                
        except (json.JSONDecodeError, TypeError, ValueError, KeyError) as e:
            print(f"Failed to parse agent response: {e}")
            print(f"Agent output: {agent_output}")
            print(f"Response type: {type(response)}")
            raise RefinementError(
                error_type="parse_failure",
                error_message="Could not parse agent response",
                recoverable=True,
                suggested_action="Please try again with different text"
            )
        
        # Validate the refinement
        validation = validate_refinement(request.selected_text, refined_response.refined_text, request)
        
        if not validation["is_valid"]:
            # If validation fails, return original text with error info
            raise RefinementError(
                error_type="validation_failure",
                error_message=f"Refinement validation failed: {'; '.join(validation['errors'])}",
                recoverable=True,
                suggested_action="Try adjusting the refinement intensity or type"
            )
        
        # Calculate accurate change count
        change_count = calculate_change_count(request.selected_text, refined_response.refined_text)
        
        # Update the response with calculated change count
        refined_response.change_count = change_count
        
        # Add any validation warnings to preservation notes
        if validation["warnings"]:
            warning_text = "Validation notes: " + "; ".join(validation["warnings"])
            if refined_response.preservation_notes:
                refined_response.preservation_notes += f"\n{warning_text}"
            else:
                refined_response.preservation_notes = warning_text
        
        return refined_response
        
    except RefinementError:
        raise
    except Exception as e:
        raise RefinementError(
            error_type="unexpected_error",
            error_message=f"Unexpected error during refinement: {str(e)}",
            recoverable=False,
            suggested_action="Please contact support if this error persists"
        ) 