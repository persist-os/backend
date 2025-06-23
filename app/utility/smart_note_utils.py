import json

def extract_ideas_from_result(result):
    """
    Robustly extract a list of ideas from the agent result, always returning a list of dicts with at least 'content'.
    """
    # 1. If result is a RunResponse with .content
    if hasattr(result, 'content'):
        content = result.content
        # If content is a SmartNoteIdeasResponse
        if hasattr(content, 'ideas_content') and isinstance(content.ideas_content, list):
            ideas_content = content.ideas_content
            ideas_summaries = getattr(content, 'ideas_summaries', [])
            ideas_steps = getattr(content, 'ideas_steps', [])
            ideas_confidence = getattr(content, 'ideas_confidence', [])
            return [
                {
                    "content": ideas_content[i],
                    **({"summary": ideas_summaries[i]} if i < len(ideas_summaries) and ideas_summaries[i] else {}),
                    **({"actionable_steps": ideas_steps} if ideas_steps else {}),
                    **({"confidence": ideas_confidence[i]} if i < len(ideas_confidence) else {})
                }
                for i in range(len(ideas_content))
            ]
        # If content is a dict
        if isinstance(content, dict) and "ideas_content" in content:
            ideas_content = content["ideas_content"]
            ideas_summaries = content.get("ideas_summaries", [])
            ideas_steps = content.get("ideas_steps", [])
            ideas_confidence = content.get("ideas_confidence", [])
            return [
                {
                    "content": ideas_content[i],
                    **({"summary": ideas_summaries[i]} if i < len(ideas_summaries) and ideas_summaries[i] else {}),
                    **({"actionable_steps": ideas_steps} if ideas_steps else {}),
                    **({"confidence": ideas_confidence[i]} if i < len(ideas_confidence) else {})
                }
                for i in range(len(ideas_content))
            ]
    # 2. If result itself is a SmartNoteIdeasResponse
    if hasattr(result, 'ideas_content') and isinstance(result.ideas_content, list):
        ideas_content = result.ideas_content
        ideas_summaries = getattr(result, 'ideas_summaries', [])
        ideas_steps = getattr(result, 'ideas_steps', [])
        ideas_confidence = getattr(result, 'ideas_confidence', [])
        return [
            {
                "content": ideas_content[i],
                **({"summary": ideas_summaries[i]} if i < len(ideas_summaries) and ideas_summaries[i] else {}),
                **({"actionable_steps": ideas_steps} if ideas_steps else {}),
                **({"confidence": ideas_confidence[i]} if i < len(ideas_confidence) else {})
            }
            for i in range(len(ideas_content))
        ]
    # 3. If result is a dict
    if isinstance(result, dict):
        if "ideas_content" in result:
            ideas_content = result["ideas_content"]
            ideas_summaries = result.get("ideas_summaries", [])
            ideas_steps = result.get("ideas_steps", [])
            ideas_confidence = result.get("ideas_confidence", [])
            return [
                {
                    "content": ideas_content[i],
                    **({"summary": ideas_summaries[i]} if i < len(ideas_summaries) and ideas_summaries[i] else {}),
                    **({"actionable_steps": ideas_steps} if ideas_steps else {}),
                    **({"confidence": ideas_confidence[i]} if i < len(ideas_confidence) else {})
                }
                for i in range(len(ideas_content))
            ]
        if "ideas" in result and isinstance(result["ideas"], list):
            # Already in the right format
            return result["ideas"]
    # 4. If result is a string, try to parse as JSON or split lines
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            return extract_ideas_from_result(parsed)
        except Exception:
            # fallback: split lines
            return [{"content": line.strip()} for line in result.split("\n") if line.strip()]
    # 5. If result is a list
    if isinstance(result, list):
        # If list of dicts with 'content', return as is
        if all(isinstance(i, dict) and "content" in i for i in result):
            return result
        # Otherwise, treat as list of strings
        return [{"content": str(idea)} for idea in result]
    # 6. Fallback
    return [{"content": str(result)}] 