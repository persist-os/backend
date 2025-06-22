"""
Test Runner for Smart Notes Typed Agents.

Demonstrates the functionality of each specialized agent with sample notes
that match the schema requirements.
"""
import asyncio
import json
import time
from typing import Dict, Any

from app.agents.smart_notes_typed.runner import (
    run_typed_smart_note_agent,
    get_supported_note_types,
    validate_note_schema
)

# Sample notes for each type that comply with the schema
SAMPLE_NOTES = {
    "idea_bank": {
        "content": "AI-powered personal fitness coach that uses computer vision to analyze workout form in real-time. Could integrate with smart mirrors or phone cameras. Market potential for home fitness enthusiasts and people who can't afford personal trainers. Would need to partner with fitness experts for exercise database and form correction algorithms.",
        "title": "AI Fitness Form Coach Concept",
        "type": "idea_bank",
        "tags": ["AI", "fitness", "computer vision", "health tech"],
        "platform": "mobile app",
        "important": True,
        "references": ["fitness market research", "computer vision papers"],
        "userId": "test_user_123",
        "createdAt": time.time(),
        "updatedAt": time.time()
    },
    
    "content_script": {
        "content": "HOOK: 'Ever wondered why your productivity crashes at 3pm?' \nSETUP: Discuss the science behind circadian rhythms and energy cycles\nPROBLEM: Most people fight their natural energy instead of working with it\nSOLUTION: 3 simple strategies to align tasks with energy levels\n1. High-energy morning tasks (creative work)\n2. Low-energy afternoon tasks (admin, emails)\n3. Evening wind-down activities\nCTA: Download our free energy tracking template",
        "title": "Productivity & Energy Cycles Video Script",
        "type": "content_script",
        "tags": ["productivity", "health", "video script", "YouTube"],
        "platform": "YouTube",
        "important": False,
        "references": ["circadian rhythm research", "productivity studies"],
        "userId": "test_user_123",
        "createdAt": time.time(),
        "updatedAt": time.time()
    },
    
    "collaboration_note": {
        "content": "Team Standup Notes - Jan 15, 2024\n\nAttendees: Sarah (PM), Mike (Dev), Lisa (Design), Tom (Marketing)\n\nProgress Updates:\n- Sarah: User research interviews completed, insights being compiled\n- Mike: API integration 80% done, expecting completion by Friday\n- Lisa: New mockups ready for review, scheduled design review for Wed\n- Tom: Campaign metrics looking good, 15% above target CTR\n\nBlocked Items:\n- Mike needs database schema approval from architecture team\n- Lisa waiting for final brand guidelines from leadership\n\nAction Items:\n- Sarah: Schedule user research presentation for next week (Due: Jan 18)\n- Mike: Reach out to John for schema review (Due: Jan 16)\n- Lisa: Follow up with brand team on guidelines (Due: Jan 17)\n- Tom: Prepare Q1 campaign report (Due: Jan 22)",
        "title": "Weekly Team Standup - Product Development",
        "type": "collaboration_note",
        "tags": ["team meeting", "standup", "product development", "action items"],
        "platform": "Slack",
        "important": True,
        "references": ["project timeline", "sprint board"],
        "userId": "test_user_123",
        "createdAt": time.time(),
        "updatedAt": time.time()
    },
    
    "analytics_insight": {
        "content": "Instagram Analytics Review - December 2024\n\nKey Metrics:\n- Followers: 12.5K (+8% from Nov)\n- Engagement Rate: 4.2% (industry avg: 3.1%)\n- Reach: 45K unique accounts\n- Top performing post: 'Morning routine' video (2.1K likes, 185 comments)\n\nTrends Observed:\n- Video content performs 3x better than static images\n- Posts with personal stories get 40% more engagement\n- Optimal posting time: 7-9am and 6-8pm EST\n- Reels are driving 60% of new follower growth\n\nConcerns:\n- Story completion rate dropped to 45% (was 60% in Oct)\n- Comments-to-likes ratio declining slightly\n- Competitor analysis shows they're gaining faster\n\nRecommendations:\n- Increase video content frequency from 2x to 4x per week\n- Test more behind-the-scenes content\n- Experiment with trending audio in Reels\n- Create content series to improve story retention",
        "title": "December Instagram Performance Analysis",
        "type": "analytics_insight",
        "tags": ["Instagram", "analytics", "social media", "performance"],
        "platform": "Instagram",
        "important": True,
        "references": ["competitor analysis report", "industry benchmarks"],
        "userId": "test_user_123",
        "createdAt": time.time(),
        "updatedAt": time.time()
    },
    
    "reflection_journal": {
        "content": "Reflecting on this week's challenges and growth...\n\nThis week I faced a major setback when the client rejected our initial proposal. My first instinct was frustration and self-doubt. But I realized this pattern - I tend to take professional feedback too personally.\n\nWhat I learned:\n- The rejection wasn't about my worth, but about misaligned expectations\n- I should have asked more clarifying questions upfront\n- My team was incredibly supportive - I don't have to handle everything alone\n\nGrowth moments:\n- I caught myself spiraling and used breathing techniques to center\n- Instead of withdrawing, I reached out to my mentor for perspective\n- I turned the feedback into actionable improvements for the next iteration\n\nGoing forward:\n- Set up better discovery calls with clients to understand their vision\n- Practice separating my identity from my work outcomes\n- Continue building my support network - vulnerability creates connection\n\nI'm proud of how I handled this challenge. Six months ago, this would have derailed me for days. Progress isn't always linear, but it's happening.",
        "title": "Weekly Reflection - Handling Professional Setbacks",
        "type": "reflection_journal",
        "tags": ["personal growth", "resilience", "professional development", "mindfulness"],
        "platform": "journal app",
        "important": False,
        "references": ["meditation practice", "mentor conversations"],
        "userId": "test_user_123",
        "createdAt": time.time(),
        "updatedAt": time.time()
    },
    
    "task_checklist": {
        "content": "Q1 Content Strategy Implementation\n\n## High Priority (This Week)\n- [ ] Complete competitor content audit (Due: Jan 18)\n- [ ] Draft 10 blog post headlines for Feb (Due: Jan 19)\n- [ ] Set up analytics tracking for new campaign (Due: Jan 20)\n- [ ] Review and approve video scripts with team (Due: Jan 21)\n\n## Medium Priority (Next 2 Weeks)\n- [ ] Create content calendar template\n- [ ] Research trending hashtags for March campaigns\n- [ ] Schedule Q1 content review meetings\n- [ ] Update brand style guide with new guidelines\n\n## Low Priority (This Month)\n- [ ] Archive old content assets\n- [ ] Organize shared drive folder structure\n- [ ] Update team contact list\n- [ ] Research new content tools\n\n## Waiting On\n- [ ] Legal approval for new campaign copy (waiting on Sarah)\n- [ ] Design assets for blog headers (waiting on design team)\n- [ ] Budget approval for paid promotion (waiting on finance)\n\n## Completed ✓\n- [x] Q4 content performance report\n- [x] Team brainstorm session for Q1 themes\n- [x] Stakeholder presentation prep",
        "title": "Q1 Content Strategy Task List",
        "type": "task_checklist",
        "tags": ["content strategy", "Q1 planning", "tasks", "project management"],
        "platform": "Notion",
        "important": True,
        "references": ["Q1 strategy doc", "team calendar"],
        "userId": "test_user_123",
        "createdAt": time.time(),
        "updatedAt": time.time()
    }
}

