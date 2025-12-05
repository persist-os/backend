"""
Robust JSON Parsing with Automatic Repair for LLM Outputs

Handles common JSON errors from LLM responses:
- Markdown code blocks wrapping JSON
- Trailing commas in arrays/objects
- Unquoted property names
- Truncated JSON (missing closing braces)
- Comments in JSON (// and /* */)
- Mixed single/double quotes

Used by: widget generation, intelligence agents, any LLM → JSON pipeline
"""

import json
import re
import logging
from typing import Any, Optional, Dict, Tuple

logger = logging.getLogger(__name__)


def _escape_control_characters(json_str: str) -> str:
    """
    Escape control characters in JSON string values.
    
    Handles unescaped newlines, tabs, and other control characters
    that LLMs sometimes generate in string values (e.g., URLs with newlines).
    
    Args:
        json_str: JSON string that may contain unescaped control characters
        
    Returns:
        JSON string with control characters properly escaped
    """
    result = []
    i = 0
    in_string = False
    escape_next = False
    
    while i < len(json_str):
        char = json_str[i]
        
        if escape_next:
            result.append(char)
            escape_next = False
        elif char == '\\':
            result.append(char)
            escape_next = True
        elif char == '"' and (i == 0 or json_str[i-1] != '\\'):
            in_string = not in_string
            result.append(char)
        elif in_string:
            # Inside a string value - escape control characters
            if char == '\n':
                result.append('\\n')
            elif char == '\r':
                result.append('\\r')
            elif char == '\t':
                result.append('\\t')
            elif ord(char) < 32:  # Other control characters (0x00-0x1F)
                result.append(f'\\u{ord(char):04x}')
            else:
                result.append(char)
        else:
            result.append(char)
        
        i += 1
    
    return ''.join(result)


