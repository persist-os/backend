"""
Central ID Validation Utility for Python Backend

Provides consistent validation and type handling for both string IDs and Convex IDs
across the entire Python backend. This utility standardizes ID validation patterns
and eliminates duplicate validation logic.

Usage Examples:
- validate_convex_id(id_value) # Validates Convex ID format
- is_valid_convex_id(id_value) # Boolean check
- normalize_id(id_value) # Handles both string and Convex IDs
- handle_legacy_id(id_value, context="function_name") # Migration helper
"""

import re
import logging
from typing import Optional, Union, List, Dict, Any, TypeVar, Generic
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)

# Type aliases for better readability
ConvexId = str
FlexibleId = Union[str, ConvexId, None]

class IdType(Enum):
    """Types of IDs we can encounter"""
    CONVEX = "convex"
    STRING = "string"
    INVALID = "invalid"

@dataclass
class IdValidationResult:
    """Result of ID validation operations"""
    is_valid: bool
    id_value: Optional[str] = None
    error: Optional[str] = None
    id_type: IdType = IdType.INVALID
    
    def __bool__(self) -> bool:
        """Allow using result in boolean context"""
        return self.is_valid

@dataclass
class IdValidationConfig:
    """Configuration for ID validation behavior"""
    allow_strings: bool = False
    strict_convex_only: bool = True
    custom_validation: Optional[callable] = None
    warn_on_legacy: bool = True

# Default validation configurations
DEFAULT_CONFIG = IdValidationConfig()
MIGRATION_CONFIG = IdValidationConfig(allow_strings=True, strict_convex_only=False)
LEGACY_CONFIG = IdValidationConfig(allow_strings=True, strict_convex_only=False, warn_on_legacy=True)

def is_valid_convex_id(id_value: Any) -> bool:
    """
    Checks if a value is a valid Convex ID format.
    Convex IDs typically start with 'z' and are longer than 20 characters.
    
    Args:
        id_value: The value to check
        
    Returns:
        bool: True if valid Convex ID format, False otherwise
    """
    if not isinstance(id_value, str):
        return False
    
    # Convex ID pattern: starts with 'z', length > 20, alphanumeric + underscore + dash
    return (
        id_value.startswith('z') and 
        len(id_value) > 20 and
        re.match(r'^[a-zA-Z0-9_-]+$', id_value) is not None
    )

def validate_id(
    id_value: FlexibleId, 
    table_name: Optional[str] = None,
    config: Optional[IdValidationConfig] = None
) -> IdValidationResult:
    """
    Validates and normalizes an ID value.
    
    Args:
        id_value: The ID to validate
        table_name: Optional table name for better error messages
        config: Validation configuration
        
    Returns:
        IdValidationResult: Validation result with normalized ID if successful
    """
    if config is None:
        config = DEFAULT_CONFIG
    
    table_context = f" for table '{table_name}'" if table_name else ""
    
    # Handle None/empty values
    if not id_value:
        return IdValidationResult(
            is_valid=False,
            error=f"ID is required{table_context}",
            id_type=IdType.INVALID
        )
    
    # Convert to string for validation
    id_str = str(id_value).strip()
    
    if not id_str:
        return IdValidationResult(
            is_valid=False,
            error=f"ID cannot be empty{table_context}",
            id_type=IdType.INVALID
        )
    
    # Check if it's a valid Convex ID
    if is_valid_convex_id(id_str):
        return IdValidationResult(
            is_valid=True,
            id_value=id_str,
            id_type=IdType.CONVEX
        )
    
    # Handle string IDs if allowed
    if config.allow_strings and not config.strict_convex_only:
        # Apply custom validation if provided
        if config.custom_validation and not config.custom_validation(id_str):
            return IdValidationResult(
                is_valid=False,
                error=f"ID failed custom validation{table_context}: {id_str}",
                id_type=IdType.INVALID
            )
        
        # Warn about legacy usage if configured
        if config.warn_on_legacy:
            logger.warning(f"Legacy string ID detected{table_context}: {id_str}. Consider migrating to Convex IDs.")
        
        return IdValidationResult(
            is_valid=True,
            id_value=id_str,
            id_type=IdType.STRING
        )
    
    # Invalid ID format
    return IdValidationResult(
        is_valid=False,
        error=f"Invalid ID format{table_context}: {id_str}. Expected Convex ID format (starts with 'z', length > 20).",
        id_type=IdType.INVALID
    )

