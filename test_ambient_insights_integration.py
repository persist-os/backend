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
                    # Handle RunResponse objects from direct agent.run() calls
                    if hasattr(response, 'content') and hasattr(response.content, 'status'):
                        # This is a RunResponse containing an AmbientInsightsResponse
                        insights_response = response.content
                        print(f"✅ {agent_type.title()} Agent Response Generated")
                        print(f"Status: {insights_response.status}")
                        insight_count = len(insights_response.insights) if insights_response.insights else 0
                        print(f"Generated {insight_count} insights")
                        
                        # Display full AI response details
                        print(f"\n📋 FULL {agent_type.upper()} AGENT RESPONSE:")
                        print("=" * 60)
                        if insights_response.insights and insight_count > 0:
                            for i, insight in enumerate(insights_response.insights, 1):
                                print(f"\n🔍 Insight {i}:")
                                print(f"   Title: {insight.title}")
                                print(f"   Content: {insight.content}")
                                if hasattr(insight, 'category'):
                                    print(f"   Category: {insight.category}")
                                if hasattr(insight, 'recommendation'):
                                    print(f"   Recommendation: {insight.recommendation}")
                        else:
                            print("   ⚠️  No insights generated")
                        
                        if insights_response.error:
                            print(f"   ❌ Error: {insights_response.error}")
                        
                        print("=" * 60)
                        
                        results[agent_type] = {
                            "success": True,
                            "insight_count": insight_count,
                            "status": insights_response.status,
                            "agent_name": agent.name,
                            "insights": [
                                {
                                    "title": insight.title,
                                    "content": insight.content,
                                    "category": getattr(insight, 'category', 'Unknown'),
                                    "recommendation": getattr(insight, 'recommendation', '')
                                } for insight in (insights_response.insights or [])
                            ],
                            "error": insights_response.error
                        }
                    else:
                        # Handle other response types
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
                    # Handle different response types from team coordination
                    if hasattr(result, 'content') and hasattr(result.content, 'status'):
                        # This is a RunResponse containing an AmbientInsightsResponse (like individual agents)
                        insights_response = result.content
                        print(f"✅ Team Response Generated")
                        print(f"Status: {insights_response.status}")
                        insight_count = len(insights_response.insights) if insights_response.insights else 0
                        print(f"Generated {insight_count} insights")
                        
                        # Use insights_response for the rest of the logic
                        result = insights_response
                    elif hasattr(result, 'status') and hasattr(result, 'insights'):
                        # This is already an AmbientInsightsResponse object
                        print(f"✅ Team Response Generated")
                        print(f"Status: {result.status}")
                        insight_count = len(result.insights) if result.insights else 0
                        print(f"Generated {insight_count} insights")
                        
                        # Display full team response details
                        print(f"\n📋 FULL TEAM RESPONSE FOR {scenario['name'].upper()}:")
                        print("=" * 60)
                        if result.insights and insight_count > 0:
                            for i, insight in enumerate(result.insights, 1):
                                print(f"\n🔍 Team Insight {i}:")
                                print(f"   Title: {insight.title}")
                                print(f"   Content: {insight.content}")
                                if hasattr(insight, 'category'):
                                    print(f"   Category: {insight.category}")
                                if hasattr(insight, 'recommendation'):
                                    print(f"   Recommendation: {insight.recommendation}")
                        else:
                            print("   ⚠️  No insights generated by team")
                        
                        if result.error:
                            print(f"   ❌ Error: {result.error}")
                        
                        print("=" * 60)
                        
                        results[scenario['name']] = {
                            "success": True,
                            "insight_count": insight_count,
                            "status": result.status,
                            "insights": [
                                {
                                    "title": insight.title,
                                    "content": insight.content,
                                    "category": getattr(insight, 'category', 'Unknown'),
                                    "recommendation": getattr(insight, 'recommendation', '')
                                } for insight in (result.insights or [])
                            ],
                            "error": result.error
                        }
                    else:
                        # Handle other response types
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
        
        if response and hasattr(response, 'status') and response.status != "error":
            print("✅ Async insight generation successful")
            print(f"Status: {response.status}")
            
            # Display full async response details
            print(f"\n📋 FULL ASYNC INTEGRATION RESPONSE:")
            print("=" * 60)
            if response.insights:
                print(f"Generated {len(response.insights)} insights")
                for i, insight in enumerate(response.insights, 1):
                    print(f"\n🔍 Async Insight {i}:")
                    print(f"   Title: {insight.title}")
                    print(f"   Content: {insight.content}")
                    if hasattr(insight, 'category'):
                        print(f"   Category: {insight.category}")
                    if hasattr(insight, 'recommendation'):
                        print(f"   Recommendation: {insight.recommendation}")
            else:
                print("⚠️  No insights in async response")
            
            if response.error:
                print(f"   ❌ Error: {response.error}")
            
            print("=" * 60)
            
            return {
                "success": True,
                "status": response.status,
                "insight_count": len(response.insights) if response.insights else 0,
                "insights": [
                    {
                        "title": insight.title,
                        "content": insight.content,
                        "category": getattr(insight, 'category', 'Unknown'),
                        "recommendation": getattr(insight, 'recommendation', '')
                    } for insight in (response.insights or [])
                ],
                "error": response.error
            }
        else:
            error_msg = response.error if response and hasattr(response, 'error') else "No response or invalid format"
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
    
    # Comprehensive Summary Report
    print(f"\n" + "=" * 80)
    print(f"📊 COMPREHENSIVE AMBIENT INSIGHTS INTEGRATION TEST REPORT")
    print(f"=" * 80)
    
    passed_tests = 0
    total_tests = len(test_results)
    total_insights_generated = 0
    
    # Detailed analysis of each test
    for test_name, result in test_results.items():
        print(f"\n🔍 {test_name.replace('_', ' ').title().upper()} ANALYSIS:")
        print("-" * 50)
        
        if test_name == "individual_agents":
            # Special handling for individual agents
            if isinstance(result, dict):
                agent_successes = 0
                for agent_type, agent_result in result.items():
                    if isinstance(agent_result, dict):
                        if agent_result.get("success", False):
                            print(f"✅ {agent_type.title()} Agent: SUCCESS")
                            insight_count = agent_result.get("insight_count", 0)
                            print(f"   - Generated {insight_count} insights")
                            print(f"   - Status: {agent_result.get('status', 'Unknown')}")
                            print(f"   - Agent: {agent_result.get('agent_name', 'Unknown')}")
                            total_insights_generated += insight_count
                            
                            # Show insights if available
                            if agent_result.get("insights"):
                                print(f"   - Insights Preview:")
                                for i, insight in enumerate(agent_result["insights"][:2], 1):  # Show first 2
                                    print(f"     {i}. {insight['title']}: {insight['content'][:80]}...")
                            
                            agent_successes += 1
                        else:
                            print(f"❌ {agent_type.title()} Agent: FAILED")
                            if agent_result.get("error"):
                                print(f"   - Error: {agent_result['error']}")
                
                if agent_successes > 0:
                    print(f"\n📈 Individual Agents Summary: {agent_successes}/4 agents successful")
                    passed_tests += agent_successes / 4  # Partial credit
                else:
                    print(f"\n📈 Individual Agents Summary: All agents failed")
            else:
                print(f"❌ Individual agents test failed to run properly")
                
        else:
            # Handle other test types
            if isinstance(result, dict):
                if result.get("success", False):
                    print(f"✅ TEST PASSED")
                    insight_count = result.get("insight_count", 0)
                    print(f"   - Generated {insight_count} insights")
                    print(f"   - Status: {result.get('status', 'Unknown')}")
                    total_insights_generated += insight_count
                    
                    # Show insights if available
                    if result.get("insights"):
                        print(f"   - Insights Preview:")
                        for i, insight in enumerate(result["insights"][:2], 1):  # Show first 2
                            print(f"     {i}. {insight['title']}: {insight['content'][:80]}...")
                    
                    passed_tests += 1
                else:
                    print(f"❌ TEST FAILED")
                    if result.get("error"):
                        print(f"   - Error: {result['error']}")
            else:
                print(f"❌ Test failed to run properly: {result}")
    
    # Overall system health assessment
    print(f"\n" + "=" * 80)
    print(f"🎯 FINAL SYSTEM HEALTH ASSESSMENT")
    print(f"=" * 80)
    
    success_rate = (passed_tests / total_tests) * 100
    print(f"📊 Overall Success Rate: {success_rate:.1f}% ({passed_tests:.1f}/{total_tests} tests)")
    print(f"💡 Total Insights Generated: {total_insights_generated}")
    
    # Detailed component status
    print(f"\n🔧 COMPONENT STATUS:")
    print(f"   • Individual Agents: {'✅ Functional' if any('individual' in str(k) for k in test_results.keys() if test_results[k].get('success', False) if isinstance(test_results[k], dict)) else '❌ Issues detected'}")
    print(f"   • Team Coordination: {'✅ Functional' if test_results.get('team_coordination', {}).get('success', False) else '❌ Issues detected'}")
    print(f"   • Async Integration: {'✅ Functional' if test_results.get('async_integration', {}).get('success', False) else '❌ Issues detected'}")
    print(f"   • Convex Tools: {'✅ Functional' if test_results.get('convex_tools', {}).get('success', False) else '❌ Issues detected'}")
    
    # Recommendations
    print(f"\n💡 RECOMMENDATIONS:")
    if success_rate >= 90:
        print("🎉 EXCELLENT: System is fully functional and ready for production!")
        print("   → All components working as expected")
        print("   → AI agents generating quality insights")
        print("   → Integration layer stable")
    elif success_rate >= 70:
        print("✅ GOOD: System is largely functional with minor issues")
        print("   → Most core functionality working")
        print("   → Some components may need attention")
        print("   → Safe for development/testing use")
    elif success_rate >= 50:
        print("⚠️  MODERATE: System has significant issues that need addressing")
        print("   → Core functionality partially working")
        print("   → Multiple components need fixes")
        print("   → Not recommended for production")
    else:
        print("🚨 CRITICAL: System has major failures requiring immediate attention")
        print("   → Most components not functioning")
        print("   → Requires comprehensive debugging")
        print("   → Not suitable for any use")
    
    # Technical insights
    print(f"\n🔬 TECHNICAL INSIGHTS:")
    print(f"   • Agent Response Format: {'Structured (AmbientInsightsResponse)' if total_insights_generated > 0 else 'Issues with response parsing'}")
    print(f"   • AI Model Performance: {'Generating quality content' if total_insights_generated > 0 else 'Model integration issues'}")
    print(f"   • Tool Integration: {'Convex tools accessible' if test_results.get('convex_tools', {}).get('success', False) else 'Tool integration problems'}")
    
    print(f"\n" + "=" * 80)
    
    return passed_tests == total_tests

if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
