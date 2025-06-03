import logging

def check_schema_for_empty_items_type(obj, logger, path=""):
    """
    Recursively checks a schema dict for 'items' fields with missing or empty 'type' keys.
    Logs an error if such a case is found.
    Args:
        obj: The schema object (dict or list)
        logger: The logger to use for error messages
        path: The current path in the schema (for error reporting)
    """
    if isinstance(obj, dict):
        for key, value in obj.items():
            current_path = f"{path}.{key}" if path else key
            if key == "items" and isinstance(value, dict) and not value.get("type"):
                logger.error("[SchemaUtils] Found empty or missing items.type at path: %s", current_path)
            elif isinstance(value, (dict, list)):
                check_schema_for_empty_items_type(value, logger, current_path)
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            current_path = f"{path}[{i}]"
            check_schema_for_empty_items_type(item, logger, current_path) 