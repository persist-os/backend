"""
Agent Output Parser - Centralized LLM Output Parsing

Extracts and parses JSON from LLM outputs with support for:
- Markdown-wrapped JSON (```json ... ```)
- Prose + JSON (extract first JSON object from text)
- Direct JSON
- Legacy structure transformation (title, categories → type, dataModel, data)

Used by: agent_coordinator, intelligence_agent, layer_executor, any LLM → JSON pipeline
"""

import logging
import json
import threading
from typing import Any, Dict, Optional, Type
from pydantic import BaseModel

from app.utility.json_repair import repair_and_parse_json
from app.models.artifacts import BaseArtifactAIGenerated

logger = logging.getLogger(__name__)


class AgentOutputParser:
    """
    Centralized service for parsing LLM outputs into artifact models.
    
    Handles all JSON extraction, transformation, and parsing logic
    that was previously duplicated across 4+ files.
    """
    
    def extract_json_from_markdown(
        self,
        content: str,
        context: str = "unknown"
    ) -> Optional[Dict[str, Any]]:
        """
        Extract JSON from markdown-wrapped content or prose + JSON.
        
        Handles:
        - Markdown code blocks (```json ... ```)
        - Prose + JSON (extract first JSON object from text)
        - Direct JSON
        
        Args:
            content: Raw content that may contain JSON
            context: Description for logging
            
        Returns:
            Parsed dict or None on failure
        """
        if not content or not isinstance(content, str):
            return None
        
        raw_json_dict = None
        
        # Try to extract JSON from markdown-wrapped content (handles prose + JSON)
        if "```json" in content or "```" in content:
            parsed_json, error = repair_and_parse_json(content, context=context)
            if parsed_json:
                raw_json_dict = parsed_json
                logger.info(f"[OUTPUT_PARSER] ✅ Extracted raw JSON from markdown-wrapped output")
            else:
                logger.warning(f"[OUTPUT_PARSER] ⚠️ Failed to extract JSON from markdown: {error}")
        # Try to find JSON object in text (handles prose before JSON)
        elif "{" in content and "}" in content:
            # Extract first JSON object from text
            start_idx = content.find("{")
            if start_idx >= 0:
                # Find matching closing brace
                brace_count = 0
                end_idx = start_idx
                for i in range(start_idx, len(content)):
                    if content[i] == "{":
                        brace_count += 1
                    elif content[i] == "}":
                        brace_count -= 1
                        if brace_count == 0:
                            end_idx = i + 1
                            break
                
                if end_idx > start_idx:
                    json_str = content[start_idx:end_idx]
                    try:
                        raw_json_dict = json.loads(json_str)
                        logger.info(f"[OUTPUT_PARSER] ✅ Extracted JSON object from text (prose + JSON)")
                    except json.JSONDecodeError:
                        # Try repair
                        parsed_json, error = repair_and_parse_json(json_str, context=context)
                        if parsed_json:
                            raw_json_dict = parsed_json
                            logger.info(f"[OUTPUT_PARSER] ✅ Extracted and repaired JSON from text")
                        else:
                            logger.warning(f"[OUTPUT_PARSER] ⚠️ Failed to parse extracted JSON: {error}")
        else:
            # Try parsing as direct JSON
            try:
                raw_json_dict = json.loads(content.strip())
                logger.info(f"[OUTPUT_PARSER] ✅ Parsed raw JSON directly")
            except json.JSONDecodeError:
                logger.warning(f"[OUTPUT_PARSER] ⚠️ Failed to parse as direct JSON")
        
        return raw_json_dict
    
    def transform_legacy_structure(
        self,
        legacy_dict: Dict[str, Any],
        artifact_type: str
    ) -> Optional[Dict[str, Any]]:
        """
        Transform legacy structure (title, categories) to (type, dataModel, data).
        
        Detects legacy structured_list format with categories and transforms
        to correct structure with dataModel and data fields.
        
        Args:
            legacy_dict: Legacy structure with title, categories
            artifact_type: Artifact type (must be "structured_list")
            
        Returns:
            Transformed dict or None if not a legacy structure
        """
        # Check if LLM generated the "wrong" structure (title, categories) instead of (type, dataModel, data)
        if not ("title" in legacy_dict and "categories" in legacy_dict and artifact_type == "structured_list"):
            return None
        
        logger.info(f"[OUTPUT_PARSER] 🔄 Detected LLM legacy structure (title, categories) - transforming to (type, dataModel, data)")
        
        # Extract items from categories
        data_items = []
        all_field_keys = set()
        
        for category in legacy_dict.get("categories", []):
            category_name = category.get("name", "")
            items = category.get("items", [])
            for item in items:
                # Flatten item - handle nested metadata objects
                flat_item = {}
                for key, value in item.items():
                    if key == "metadata" and isinstance(value, dict):
                        # Flatten metadata fields into top level
                        for meta_key, meta_value in value.items():
                            flat_item[f"metadata_{meta_key}"] = meta_value
                            all_field_keys.add(f"metadata_{meta_key}")
                    else:
                        flat_item[key] = value
                        all_field_keys.add(key)
                
                # Add category as field
                flat_item["category"] = category_name
                all_field_keys.add("category")
                
                data_items.append(flat_item)
        
        # Infer dataModel fields from item structure
        fields = []
        for key in sorted(all_field_keys):
            # Skip internal keys
            if key in ["_id", "_creationTime", "id"]:
                continue
            
            # Infer field type from first item's value
            field_type = "string"  # default
            if data_items:
                sample_value = data_items[0].get(key)
                if isinstance(sample_value, bool):
                    field_type = "boolean"
                elif isinstance(sample_value, (int, float)):
                    field_type = "number"
                elif isinstance(sample_value, dict):
                    field_type = "object"
                elif isinstance(sample_value, list):
                    field_type = "array"
            
            fields.append({
                "key": key,
                "label": key.replace("_", " ").title(),
                "type": field_type,
                "editable": True
            })
        
        # Transform to correct structure
        transformed_output = {
            "type": artifact_type,
            "dataModel": {
                "layout": "table",
                "fields": fields
            },
            "data": data_items,
            "tags": legacy_dict.get("tags")
        }
        
        logger.info(f"[OUTPUT_PARSER] ✅ Transformed: {len(data_items)} items, {len(fields)} fields")
        logger.info(f"[OUTPUT_PARSER] 🔍 Transformed data preview: {str(data_items[:2])[:200] if data_items else 'empty'}...")
        
        return transformed_output
    
    def parse_llm_output(
        self,
        raw_output: Any,
        artifact_model: Type[BaseModel],
        artifact_type: str = "structured_list",
        context: str = "unknown"
    ) -> Optional[Dict[str, Any]]:
        """
        Parse LLM output into artifact model.
        
        Handles multiple formats:
        - String with markdown-wrapped JSON
        - String with prose + JSON
        - String with direct JSON
        - Already-parsed dict
        - Already-parsed Pydantic model
        
        Args:
            raw_output: Raw output from LLM (any format)
            artifact_model: Pydantic model to parse into
            artifact_type: Artifact type (for legacy transformation)
            context: Description for logging
            
        Returns:
            BaseArtifactAIGenerated or None on failure
        """
        from agno.utils.string import parse_response_model_str
        
        if not artifact_model:
            # No artifact_model - extract raw content
            output_data = raw_output if hasattr(raw_output, 'content') else {}
            if not isinstance(output_data, dict):
                output_data = {"content": output_data}
            return None
        
        # Extract raw text - EXACT same pattern as intelligence_agent.py:199-267
        if isinstance(raw_output, str):
            # 🔍 DEBUG: Log raw LLM output to diagnose empty artifacts
            raw_output_preview = raw_output[:500] if len(raw_output) > 500 else raw_output
            logger.info(f"[OUTPUT_PARSER] 🔍 Raw LLM output preview: {raw_output_preview}...")
            logger.info(f"[OUTPUT_PARSER] 🔍 Raw output length: {len(raw_output)} chars")
            
            # ✅ CRITICAL FIX: Extract raw JSON FIRST (before Pydantic validation strips content)
            # This handles markdown code blocks and extracts the actual JSON structure
            raw_json_dict = self.extract_json_from_markdown(raw_output, context=context)
            
            # ✅ TRANSFORM: If we got raw JSON, check if it needs transformation
            output_data = None  # Initialize output_data
            transformation_applied = False
            
            if raw_json_dict and isinstance(raw_json_dict, dict):
                # Try legacy transformation
                transformed_output = self.transform_legacy_structure(raw_json_dict, artifact_type)
                
                if transformed_output:
                    transformation_applied = True
                    
                    # Use transformed output for Pydantic validation
                    raw_output_transformed = json.dumps(transformed_output)
                    parsed_artifact = parse_response_model_str(raw_output_transformed, artifact_model)
                    
                    # ✅ SAFETY CHECK: If transformation succeeded but parsing failed, use transformed data directly
                    if not parsed_artifact:
                        logger.warning(f"[OUTPUT_PARSER] ⚠️ Transformation succeeded but parsing failed - using transformed data directly")
                        output_data = transformed_output
                    else:
                        # Normal path: use parsed artifact
                        if hasattr(parsed_artifact, 'model_dump'):
                            output_data = parsed_artifact.model_dump(by_alias=True)
                        elif isinstance(parsed_artifact, dict):
                            output_data = parsed_artifact
                        else:
                            output_data = artifact_model.model_validate(parsed_artifact).model_dump(by_alias=True)
                        
                        # ✅ DOUBLE-CHECK: If parsed data is empty but we transformed, use transformed data
                        if not output_data.get('data') and transformed_output.get('data'):
                            logger.warning(f"[OUTPUT_PARSER] ⚠️ Parsed data is empty but transformation had {len(transformed_output.get('data', []))} items - using transformed data")
                            output_data = transformed_output
                        else:
                            logger.info(f"[OUTPUT_PARSER] ✅ Used transformed and parsed artifact with {len(output_data.get('data', []))} items")
            
            # ✅ NORMAL PARSING PATH (if transformation didn't happen)
            if not transformation_applied:
                parsed_artifact = parse_response_model_str(raw_output, artifact_model)
                
                if parsed_artifact:
                    # Convert to dict for downstream processing
                    if hasattr(parsed_artifact, 'model_dump'):
                        output_data = parsed_artifact.model_dump(by_alias=True)
                    elif isinstance(parsed_artifact, dict):
                        output_data = parsed_artifact
                    else:
                        output_data = artifact_model.model_validate(parsed_artifact).model_dump(by_alias=True)
                    
                    # 🔍 DEBUG: Log parsed artifact structure
                    logger.info(f"[OUTPUT_PARSER] ✅ Successfully parsed artifact output manually")
                    logger.info(f"[OUTPUT_PARSER] 🔍 Parsed output_data keys: {list(output_data.keys()) if isinstance(output_data, dict) else 'N/A'}")
                    logger.info(f"[OUTPUT_PARSER] 🔍 Parsed output_data['data'] type: {type(output_data.get('data'))}, length: {len(output_data.get('data')) if isinstance(output_data.get('data'), (list, dict)) else 'N/A'}")
                    logger.info(f"[OUTPUT_PARSER] 🔍 Parsed output_data['dataModel'] type: {type(output_data.get('dataModel'))}, keys: {list(output_data.get('dataModel', {}).keys()) if isinstance(output_data.get('dataModel'), dict) else 'N/A'}")
                    if isinstance(output_data.get('data'), list) and len(output_data.get('data', [])) > 0:
                        logger.info(f"[OUTPUT_PARSER] 🔍 First data item keys: {list(output_data.get('data')[0].keys()) if isinstance(output_data.get('data')[0], dict) else 'N/A'}")
                else:
                    # Parsing failed
                    logger.warning(f"[OUTPUT_PARSER] ❌ Failed to parse artifact output - will use raw output with lenient validation")
                    logger.warning(f"[OUTPUT_PARSER] 🔍 Parse failure - raw_output length: {len(raw_output)}, preview: {raw_output[:300]}")
                    # LENIENT MODE: Wrap raw output instead of failing
                    output_data = {"raw_content": raw_output}
            
            # ✅ FINAL CHECK: Ensure output_data is set
            if not output_data:
                logger.error(f"[OUTPUT_PARSER] ❌ CRITICAL: output_data is None after all parsing attempts!")
                output_data = {"raw_content": raw_output}
        elif isinstance(raw_output, artifact_model):
            # Already parsed (shouldn't happen with manual parsing, but handle gracefully)
            output_data = raw_output.model_dump(by_alias=True) if hasattr(raw_output, 'model_dump') else raw_output
            logger.info(f"[OUTPUT_PARSER] Output already parsed (unexpected)")
        elif isinstance(raw_output, dict):
            # Already a dict - validate it matches the model
            try:
                validated = artifact_model.model_validate(raw_output)
                output_data = validated.model_dump(by_alias=True)
                logger.info(f"[OUTPUT_PARSER] Validated dict output")
            except Exception as e:
                logger.warning(f"[OUTPUT_PARSER] Failed to validate dict output: {e} - using as-is with lenient validation")
                output_data = raw_output  # Use as-is, downstream lenient validation will handle it
        else:
            logger.error(f"[OUTPUT_PARSER] Unexpected output type: {type(raw_output)}")
            output_data = {"content": str(raw_output)}  # Fallback
        
        # Handle markdown-wrapped JSON in output_data content (Step 3 from original code)
        # ✅ SKIP if output_data already has correct structure (from transformation)
        if isinstance(output_data, dict) and output_data.get("type") and output_data.get("dataModel") and output_data.get("data") is not None:
            logger.info(f"[OUTPUT_PARSER] ✅ output_data already has correct structure (type, dataModel, data) - skipping redundant extraction")
        elif isinstance(output_data, dict) and "content" in output_data and isinstance(output_data["content"], str):
            content_str = output_data["content"]
            # Check if content looks like markdown-wrapped JSON
            if "```json" in content_str or (content_str.strip().startswith("{") and "```" in content_str):
                parsed_json, error = repair_and_parse_json(content_str, context=context)
                if parsed_json:
                    logger.info(f"[OUTPUT_PARSER] Extracted JSON from markdown-wrapped content")
                    output_data = parsed_json
                else:
                    logger.error(f"[OUTPUT_PARSER] Failed to extract JSON from markdown content: {error}")
                    # CRITICAL: If JSON extraction fails, we can't proceed - raise error
                    raise ValueError(
                        f"Failed to extract valid JSON from agent output. "
                        f"This indicates the LLM returned malformed JSON that couldn't be repaired. "
                        f"Error: {error}. "
                        f"Content preview: {content_str[:500]}"
                    )
        # Also handle case where output_data is directly a string with markdown-wrapped JSON
        elif isinstance(output_data, str):
            if "```json" in output_data or (output_data.strip().startswith("{") and "```" in output_data):
                parsed_json, error = repair_and_parse_json(output_data, context=context)
                if parsed_json:
                    logger.info(f"[OUTPUT_PARSER] Extracted JSON from markdown-wrapped string")
                    output_data = parsed_json
                else:
                    logger.error(f"[OUTPUT_PARSER] Failed to extract JSON from markdown string: {error}")
                    # CRITICAL: If JSON extraction fails, we can't proceed - raise error
                    raise ValueError(
                        f"Failed to extract valid JSON from agent output. "
                        f"This indicates the LLM returned malformed JSON that couldn't be repaired. "
                        f"Error: {error}. "
                        f"Content preview: {output_data[:500]}"
                    )
        
        # Convert output_data to dict format for downstream processing
        # Return dict instead of BaseArtifactAIGenerated to match original code behavior
        if output_data and isinstance(output_data, dict):
            # Validate against artifact model if output_data has correct structure (but return dict, not model)
            if output_data.get("type") and output_data.get("dataModel") is not None:
                try:
                    validated = artifact_model.model_validate(output_data)
                    # Return dict (model_dump) to match original code behavior
                    return validated.model_dump(by_alias=True) if hasattr(validated, 'model_dump') else validated
                except Exception as e:
                    logger.warning(f"[OUTPUT_PARSER] Failed to validate output_data as BaseArtifactAIGenerated: {e}")
                    # Return dict as-is if validation fails (lenient mode)
                    return output_data
            else:
                # Return dict as-is if not fully structured
                return output_data
        
        # Return None if we couldn't parse
        return None


# Singleton instance
_agent_output_parser: Optional[AgentOutputParser] = None
_parser_lock = threading.Lock()


def get_agent_output_parser() -> AgentOutputParser:
    """Get singleton agent output parser instance (thread-safe)."""
    global _agent_output_parser
    if _agent_output_parser is None:
        with _parser_lock:
            if _agent_output_parser is None:
                _agent_output_parser = AgentOutputParser()
    return _agent_output_parser

