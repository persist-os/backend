"""
Examples of using the centralized Convex routes system.

This file demonstrates various ways to use the new centralized route definitions
for making API calls to Convex.
"""

import asyncio
from typing import Dict, Any
from .routes import ROUTES
from .route_config import get_route_config, build_convex_call, list_all_routes
from .api.route_helper import call_route, convex_api
from .api.base import call_convex_api


async def example_basic_usage():
    """Basic usage examples with the route helper function"""
    
    # Example 1: List all users
    print("=== Example 1: List users ===")
    users_response = await call_route("users.list")
    print(f"Users: {users_response}")
    
    # Example 2: Get user by ID
    print("\n=== Example 2: Get user by ID ===")
    user_id = "test_user_123"
    user_response = await call_route("users.get_by_id", user_id=user_id)
    print(f"User: {user_response}")
    
    # Example 3: Create a new user
    print("\n=== Example 3: Create user ===")
    new_user_response = await call_route("users.create", 
                                        name="John Doe", 
                                        email="john@example.com")
    print(f"New user: {new_user_response}")


async def example_high_level_api():
    """Examples using the high-level ConvexAPI wrapper"""
    
    # Example 1: User operations
    print("=== High-level API: User operations ===")
    
    # List users
    users = await convex_api.users.list()
    print(f"Users: {users}")
    
    # Get specific user
    user = await convex_api.users.get_by_id("test_user_123")
    print(f"User: {user}")
    
    # Create user with optional image
    new_user = await convex_api.users.create(
        name="Jane Smith",
        email="jane@example.com",
        image="https://example.com/avatar.jpg"
    )
    print(f"New user: {new_user}")
    
    # Example 2: Chat operations
    print("\n=== High-level API: Chat operations ===")
    
    user_id = "test_user_123"
    
    # Create conversation
    conversation = await convex_api.chat.create_conversation(
        user_id=user_id,
        title="Test Conversation",
        messages=[]
    )
    print(f"New conversation: {conversation}")
    
    # List user conversations
    conversations = await convex_api.chat.list_user_conversations(user_id, limit=10)
    print(f"User conversations: {conversations}")


async def example_route_config_direct():
    """Examples using route configurations directly"""
    
    print("=== Direct route config usage ===")
    
    # Get route configuration
    route = get_route_config("users.get_by_id")
    print(f"Route path template: {route.path}")
    print(f"Route method: {route.method.value}")
    print(f"Required params: {route.required_params}")
    print(f"Path params: {route.path_params}")
    
    # Build path with parameters
    user_id = "test_user_123"
    path = route.build_path(user_id=user_id)
    args = route.build_args()
    
    print(f"Built path: {path}")
    print(f"Args: {args}")
    
    # Make the API call
    response = await call_convex_api(path, route.method.value, args)
    print(f"Response: {response}")