def validate_convex_id(
    id_value: FlexibleId, 
    table_name: Optional[str] = None,
    config: Optional[IdValidationConfig] = None
) -> str:
    """
    Validates and returns a Convex ID, raising an exception if invalid.
    
    Args:
        id_value: The ID to validate
        table_name: Optional table name for better error messages
        config: Validation configuration
        
    Returns:
        str: Valid Convex ID
        
    Raises:
        ValueError: If validation fails
    """
    result = validate_id(id_value, table_name, config)
    
    if not result.is_valid or not result.id_value:
        raise ValueError(result.error or f"Invalid ID for table {table_name}")
    
    return result.id_value

def normalize_id(
    id_value: FlexibleId, 
    table_name: Optional[str] = None
) -> Optional[str]:
    """
    Normalizes an ID to a valid format, with flexible handling.
    This is useful for migration scenarios where both formats might exist.
    
    Args:
        id_value: The ID to normalize
        table_name: Optional table name for better error messages
        
    Returns:
        Optional[str]: Normalized ID or None if invalid
    """
    result = validate_id(id_value, table_name, MIGRATION_CONFIG)
    return result.id_value if result.is_valid else None

def validate_ids(
    ids: List[FlexibleId], 
    table_name: Optional[str] = None,
    config: Optional[IdValidationConfig] = None
) -> List[IdValidationResult]:
    """
    Batch validates multiple IDs.
    
    Args:
        ids: List of IDs to validate
        table_name: Optional table name for better error messages
        config: Validation configuration
        
    Returns:
        List[IdValidationResult]: List of validation results
    """
    return [validate_id(id_val, table_name, config) for id_val in ids]

def filter_valid_ids(
    ids: List[FlexibleId], 
    table_name: Optional[str] = None,
    config: Optional[IdValidationConfig] = None
) -> List[str]:
    """
    Filters a list to only valid IDs.
    
    Args:
        ids: List of IDs to filter
        table_name: Optional table name for better error messages
        config: Validation configuration
        
    Returns:
        List[str]: List of valid IDs
    """
    results = validate_ids(ids, table_name, config)
    return [result.id_value for result in results if result.is_valid and result.id_value]

def handle_legacy_id(
    id_value: FlexibleId, 
    table_name: Optional[str] = None,
    context: Optional[str] = None
) -> str:
    """
    Utility for handling legacy string IDs during migration.
    Provides warnings when string IDs are encountered.
    
    Args:
        id_value: The ID to handle
        table_name: Optional table name for better error messages
        context: Optional context for logging (e.g., function name)
        
    Returns:
        str: Valid ID
        
    Raises:
        ValueError: If ID is invalid
    """
    result = validate_id(id_value, table_name, LEGACY_CONFIG)
    
    if not result.is_valid or not result.id_value:
        context_str = f"[{context}] " if context else ""
        table_str = f" for table '{table_name}'" if table_name else ""
        raise ValueError(f"{context_str}Invalid ID{table_str}: {result.error}")
    
    # Additional warning for string IDs in specific contexts
    if result.id_type == IdType.STRING and context:
        logger.warning(f"[{context}] Legacy string ID detected{table_name and f' for table {table_name}' or ''}: {id_value}")
    
    return result.id_value

class TableValidator:
    """Type-safe ID validator for a specific table"""
    
    def __init__(self, table_name: str, config: Optional[IdValidationConfig] = None):
        self.table_name = table_name
        self.config = config or DEFAULT_CONFIG
    
    def validate(self, id_value: FlexibleId) -> IdValidationResult:
        """Validate an ID for this table"""
        return validate_id(id_value, self.table_name, self.config)
    
    def validate_strict(self, id_value: FlexibleId) -> str:
        """Validate and return ID, raising exception if invalid"""
        return validate_convex_id(id_value, self.table_name, self.config)
    
    def normalize(self, id_value: FlexibleId) -> Optional[str]:
        """Normalize an ID for this table"""
        return normalize_id(id_value, self.table_name)
    
    def is_valid(self, id_value: FlexibleId) -> bool:
        """Check if an ID is valid for this table"""
        return validate_id(id_value, self.table_name, self.config).is_valid
    
    def handle_legacy(self, id_value: FlexibleId, context: Optional[str] = None) -> str:
        """Handle legacy IDs with warnings"""
        return handle_legacy_id(id_value, self.table_name, context)
    
    def filter_valid(self, ids: List[FlexibleId]) -> List[str]:
        """Filter list to only valid IDs"""
        return filter_valid_ids(ids, self.table_name, self.config)

