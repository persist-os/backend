#!/usr/bin/env python3
"""
Simple test to validate Pydantic schema generation for list fields.
"""

from typing import List, Optional
from pydantic import BaseModel, Field
import json

# Test models with the patterns that are likely causing issues

# NEW SIMPLIFIED MODEL - should not have empty items.type issues
class SmartNoteIdeasResponse(BaseModel):
    """Simplified response model to avoid Gemini schema issues with nested objects in lists."""
    ideas_content: List[str] = Field(default_factory=list, description="List of content ideas")
    ideas_summaries: List[str] = Field(default_factory=list, description="List of idea summaries")
    ideas_steps: List[str] = Field(default_factory=list, description="List of actionable steps for all ideas combined")

class CommentAnalysis(BaseModel):
    commentSectionScore: int = Field(description="Score rating the comment section quality")
    keyTakeaways: List[str] = Field(default_factory=list, description="Key takeaways from comments")
    questions: List[str] = Field(default_factory=list, description="Questions found in comments")

class YouTubeAnalysisResponse(BaseModel):
    mainTopics: List[str] = Field(default_factory=list, description="Main topics covered in the video")
    contentType: str = Field(description="Type of content")
    audienceReaction: CommentAnalysis = Field(description="Analysis of audience reaction from comments")

def check_for_empty_items_type(obj, path=""):
    """Check for empty items.type in schema."""
    issues = []
    
    if isinstance(obj, dict):
        for key, value in obj.items():
            current_path = f"{path}.{key}" if path else key
            if key == "items" and isinstance(value, dict):
                if not value.get("type") or value.get("type") == "":
                    issues.append(f"Empty items.type at {current_path}: {value}")
                    print(f"❌ ISSUE: Empty items.type at {current_path}")
                else:
                    print(f"✅ OK: items.type = '{value.get('type')}' at {current_path}")
            elif isinstance(value, (dict, list)):
                issues.extend(check_for_empty_items_type(value, current_path))
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            issues.extend(check_for_empty_items_type(item, f"{path}[{i}]"))
    
    return issues

def test_model(model_class, name):
    """Test a model's schema generation."""
    print(f"\n{'='*50}")
    print(f"Testing {name}")
    print(f"{'='*50}")
    
    try:
        schema = model_class.model_json_schema()
        print(f"✅ Schema generated for {name}")
        
        # Print schema excerpt focusing on list fields
        def find_list_fields(obj, path=""):
            if isinstance(obj, dict):
                if obj.get("type") == "array":
                    print(f"   Array field at {path}: {json.dumps(obj, indent=4)}")
                for key, value in obj.items():
                    if isinstance(value, (dict, list)):
                        find_list_fields(value, f"{path}.{key}" if path else key)
            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    find_list_fields(item, f"{path}[{i}]")
        
        print("\nList/Array fields in schema:")
        find_list_fields(schema)
        
        # Check for issues
        issues = check_for_empty_items_type(schema)
        if issues:
            print(f"\n❌ Found {len(issues)} issues:")
            for issue in issues:
                print(f"   {issue}")
            return False
        else:
            print(f"✅ No empty items.type issues in {name}")
            return True
            
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

def main():
    print("🔍 Testing Simplified Schema Generation")
    
    all_good = True
    all_good &= test_model(SmartNoteIdeasResponse, "SmartNoteIdeasResponse (FIXED)")
    all_good &= test_model(YouTubeAnalysisResponse, "YouTubeAnalysisResponse")
    
    print(f"\n{'='*60}")
    if all_good:
        print("🎉 All schemas look good!")
    else:
        print("❌ Found schema issues - need to fix before production")

if __name__ == "__main__":
    main() 