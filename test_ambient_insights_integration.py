#!/usr/bin/env python3
"""
Ambient Insights Integration Test Suite

Comprehensive tests that actually generate responses from each agent to ensure
the complete system works end-to-end. Tests both individual agents and team coordination.
"""

import sys
import os
import asyncio
import json
from typing import Dict, Any

# Add the app directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))

# Sample test data representing a typical user's data bundle
SAMPLE_USER_DATA = {
    "user_id": "test_user_123",
    "notes": [
        {
            "id": "note1",
            "content": "Working on a new AI-powered content creation tool. Need to research competitor analysis and market positioning.",
            "created_at": "2024-01-15T10:30:00Z",
            "tags": ["AI", "content", "startup"]
        },
        {
            "id": "note2", 
            "content": "Had a great conversation with Sarah about sustainable fashion. She mentioned some interesting brands I should check out.",
            "created_at": "2024-01-10T14:20:00Z",
            "tags": ["fashion", "sustainability", "networking"]
        },
        {
            "id": "note3",
            "content": "Learning Python data analysis. Completed pandas tutorial, need to practice with real datasets.",
            "created_at": "2024-01-05T09:15:00Z",
            "tags": ["python", "data", "learning"]
        }
    ],
    "conversations": [
        {
            "id": "conv1",
            "participants": ["user", "mentor"],
            "topic": "Career development in tech",
            "last_message": "Thanks for the advice on transitioning into AI/ML roles",
            "message_count": 15,
            "created_at": "2024-01-12T16:45:00Z"
        },
        {
            "id": "conv2",
            "participants": ["user", "sarah_designer"],
            "topic": "Sustainable fashion collaboration",
            "last_message": "Let's set up a call next week to discuss the project",
            "message_count": 8,
            "created_at": "2024-01-10T14:30:00Z"
        }
    ],
    "persona": {
        "interests": ["AI/ML", "sustainable fashion", "data analysis", "entrepreneurship"],
        "goals": ["Launch AI content tool", "Learn data science", "Build network in sustainability"],
        "skills": ["Product management", "Basic Python", "Design thinking"],
        "learning_style": "Hands-on with structured tutorials",
        "communication_preference": "Direct and actionable advice"
    },
    "sources_used": ["notes", "conversations", "persona"]
}

def test_individual_agents():
    """Test each individual agent can generate insights."""
    print("=== Testing Individual Agents ===")
    
    results = {}
    
    try:
        from app.agents.ambient_insights.agents import connection_agent, reminder_agent, trend_agent, gap_agent
        
        agents = [
            ("connection", connection_agent),
            ("reminder", reminder_agent), 
            ("trend", trend_agent),
            ("gap", gap_agent)
        ]
        
        for agent_type, agent in agents:
            try:
                print(f"\n--- Testing {agent_type.title()} Agent ---")
                print(f"Agent: {agent.name}")
                print(f"Tools: {len(agent.tools)} available")
                
                # Create a simple test message
                test_message = f"""
                === BEGIN USER DATA JSON ===
                {json.dumps(SAMPLE_USER_DATA, indent=2)}
                === END USER DATA JSON ===
                
                Analyze the user data above and generate {agent_type}-focused insights.
                Focus specifically on {agent_type} patterns and provide 2-3 actionable insights.
                """
                
                print("🔄 Generating insights...")
                
                # Run the agent (this will actually call the AI model)
                response = agent.run(test_message)
                
                if response:
                    response_text = ""
                    if hasattr(response, 'content'):
                        response_text = response.content
                    elif hasattr(response, 'text'):
                        response_text = response.text
                    else:
                        response_text = str(response)
                    
                    print(f"✅ {agent_type.title()} Agent Response Generated")
                    print(f"Response length: {len(response_text)} characters")
                    print(f"Preview: {response_text[:200]}...")
                    
                    results[agent_type] = {
                        "success": True,
                        "response_length": len(response_text),
                        "agent_name": agent.name
                    }
                else:
                    print(f"❌ {agent_type.title()} Agent: No response generated")
                    results[agent_type] = {"success": False, "error": "No response"}
                    
            except Exception as e:
                print(f"❌ {agent_type.title()} Agent failed: {str(e)}")
                results[agent_type] = {"success": False, "error": str(e)}
        
        return results
        
    except Exception as e:
        print(f"❌ Individual agent test failed: {e}")
        return {"error": str(e)}

def test_team_coordination():
    """Test the InsightTeam coordination and routing."""
    print("\n=== Testing Team Coordination ===")
    
    try:
        from app.agents.ambient_insights.insight_team import InsightTeam
        
        team = InsightTeam()
        print(f"✅ Team initialized with {team.get_team_info()['agent_count']} agents")
        
        # Test team routing with different types of data to see routing decisions
        test_scenarios = [
            {
                "name": "Connection-focused data",
                "data": {
                    **SAMPLE_USER_DATA,
                    "emphasis": "Multiple overlapping interests and networking conversations"
                }
            },
            {
                "name": "Trend-focused data", 
                "data": {
                    **SAMPLE_USER_DATA,
                    "emphasis": "Recurring patterns in learning and skill development over time"
                }
            }
        ]
        
        results = {}
        
        for scenario in test_scenarios:
            try:
                print(f"\n--- Testing {scenario['name']} ---")
                
                # Format message for team
                message = team._format_user_message(scenario['data'], "test_user_123")
                print("🔄 Running team coordination...")
                
                # Run team (this will route to appropriate agent and generate response)
                result = team.team.run(message, stream=False)
                
                if result:
                    response_content = team._handle_team_response(result)
                    print(f"✅ Team Response Generated")
                    print(f"Response length: {len(response_content)} characters")
                    print(f"Preview: {response_content[:200]}...")
                    
                    results[scenario['name']] = {
                        "success": True,
                        "response_length": len(response_content)
                    }
                else:
                    print(f"❌ No response from team for {scenario['name']}")
                    results[scenario['name']] = {"success": False, "error": "No response"}
                    
            except Exception as e:
                print(f"❌ Team coordination failed for {scenario['name']}: {str(e)}")
                results[scenario['name']] = {"success": False, "error": str(e)}
        
        return results
        
    except Exception as e:
        print(f"❌ Team coordination test failed: {e}")
        return {"error": str(e)}

