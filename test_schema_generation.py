#!/usr/bin/env python3
"""
Test script to validate Pydantic schema generation for Gemini agents.
This helps identify any empty items.type issues before deploying to production.
"""

import json
import sys
import os

# Add the backend-new directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from app.models.youtube_models import YouTubeAnalysisResponse
from app.agents.smart_notes.smart_notes_ideas.agent import SmartNoteIdeasResponse

def check_schema_for_empty_items_type(obj, path="", errors=None):
    """Recursively check schema for empty items.type fields."""
    if errors is None:
        errors = []
    
    if isinstance(obj, dict):
        for key, value in obj.items():
            current_path = f"{path}.{key}" if path else key
            if key == "items" and isinstance(value, dict):
                if not value.get("type") or value.get("type") == "":
                    errors.append(f"Empty items.type at path: {current_path}")
                    print(f"❌ ISSUE: Empty items.type at {current_path}")
                    print(f"   Full items object: {json.dumps(value, indent=2)}")
                else:
                    print(f"✅ OK: items.type = '{value.get('type')}' at {current_path}")
            elif isinstance(value, (dict, list)):
                check_schema_for_empty_items_type(value, current_path, errors)
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            current_path = f"{path}[{i}]"
            check_schema_for_empty_items_type(item, current_path, errors)
    
    return errors

def test_schema(model_class, name):
    """Test schema generation for a specific model."""
    print(f"\n{'='*50}")
    print(f"Testing {name}")
    print(f"{'='*50}")
    
    try:
        schema = model_class.model_json_schema()
        print(f"✅ Schema generated successfully for {name}")
        
        # Check for empty items.type
        errors = check_schema_for_empty_items_type(schema)
        
        if errors:
            print(f"\n❌ FOUND {len(errors)} SCHEMA ISSUES:")
            for error in errors:
                print(f"   - {error}")
            return False
        else:
            print(f"✅ No empty items.type issues found in {name}")
            return True
            
    except Exception as e:
        print(f"❌ Error generating schema for {name}: {e}")
        return False

def main():
    """Run schema validation tests."""
    print("🔍 Testing Pydantic Schema Generation for Gemini Agents")
    print("=" * 60)
    
    all_passed = True
    
    # Test YouTube models
    all_passed &= test_schema(YouTubeAnalysisResponse, "YouTubeAnalysisResponse")
    
    # Test Smart Notes Ideas models
    all_passed &= test_schema(SmartNoteIdeasResponse, "SmartNoteIdeasResponse")
    
    print(f"\n{'='*60}")
    if all_passed:
        print("🎉 ALL TESTS PASSED! Schemas should work in production.")
        sys.exit(0)
    else:
        print("❌ SOME TESTS FAILED! Fix the issues before deploying.")
        sys.exit(1)

if __name__ == "__main__":
    main() 