async def example_complex_routes():
    """Examples with more complex routes that have many parameters"""
    
    print("=== Complex route examples ===")
    
    # Example 1: Persona crystallization
    user_id = "test_user_123"
    conversation_id = "conv_456"
    traces = [
        {
            "trace_id": "trace_1",
            "trace_type": "preference",
            "verbatim_quote": "I prefer morning meetings",
            "extracted_insight": "User prefers morning meetings",
            "confidence": 0.8
        }
    ]
    
    trace_response = await call_route("persona_crystallization.store_traces",
                                     user_id=user_id,
                                     conversation_id=conversation_id,
                                     traces=traces)
    print(f"Stored traces: {trace_response}")
    
    # Example 2: Smart notes with filtering
    notes_response = await call_route("smart_notes.list_user_notes",
                                     user_id=user_id,
                                     numItems=20,
                                     type="analysis",
                                     important=True,
                                     sortField="_creationTime",
                                     sortOrder="desc")
    print(f"Filtered notes: {notes_response}")
    
    # Example 3: Project fingerprint creation
    project_id = "proj_789"
    fingerprint_data = {
        "name": "AI Assistant Project",
        "description": "Building an intelligent assistant",
        "domain": "artificial_intelligence",
        "complexity_level": "high",
        "collaboration_style": "agile",
        "time_horizon": "6_months",
        "primary_pattern": "research_and_development",
        "working_style": ["deep_focus", "collaborative"],
        "decision_making": "data_driven",
        "energy_patterns": "morning_focused",
        "core_intention": "Create helpful AI assistant",
        "success_vision": "Widely adopted AI tool",
        "value_creation": "Productivity enhancement",
        "personal_growth": ["technical_skills", "project_management"],
        "natural_rhythm": "sprint_based",
        "key_phases": ["research", "prototype", "testing", "deployment"],
        "flexibility_preference": "structured_with_room_for_creativity",
        "tangible_deliverables": ["working_prototype", "documentation"],
        "intangible_benefits": ["learning", "experience"],
        "measurement_approach": "metrics_and_user_feedback",
        "sharing_intention": "open_source",
        "cognitive_load_preference": "moderate",
        "information_density": "detailed_when_needed",
        "motivation_style": ["progress_tracking", "milestone_celebrations"],
        "feedback_frequency": "weekly",
        "learning_sensitivity": "high",
        "change_triggers": ["user_feedback", "technical_breakthroughs"],
        "stability_zones": ["core_architecture", "team_structure"],
        "growth_edges": ["ai_capabilities", "user_experience"],
        "morning_persona": {"focus": "technical_work", "energy": "high"},
        "evening_persona": {"focus": "planning", "energy": "moderate"},
        "event_triggers": ["milestone_completion", "feedback_received"],
        "base_personality": "analytical_and_creative",
        "project_voice": "professional_but_approachable",
        "question_generation_style": "probing_and_clarifying",
        "suggestion_approach": "evidence_based",
        "clarification_method": "examples_and_analogies",
        "dynamic_dimensions": ["scope", "timeline", "features"],
        "user_constraints": ["budget", "timeline"],
        "external_dependencies": ["api_availability", "team_availability"],
        "support_systems": ["mentorship", "community"],
        "potential_obstacles": ["technical_complexity", "scope_creep"],
        "intelligence_version": "1.0.0",
        "status": "active"
    }
    
    fingerprint_response = await call_route("project_fingerprints.create",
                                          project_id=project_id,
                                          user_id=user_id,
                                          **fingerprint_data)
    print(f"Created fingerprint: {fingerprint_response}")


async def example_error_handling():
    """Examples showing error handling and parameter validation"""
    
    print("=== Error handling examples ===")
    
    # Example 1: Missing required parameter
    try:
        await call_route("users.create", name="John")  # Missing 'email'
    except ValueError as e:
        print(f"Parameter validation error: {e}")
    
    # Example 2: Missing path parameter
    try:
        route = get_route_config("users.get_by_id")
        path = route.build_path()  # Missing user_id
    except ValueError as e:
        print(f"Path parameter error: {e}")
    
    # Example 3: Route not found
    try:
        invalid_route = get_route_config("invalid.route.path")
    except KeyError as e:
        print(f"Route not found error: {e}")


async def example_listing_routes():
    """Example showing how to discover available routes"""
    
    print("=== Available routes ===")
    
    # List all routes
    all_routes = list_all_routes()
    
    print(f"Total routes available: {len(all_routes)}")
    print("\nRoute categories:")
    
    # Group by category
    categories = {}
    for route_name, config in all_routes.items():
        category = route_name.split('.')[0]
        if category not in categories:
            categories[category] = []
        categories[category].append((route_name, config))
    
    for category, routes in categories.items():
        print(f"\n{category.upper()}:")
        for route_name, config in routes:
            print(f"  {route_name}: {config.method.value} {config.path}")


async def example_build_convex_call():
    """Example using the build_convex_call helper"""
    
    print("=== build_convex_call helper ===")
    
    # Build call parameters
    path, method, args = build_convex_call("users.create", 
                                          name="Alice", 
                                          email="alice@example.com")
    
    print(f"Path: {path}")
    print(f"Method: {method}")
    print(f"Args: {args}")
    
    # Use with call_convex_api directly
    response = await call_convex_api(path, method, args)
    print(f"Response: {response}")


async def main():
    """Run all examples"""
    
    print("🚀 Convex Centralized Routes Examples\n")
    
    try:
        await example_basic_usage()
        print("\n" + "="*50 + "\n")
        
        await example_high_level_api()
        print("\n" + "="*50 + "\n")
        
        await example_route_config_direct()
        print("\n" + "="*50 + "\n")
        
        await example_complex_routes()
        print("\n" + "="*50 + "\n")
        
        await example_error_handling()
        print("\n" + "="*50 + "\n")
        
        await example_listing_routes()
        print("\n" + "="*50 + "\n")
        
        await example_build_convex_call()
        
    except Exception as e:
        print(f"Error running examples: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    # Run the examples
    asyncio.run(main())