async def test_async_integration():
    """Test the async generate_insights method."""
    print("\n=== Testing Async Integration ===")
    
    try:
        from app.agents.ambient_insights.insight_team import InsightTeam
        
        team = InsightTeam()
        
        print("🔄 Testing async insight generation...")
        
        # Test the main async method that would be used in production
        response = await team.generate_insights(SAMPLE_USER_DATA, "test_user_123")
        
        if response and response.status != "error":
            print("✅ Async insight generation successful")
            print(f"Status: {response.status}")
            
            if response.insights:
                print(f"Generated {len(response.insights)} insights")
                for i, insight in enumerate(response.insights, 1):
                    print(f"  {i}. {insight.title}: {insight.content[:100]}...")
            else:
                print("⚠️  No insights in response")
            
            return {
                "success": True,
                "status": response.status,
                "insight_count": len(response.insights) if response.insights else 0
            }
        else:
            error_msg = response.error if response else "No response"
            print(f"❌ Async insight generation failed: {error_msg}")
            return {"success": False, "error": error_msg}
            
    except Exception as e:
        print(f"❌ Async integration test failed: {e}")
        return {"success": False, "error": str(e)}

def test_convex_tools_integration():
    """Test that Convex tools are properly integrated and accessible."""
    print("\n=== Testing Convex Tools Integration ===")
    
    try:
        from app.agents.ambient_insights.tools.convex_tools import CONVEX_TOOLS
        from app.agents.ambient_insights.agents import connection_agent
        
        print(f"✅ {len(CONVEX_TOOLS)} Convex tools available")
        
        # Verify tools are attached to agents
        agent_tools = connection_agent.tools
        print(f"✅ Connection agent has {len(agent_tools)} tools attached")
        
        # List available tools
        tool_names = [tool.name for tool in CONVEX_TOOLS]
        expected_tools = [
            "get_user_data_bundle",
            "save_user_insights", 
            "get_user_notes",
            "get_user_persona",
            "get_user_conversations"
        ]
        
        missing_tools = [tool for tool in expected_tools if tool not in tool_names]
        if missing_tools:
            print(f"❌ Missing tools: {missing_tools}")
            return {"success": False, "missing_tools": missing_tools}
        
        print("✅ All expected Convex tools present")
        print(f"Available tools: {', '.join(tool_names)}")
        
        return {
            "success": True,
            "tool_count": len(CONVEX_TOOLS),
            "tools": tool_names
        }
        
    except Exception as e:
        print(f"❌ Convex tools integration test failed: {e}")
        return {"success": False, "error": str(e)}

async def main():
    """Run all integration tests."""
    print("🔍 AMBIENT INSIGHTS INTEGRATION TEST SUITE")
    print("=" * 60)
    print("⚠️  NOTE: These tests make actual API calls to AI models")
    print("=" * 60)
    
    # Run all tests
    test_results = {}
    
    # Test 1: Individual agents
    test_results["individual_agents"] = test_individual_agents()
    
    # Test 2: Team coordination  
    test_results["team_coordination"] = test_team_coordination()
    
    # Test 3: Async integration
    test_results["async_integration"] = await test_async_integration()
    
    # Test 4: Convex tools
    test_results["convex_tools"] = test_convex_tools_integration()
    
    # Summary
    print(f"\n📊 INTEGRATION TEST RESULTS:")
    print("=" * 40)
    
    passed_tests = 0
    total_tests = len(test_results)
    
    for test_name, result in test_results.items():
        if isinstance(result, dict):
            if result.get("success", False):
                print(f"✅ {test_name.replace('_', ' ').title()}: PASS")
                passed_tests += 1
            else:
                print(f"❌ {test_name.replace('_', ' ').title()}: FAIL")
                if "error" in result:
                    print(f"   Error: {result['error']}")
        else:
            # For individual agents, check if any succeeded
            if isinstance(result, dict) and any(r.get("success", False) for r in result.values() if isinstance(r, dict)):
                print(f"✅ {test_name.replace('_', ' ').title()}: PARTIAL PASS")
                passed_tests += 0.5
            else:
                print(f"❌ {test_name.replace('_', ' ').title()}: FAIL")
    
    print(f"\n🎯 FINAL SUMMARY:")
    print(f"Tests passed: {passed_tests}/{total_tests}")
    
    if passed_tests == total_tests:
        print("🎉 ALL INTEGRATION TESTS PASSED - System is fully functional!")
    elif passed_tests > total_tests * 0.7:
        print("✅ Most tests passed - System is largely functional with minor issues")
    else:
        print("⚠️  Multiple test failures - System needs attention")
    
    return passed_tests == total_tests

if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