async def test_single_agent(note_type: str, note: Dict[str, Any]) -> Dict[str, Any]:
    """Test a single agent with a sample note."""
    print(f"\n{'='*60}")
    print(f"Testing {note_type.upper()} Agent")
    print(f"{'='*60}")
    
    # Validate schema first
    validation = validate_note_schema(note)
    print(f"Schema Validation: {'✓ PASSED' if validation['valid'] else '✗ FAILED'}")
    if validation['errors']:
        print(f"Errors: {validation['errors']}")
    if validation['warnings']:
        print(f"Warnings: {validation['warnings']}")
    
    # Run the agent
    print(f"\nRunning {note_type} agent...")
    result = await run_typed_smart_note_agent(note, user_id="test_user_123")
    
    if result['success']:
        print("✓ Agent execution successful")
        print(f"Agent used: {result['data']['agent_used']}")
        print(f"Processing time: {time.time() - result['data']['processed_at']:.2f}s ago")
        print("\nAnalysis Preview (first 200 chars):")
        print("-" * 40)
        analysis = result['data']['analysis']
        print(f"{analysis[:200]}{'...' if len(analysis) > 200 else ''}")
    else:
        print("✗ Agent execution failed")
        print(f"Error: {result['error']}")
    
    return result

async def run_all_tests():
    """Run tests for all agent types."""
    print("Smart Notes Typed Agent Test Suite")
    print("=" * 60)
    
    # Show supported types
    supported_types = get_supported_note_types()
    print(f"Supported note types: {', '.join(supported_types)}")
    
    results = {}
    
    # Test each agent type
    for note_type, sample_note in SAMPLE_NOTES.items():
        try:
            result = await test_single_agent(note_type, sample_note)
            results[note_type] = result
        except Exception as e:
            print(f"✗ Error testing {note_type}: {str(e)}")
            results[note_type] = {"success": False, "error": str(e)}
    
    # Summary
    print(f"\n{'='*60}")
    print("TEST SUMMARY")
    print(f"{'='*60}")
    
    successful = sum(1 for r in results.values() if r.get('success', False))
    total = len(results)
    
    print(f"Successful tests: {successful}/{total}")
    
    for note_type, result in results.items():
        status = "✓ PASSED" if result.get('success', False) else "✗ FAILED"
        print(f"{note_type:20} {status}")
    
    return results

if __name__ == "__main__":
    # Run the test suite
    asyncio.run(run_all_tests()) 