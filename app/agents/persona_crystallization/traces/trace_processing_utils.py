"""
Trace Processing Utilities for Persona Crystallization System.

This module provides utilities for processing LLM responses, parsing trace data,
and handling trace creation workflows.
"""

import json
import time
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.models.persona_crystallization import LLMExtractionResult, TraceType


def parse_llm_response(response_content: str) -> LLMExtractionResult:
    """
    Parse the LLM response to extract trace data.
    
    Args:
        response_content: Raw LLM response content
        
    Returns:
        LLMExtractionResult with parsed traces and errors
    """
    try:
        # Clean the response
        cleaned_response = response_content.strip()
        
        # Remove markdown code blocks if present
        if cleaned_response.startswith('```json'):
            cleaned_response = cleaned_response[7:]
        elif cleaned_response.startswith('```'):
            cleaned_response = cleaned_response[3:]
            
        if cleaned_response.endswith('```'):
            cleaned_response = cleaned_response[:-3]
        
        cleaned_response = cleaned_response.strip()
        
        # Find and extract JSON object
        start_idx = cleaned_response.find('{')
        end_idx = cleaned_response.rfind('}')
        
        if start_idx == -1 or end_idx == -1 or end_idx <= start_idx:
            raise ValueError("No valid JSON object found in response")
        
        json_str = cleaned_response[start_idx:end_idx + 1]
        
        # Parse JSON
        result = json.loads(json_str)
        
        # Validate structure
        if 'traces' not in result:
            raise ValueError("Missing 'traces' field in response")
        
        traces = result['traces']
        if not isinstance(traces, list):
            raise ValueError("'traces' field must be a list")
        
        # Validate each trace
        parsed_traces = []
        extraction_errors = []
        
        for i, trace_data in enumerate(traces):
            try:
                # Validate required fields
                required_fields = [
                    'trace_type', 'verbatim_quote', 'extracted_insight', 
                    'confidence', 'context', 'temporal_weight', 'preference_strength'
                ]
                
                for field in required_fields:
                    if field not in trace_data:
                        raise ValueError(f"Missing required field: {field}")
                
                # Validate trace type
                trace_type = trace_data['trace_type']
                valid_types = [t.value for t in TraceType]
                if trace_type not in valid_types:
                    raise ValueError(f"Invalid trace type: {trace_type}")
                
                # Validate scores
                for score_field in ['confidence', 'temporal_weight', 'preference_strength']:
                    score = trace_data[score_field]
                    if not isinstance(score, (int, float)) or not 0.0 <= score <= 1.0:
                        raise ValueError(f"Invalid {score_field}: must be 0.0-1.0")
                
                # Apply quality threshold - only accept high-confidence traces
                confidence = trace_data['confidence']
                if confidence < 0.7:
                    extraction_errors.append(f"Trace {i}: confidence {confidence} below 0.7 threshold")
                    continue
                
                parsed_traces.append(trace_data)
                
            except Exception as e:
                extraction_errors.append(f"Trace {i}: {str(e)}")
                continue
        
        # Apply quality limits - max 5 traces, prioritize highest confidence
        if len(parsed_traces) > 5:
            original_count = len(parsed_traces)
            # Sort by confidence descending and take top 5
            parsed_traces = sorted(parsed_traces, key=lambda x: x['confidence'], reverse=True)[:5]
            extraction_errors.append(f"Limited to top 5 traces from {original_count} high-confidence candidates")
        
        return LLMExtractionResult(
            raw_response=response_content,
            parsed_traces=parsed_traces,
            extraction_errors=extraction_errors,
            processing_metadata={
                "total_traces_in_response": len(traces),
                "successfully_parsed": len(parsed_traces),
                "parsing_errors": len(extraction_errors),
                "quality_threshold": 0.7,
                "max_traces_limit": 5
            }
        )
        
    except json.JSONDecodeError as e:
        return LLMExtractionResult(
            raw_response=response_content,
            parsed_traces=[],
            extraction_errors=[f"JSON parsing failed: {str(e)}"],
            processing_metadata={"parsing_error": "invalid_json"}
        )
    except Exception as e:
        return LLMExtractionResult(
            raw_response=response_content,
            parsed_traces=[],
            extraction_errors=[f"Response parsing failed: {str(e)}"],
            processing_metadata={"parsing_error": "general_error"}
        )


def build_extraction_prompt(
    batch: List[Dict[str, Any]], 
    full_messages: List[Dict[str, Any]],
    standardize_timestamp_func
) -> str:
    """
    Build the input data for psychological trace extraction.
    
    Args:
        batch: Messages to analyze in this batch
        full_messages: Full conversation for context
        standardize_timestamp_func: Function to standardize timestamps
        
    Returns:
        str: Formatted messages data for analysis
    """
    # Format messages for analysis
    messages_text = ""
    for i, message in enumerate(batch):
        # Get timestamp and standardize it immediately
        raw_timestamp = message.get('timestamp', time.time())
        timestamp_seconds = standardize_timestamp_func(raw_timestamp)
        content = message.get('content', '')
        
        # Format standardized timestamp for display
        formatted_timestamp = datetime.fromtimestamp(timestamp_seconds).isoformat()
        
        # Get context around this message
        context = get_message_context(message, full_messages)
        
        messages_text += f"""
--- Message {i+1} ---
Timestamp: {formatted_timestamp}
Content: {content}
Context: {context}
"""
    
    # Return just the formatted messages data
    return f"""CONVERSATION MESSAGES TO ANALYZE:
{messages_text}"""


def get_message_context(
    target_message: Dict[str, Any], 
    full_messages: List[Dict[str, Any]]
) -> str:
    """
    Get contextual information around a target message.
    
    Args:
        target_message: Message to get context for
        full_messages: Full conversation for context extraction
        
    Returns:
        str: Context description
    """
    try:
        target_content = target_message.get('content', '')
        target_index = -1
        
        # Find the target message in full conversation
        for i, msg in enumerate(full_messages):
            if msg.get('content') == target_content:
                target_index = i
                break
        
        if target_index == -1:
            return "No context available"
        
        # Get context from surrounding messages
        context_parts = []
        
        # Previous message context
        if target_index > 0:
            prev_msg = full_messages[target_index - 1]
            prev_content = prev_msg.get('content', '')[:200]
            context_parts.append(f"Previous: {prev_content}")
        
        # Next message context
        if target_index < len(full_messages) - 1:
            next_msg = full_messages[target_index + 1]
            next_content = next_msg.get('content', '')[:200]
            context_parts.append(f"Following: {next_content}")
        
        return " | ".join(context_parts) if context_parts else "Single message"
        
    except Exception:
        return "Context extraction failed"


def validate_llm_response_size(response_content: str, max_size_kb: float) -> str:
    """
    Validate and potentially truncate LLM response based on size limits.
    
    Args:
        response_content: Raw LLM response
        max_size_kb: Maximum allowed size in KB
        
    Returns:
        str: Validated (possibly truncated) response
    """
    response_size_kb = len(response_content.encode('utf-8')) / 1024
    
    if response_size_kb > max_size_kb:
        print(f"[TraceProcessing] Warning: LLM response size ({response_size_kb:.2f}KB) exceeds limit ({max_size_kb}KB), truncating")
        # Truncate response to size limit
        max_chars = int(max_size_kb * 1024 * 0.75)  # Account for encoding overhead
        return response_content[:max_chars]
    
    return response_content