# Pre-created validators for common tables
user_id_validator = TableValidator("users")
note_id_validator = TableValidator("notes")
project_id_validator = TableValidator("projects")
crystal_id_validator = TableValidator("crystals")
shard_id_validator = TableValidator("crystal_shards")
formation_run_id_validator = TableValidator("crystal_formation_runs")

# Migration-friendly validators
migration_user_validator = TableValidator("users", MIGRATION_CONFIG)
migration_note_validator = TableValidator("notes", MIGRATION_CONFIG)
migration_project_validator = TableValidator("projects", MIGRATION_CONFIG)
migration_crystal_validator = TableValidator("crystals", MIGRATION_CONFIG)
migration_shard_validator = TableValidator("crystal_shards", MIGRATION_CONFIG)
migration_formation_validator = TableValidator("crystal_formation_runs", MIGRATION_CONFIG)

def create_validator(table_name: str, config: Optional[IdValidationConfig] = None) -> TableValidator:
    """
    Factory function to create a table validator.
    
    Args:
        table_name: Name of the table
        config: Optional validation configuration
        
    Returns:
        TableValidator: Configured validator for the table
    """
    return TableValidator(table_name, config)

# Common validation patterns
class ValidationPatterns:
    """Common validation configurations for different use cases"""
    
    # Strict Convex-only validation (recommended for new code)
    STRICT_CONVEX = IdValidationConfig(
        allow_strings=False,
        strict_convex_only=True,
        warn_on_legacy=False
    )
    
    # Migration-friendly validation (allows both formats)
    MIGRATION_FRIENDLY = IdValidationConfig(
        allow_strings=True,
        strict_convex_only=False,
        warn_on_legacy=False
    )
    
    # Legacy support with warnings
    LEGACY_WITH_WARNINGS = IdValidationConfig(
        allow_strings=True,
        strict_convex_only=False,
        warn_on_legacy=True
    )

# Utility functions for common patterns
def ensure_convex_id(id_value: FlexibleId, context: str = "") -> str:
    """
    Ensures an ID is in Convex format, with helpful error messages.
    
    Args:
        id_value: The ID to validate
        context: Context for error messages
        
    Returns:
        str: Valid Convex ID
        
    Raises:
        ValueError: If ID is not valid Convex format
    """
    if not is_valid_convex_id(id_value):
        context_str = f" in {context}" if context else ""
        raise ValueError(f"Expected Convex ID format{context_str}, got: {id_value}")
    
    return str(id_value)

def safe_id_extract(obj: Any, id_field: str = "convex_id", fallback_fields: Optional[List[str]] = None) -> Optional[str]:
    """
    Safely extracts an ID from an object, trying multiple field names.
    
    Args:
        obj: Object to extract ID from
        id_field: Primary ID field name
        fallback_fields: Alternative field names to try
        
    Returns:
        Optional[str]: Extracted ID or None if not found
    """
    if fallback_fields is None:
        fallback_fields = ["_id", "id"]
    
    # Try primary field first
    if hasattr(obj, id_field):
        id_value = getattr(obj, id_field)
        if id_value:
            return normalize_id(id_value)
    
    # Try fallback fields
    for field in fallback_fields:
        if hasattr(obj, field):
            id_value = getattr(obj, field)
            if id_value:
                return normalize_id(id_value)
    
    return None

def validate_id_mapping(id_mapping: Dict[str, Any], required_tables: Optional[List[str]] = None) -> Dict[str, List[str]]:
    """
    Validates a mapping of table names to ID lists.
    
    Args:
        id_mapping: Dictionary mapping table names to ID lists
        required_tables: Optional list of required table names
        
    Returns:
        Dict[str, List[str]]: Dictionary of table names to valid ID lists
        
    Raises:
        ValueError: If required tables are missing or IDs are invalid
    """
    if required_tables is None:
        required_tables = []
    
    result = {}
    
    # Check required tables
    for table in required_tables:
        if table not in id_mapping:
            raise ValueError(f"Required table '{table}' missing from ID mapping")
    
    # Validate IDs for each table
    for table_name, ids in id_mapping.items():
        if not isinstance(ids, list):
            raise ValueError(f"IDs for table '{table_name}' must be a list, got {type(ids)}")
        
        valid_ids = filter_valid_ids(ids, table_name)
        result[table_name] = valid_ids
        
        # Log if some IDs were filtered out
        if len(valid_ids) != len(ids):
            logger.warning(f"Filtered out {len(ids) - len(valid_ids)} invalid IDs for table '{table_name}'")
    
    return result
