# InsightTeam - Multi-Agent Ambient Insights System

## Overview

The InsightTeam system extends the existing `ambient_insights_agent.py` into a sophisticated multi-agent approach that coordinates four specialized insight agents using Agno's Team functionality. This system provides enhanced insight generation while maintaining 100% backward compatibility with the existing system.

## Architecture

### Specialized Agents

1. **Connection Agent** - Finds semantic connections and relationships between user content
   - Identifies hidden links, patterns, and synergies across notes, conversations, and projects
   - Specializes in revealing meaningful relationships the user might not have noticed

2. **Reminder Agent** - Identifies forgotten, stale, or neglected content that needs attention
   - Surfaces dormant projects, outdated information, and missed opportunities
   - Analyzes content freshness and temporal patterns

3. **Trend Agent** - Identifies patterns, recurring themes, and emerging trends
   - Analyzes temporal patterns, frequency of topics, and evolving interests
   - Provides insights about behavioral patterns and growth trajectories

4. **Gap Agent** - Identifies missing connections, opportunities, and gaps between concepts
   - Finds unexplored relationships and potential areas for development
   - Reveals underutilized resources and potential synergies

### Team Orchestration

The `InsightTeam` class uses Agno's Team functionality with intelligent routing:
- **Mode**: `route` - Selects the single best agent for each request
- **Routing Logic**: Analyzes user data patterns to determine optimal agent selection
- **Fallback**: Gracefully falls back to the original single-agent approach if needed

## Usage

### New Team-Based Approach (Recommended)

```python
from app.agents.ambient_insights.ambient_insights_agent import generate_insights_with_team
from app.models.ambient_insights_models import AmbientInsightRequest

# Create request
request = AmbientInsightRequest(user_id="user123", max_insights=8)

# Generate insights using the multi-agent team
response = await generate_insights_with_team(request)

# Response includes metadata about which approach was used
print(f"Status: {response.status}")  # "team_success", "fallback_success", or "error"
```

### Existing Single-Agent Approach (Still Supported)

```python
from app.agents.ambient_insights.ambient_insights_agent import generate_insights

# Original function works exactly as before
request = AmbientInsightRequest(user_id="user123", max_insights=8)
response = await generate_insights(request)
```

### Direct Team Usage

```python
from app.agents.ambient_insights.insight_team import insight_team

# Use team directly with user data
user_data = await get_ambient_data_bundle(user_id)
response = await insight_team.generate_insights(user_data, user_id)
```

## Key Features

### 1. Intelligent Routing
The team automatically selects the most appropriate specialized agent based on:
- Data richness and interconnections → Connection Agent
- Presence of timestamps and stale content → Reminder Agent  
- Recurring patterns and themes → Trend Agent
- Potential opportunities and missing links → Gap Agent

### 2. Backward Compatibility
- Existing `generate_insights()` function works unchanged
- All existing API contracts are preserved
- No breaking changes to the current system

### 3. Graceful Fallback
- If team coordination fails, automatically falls back to single-agent approach
- Robust error handling ensures system reliability
- Status indicators show which approach was used

### 4. Enhanced Insights
- Specialized agents provide more focused and relevant insights
- Better categorization and recommendations
- Improved personalization based on data patterns

## Response Status Indicators

- `"success"` - Original single-agent approach succeeded
- `"team_success"` - Multi-agent team approach succeeded
- `"fallback_success"` - Team failed, fallback to single-agent succeeded
- `"error"` - Both approaches failed

## File Structure

```
app/agents/ambient_insights/
├── ambient_insights_agent.py      # Original + new integration function
├── insight_team.py                # Team orchestration class
├── test_insight_team.py           # Comprehensive test suite
├── README.md                      # This documentation
└── agents/                        # Specialized agent implementations
    ├── base_insight_agent.py      # Common functionality
    ├── connection_agent.py        # Connection insights
    ├── reminder_agent.py          # Reminder insights
    ├── trend_agent.py             # Trend insights
    └── gap_agent.py               # Gap insights
```

## Configuration

### Team Prompts
Located in `/app/prompts/insight_team/`:
- `description.txt` - Team description for Agno
- `instructions.txt` - Routing logic and agent selection rules

### Agent Prompts  
Each specialized agent has prompts in `/app/prompts/ambient_insights/agents/[agent_name]/`:
- `description.txt` - Agent description
- `instructions.txt` - Agent-specific instructions

## Testing

Run the comprehensive test suite:

```bash
cd backend-new
python -m app.agents.ambient_insights.test_insight_team
```

Tests cover:
- Team configuration validation
- Insight generation functionality
- Integration function testing
- Backward compatibility verification
- Error handling and fallback mechanisms

## Integration Guidelines

### For New Features
- Use `generate_insights_with_team()` for enhanced multi-agent capabilities
- Leverage specialized insights for specific use cases
- Monitor status indicators to understand which approach was used

### For Existing Code
- No changes required - existing code continues to work
- Optionally migrate to team approach for enhanced results
- Gradual migration is supported and recommended

## Error Handling

The system implements robust error handling:

1. **Team Coordination Errors**: Falls back to single-agent approach
2. **Agent-Specific Errors**: Returns appropriate error responses
3. **Data Issues**: Gracefully handles missing or malformed data
4. **Import Errors**: Lazy loading prevents circular import issues

## Performance Considerations

- Team routing adds minimal overhead
- Specialized agents are optimized for their specific tasks
- Fallback ensures system reliability
- Lazy imports optimize startup time

## Monitoring and Logging

The system provides comprehensive logging:
- Team routing decisions
- Agent selection rationale
- Performance metrics
- Error conditions and fallbacks
- Insight generation statistics

All logs use the existing logging infrastructure and patterns.

## Future Enhancements

Potential areas for expansion:
- Dynamic agent weighting based on user feedback
- Multi-agent collaboration (vs. current single-agent routing)
- Custom agent configurations per user
- Real-time insight streaming
- Advanced routing algorithms

## Support

For issues or questions:
1. Check the test suite for examples
2. Review the comprehensive logging output
3. Verify all specialized agents are properly configured
4. Ensure prompt files are in place
5. Test fallback behavior with the original system
