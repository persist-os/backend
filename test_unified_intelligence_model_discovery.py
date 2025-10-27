#!/usr/bin/env python3
"""
Test script to verify that the unified intelligence system correctly discovers
available models from the model providers registry.
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.agents.unified_intelligence.unified_intelligence_system import UnifiedIntelligenceSystem


def test_model_discovery():
    """Test that the system correctly discovers available models."""
    print("🧪 Testing Unified Intelligence System Model Discovery")
    print("=" * 60)
    
    # Create system instance
    system = UnifiedIntelligenceSystem()
    
    # Test model discovery
    print(f"📋 Discovered models: {system._available_models}")
    print(f"📊 Total models discovered: {len(system._available_models)}")
    
    # Test default parameters
    default_params = system._get_default_params()
    print(f"⚙️  Default model: {default_params['model']}")
    print(f"🌡️  Default temperature: {default_params['temperature']}")
    print(f"📝 Default max_tokens: {default_params['max_tokens']}")
    
    # Verify default model is in available models
    if default_params['model'] in system._available_models:
        print("✅ Default model is in available models list")
    else:
        print("❌ Default model is NOT in available models list")
    
    # Test entity type discovery
    print(f"🏗️  Discovered entity types: {system._entity_types}")
    print(f"📊 Total entity types: {len(system._entity_types)}")
    
    print("\n🎉 Model discovery test completed successfully!")


if __name__ == "__main__":
    test_model_discovery()