def repair_and_parse_json(
    content: str,
    context: str = "unknown",
    return_diagnostics: bool = False
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Attempt to repair and parse potentially malformed JSON from LLM output.
    
    Args:
        content: Raw string that should contain JSON
        context: Description of what's being parsed (for logging)
        return_diagnostics: If True, return (result, diagnostic_info)
        
    Returns:
        Tuple of (parsed_dict, error_message)
        - (dict, None) on success
        - (None, error_msg) on failure
    """
    if not content or not content.strip():
        return None, f"[{context}] Empty content"
    
    original_length = len(content)
    repairs_applied = []
    
    try:
        # Step 1: Strip markdown code blocks
        cleaned = content.strip()
        if cleaned.startswith("```"):
            repairs_applied.append("stripped_markdown_blocks")
            # Find first newline after opening ```
            first_newline = cleaned.find('\n')
            if first_newline != -1:
                cleaned = cleaned[first_newline + 1:]
            # Remove closing ```
            if cleaned.endswith("```"):
                cleaned = cleaned[:-3]
            cleaned = cleaned.strip()
        
        # Step 2: Remove comments (// and /* */)
        if '//' in cleaned or '/*' in cleaned:
            repairs_applied.append("removed_comments")
            # Remove single-line comments
            cleaned = re.sub(r'//.*$', '', cleaned, flags=re.MULTILINE)
            # Remove multi-line comments
            cleaned = re.sub(r'/\*.*?\*/', '', cleaned, flags=re.DOTALL)
        
        # Step 2.5: Escape control characters in string values
        # This handles unescaped newlines, tabs, and other control characters
        # that LLMs sometimes generate in string values (e.g., URLs with newlines)
        cleaned_before_escape = cleaned
        cleaned = _escape_control_characters(cleaned)
        if cleaned != cleaned_before_escape:
            repairs_applied.append("escaped_control_characters")
        
        # Step 3: Try parsing as-is first
        try:
            result = json.loads(cleaned)
            if repairs_applied:
                logger.info(f"[{context}] Parsed JSON after repairs: {repairs_applied}")
            return result, None
        except json.JSONDecodeError as e:
            error_pos = e.pos if hasattr(e, 'pos') else 0
            repairs_applied.append(f"initial_parse_failed_at_{error_pos}")
        
        # Step 4: Remove trailing commas (common LLM error)
        if ',' in cleaned:
            repairs_applied.append("removed_trailing_commas")
            # Remove trailing commas before } or ]
            cleaned = re.sub(r',(\s*[}\]])', r'\1', cleaned)
        
        # Try parsing again
        try:
            result = json.loads(cleaned)
            logger.info(f"[{context}] Parsed after removing trailing commas")
            return result, None
        except json.JSONDecodeError as e:
            error_pos = e.pos if hasattr(e, 'pos') else 0
            repairs_applied.append(f"trailing_comma_fix_failed_at_{error_pos}")
        
        # Step 5: Fix unquoted property names (aggressive fix)
        if '"' not in cleaned or "'" in cleaned:
            repairs_applied.append("quoted_property_names")
            # Replace unquoted keys with quoted keys (heuristic)
            cleaned = re.sub(r'([{,]\s*)(\w+)(\s*:)', r'\1"\2"\3', cleaned)
            # Fix single quotes to double quotes
            cleaned = cleaned.replace("'", '"')
        
        # Step 5.5: Fix malformed property names like ":description:" -> "description":
        # This handles cases where LLM puts colon before property name (common Azure OpenAI error)
        # Pattern matches: :property: followed by a value
        # Example: :description: "text" -> "description": "text"
        # Example: :description: text -> "description": "text"
        malformed_pattern = r':\s*(\w+)\s*:\s*'
        if re.search(malformed_pattern, cleaned):
            repairs_applied.append("fixed_malformed_property_names")
            # Fix pattern :property: -> "property":
            # This is simpler - just fix the property name part, leave the value as-is
            cleaned = re.sub(malformed_pattern, r'"\1": ', cleaned)
        
        # Try parsing again
        try:
            result = json.loads(cleaned)
            logger.info(f"[{context}] Parsed after fixing property names")
            return result, None
        except json.JSONDecodeError as e:
            error_pos = e.pos if hasattr(e, 'pos') else 0
            repairs_applied.append(f"property_name_fix_failed_at_{error_pos}")
        
        # Step 6: Attempt to fix truncated JSON (missing closing braces)
        open_braces = cleaned.count('{')
        close_braces = cleaned.count('}')
        open_brackets = cleaned.count('[')
        close_brackets = cleaned.count(']')
        
        if open_braces > close_braces or open_brackets > close_brackets:
            repairs_applied.append("added_missing_closing_braces")
            # Add missing closing braces/brackets
            cleaned += '}' * (open_braces - close_braces)
            cleaned += ']' * (open_brackets - close_brackets)
            
            try:
                result = json.loads(cleaned)
                logger.warning(
                    f"[{context}] Parsed truncated JSON by adding "
                    f"{open_braces - close_braces} closing braces"
                )
                return result, None
            except json.JSONDecodeError as e:
                error_pos = e.pos if hasattr(e, 'pos') else 0
                repairs_applied.append(f"truncation_fix_failed_at_{error_pos}")
        
        # Step 7: Last resort - extract JSON from mixed content

        # Strategy: Find the FIRST complete {...} block that starts near the beginning
        # (avoid extracting nested objects instead of root)
        
        # Try to find JSON starting from the beginning of the string
        start_idx = cleaned.find('{')
        if start_idx != -1:
            repairs_applied.append("extracted_json_from_start")
            
            # Find matching closing brace by counting depth
            depth = 0
            in_string = False
            escape_next = False
            end_idx = start_idx
            
            for i in range(start_idx, len(cleaned)):
                char = cleaned[i]
                
                # Track string boundaries (don't count braces inside strings)
                if char == '"' and not escape_next:
                    in_string = not in_string
                
                # Track escape sequences
                escape_next = (char == '\\' and not escape_next)
                
                # Count brace depth (only outside strings)
                if not in_string:
                    if char == '{':
                        depth += 1
                    elif char == '}':
                        depth -= 1
                        if depth == 0:
                            end_idx = i + 1
                            break
            
            if depth == 0 and end_idx > start_idx:
                extracted = cleaned[start_idx:end_idx]
                
                # Log what we're attempting to parse
                logger.info(f"[{context}] Extracted JSON block: {len(extracted)} chars, starts with: {extracted[:100]}")
                
                try:
                    result = json.loads(extracted)
                    logger.warning(f"[{context}] Successfully extracted and parsed JSON from position {start_idx} to {end_idx}")
                    return result, None
                except json.JSONDecodeError as e:
                    repairs_applied.append("extraction_parse_failed")
                    logger.error(f"[{context}] Extracted JSON failed to parse: {str(e)}")
            else:
                repairs_applied.append("extraction_depth_mismatch")
                logger.error(f"[{context}] Brace depth mismatch: depth={depth}, start={start_idx}, end={end_idx}")
        
        # All repair attempts failed
        error_msg = (
            f"[{context}] All JSON repair attempts failed. "
            f"Repairs tried: {', '.join(repairs_applied)}. "
            f"Original length: {original_length} chars. "
            f"Last error at position {error_pos if 'error_pos' in locals() else 'unknown'}"
        )
        
        # Log a preview of the content around the error
        if 'error_pos' in locals() and error_pos > 0:
            start = max(0, error_pos - 100)
            end = min(len(cleaned), error_pos + 100)
            error_context = cleaned[start:end]
            logger.error(f"[{context}] Error context: ...{error_context}...")
        
        return None, error_msg
        
    except Exception as e:
        error_msg = f"[{context}] Unexpected error during JSON repair: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return None, error_msg


def safe_json_parse(
    content: str,
    context: str = "unknown",
    fallback: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Parse JSON with automatic repair, return fallback on failure.
    
    Args:
        content: Raw string that should contain JSON
        context: Description of what's being parsed
        fallback: Dict to return if parsing fails (default: empty dict)
        
    Returns:
        Parsed dictionary or fallback
    """
    result, error = repair_and_parse_json(content, context)
    
    if result is not None:
        return result
    
    logger.error(f"[{context}] JSON parsing failed: {error}")
    
    if fallback is not None:
        return fallback
    
    return {}

