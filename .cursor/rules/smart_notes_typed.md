---
description: Rules and documentation for the Smart Notes Typed System
globs: ["**/smart_notes_typed/**/*.py", "**/smart_note_typed.py"]
alwaysApply: true
---

# Smart Notes Typed System Documentation

## Overview

The Smart Notes Typed System is a specialized AI analysis framework that routes notes to dedicated agents based on their content type. This system ensures schema compliance and provides targeted analysis optimized for different types of content creation and productivity workflows.

## Key Resources

- **Agent Directory**: `@app/agents/smart_notes_typed/`
- **Route Handler**: `@app/routes/smart_note_typed.py`
- **Prompt Templates**: `@app/prompts/smart_notes_typed/`
- **API Endpoint**: `/api/v1/smart-note-typed/`

## Schema Compliance

The system enforces full compliance with the notes schema:

```typescript
notes: defineTable({
  analysis: v.optional(v.string()),
  content: v.optional(v.string()),
  createdAt: v.float64(),
  important: v.optional(v.boolean()),
  platform: v.optional(v.string()),
  references: v.optional(v.array(v.string())),
  tags: v.array(v.string()),
  title: v.string(),
  titleGenerated: v.optional(v.boolean()),
  type: v.optional(
    v.union(
      v.literal("idea_bank"),
      v.literal("content_script"),
      v.literal("collaboration_note"),
      v.literal("analytics_insight"),
      v.literal("reflection_journal"),
      v.literal("task_checklist")
    )
  ),
  typeGenerated: v.optional(v.boolean()),
  updatedAt: v.float64(),
  userId: v.string(),
})
```

## Agent Types and Specializations

### 1. Idea Bank Agent (`idea_bank`)
- **Purpose**: Analyzes creative concepts, brainstorming content, and innovative opportunities
- **Agent File**: `@app/agents/smart_notes_typed/idea_bank_agent.py`
- **Prompts**: `@app/prompts/smart_notes_typed/idea_bank/`
- **Focus Areas**:
  - Idea classification and innovation assessment
  - Development potential and feasibility analysis
  - Market opportunity identification
  - Expansion and cross-pollination opportunities
  - Actionable development planning

### 2. Content Script Agent (`content_script`)
- **Purpose**: Optimizes structured content plans, video scripts, and social media copy
- **Agent File**: `@app/agents/smart_notes_typed/content_script_agent.py`
- **Prompts**: `@app/prompts/smart_notes_typed/content_script/`
- **Focus Areas**:
  - Narrative structure and flow analysis
  - Production readiness assessment
  - Platform-specific optimization
  - Content enhancement recommendations
  - Performance potential evaluation

### 3. Collaboration Note Agent (`collaboration_note`)
- **Purpose**: Processes team communications, meeting notes, and project discussions
- **Agent File**: `@app/agents/smart_notes_typed/collaboration_note_agent.py`
- **Prompts**: `@app/prompts/smart_notes_typed/collaboration_note/`
- **Focus Areas**:
  - Action item extraction and ownership assignment
  - Communication clarity improvement
  - Team dynamics analysis
  - Project coordination optimization
  - Follow-up planning and process improvement

### 4. Analytics Insight Agent (`analytics_insight`)
- **Purpose**: Interprets data analysis, performance metrics, and analytics insights
- **Agent File**: `@app/agents/smart_notes_typed/analytics_insight_agent.py`
- **Prompts**: `@app/prompts/smart_notes_typed/analytics_insight/`
- **Focus Areas**:
  - Data interpretation and trend identification
  - Performance analysis and benchmarking
  - Audience insights and behavior patterns
  - Optimization opportunity identification
  - Strategic recommendation development

### 5. Reflection Journal Agent (`reflection_journal`)
- **Purpose**: Analyzes personal reflections, learning insights, and retrospectives
- **Agent File**: `@app/agents/smart_notes_typed/reflection_journal_agent.py`
- **Prompts**: `@app/prompts/smart_notes_typed/reflection_journal/`
- **Focus Areas**:
  - Self-awareness assessment and emotional pattern recognition
  - Learning extraction and knowledge gap identification
  - Growth pattern recognition and progress tracking
  - Personal development planning
  - Habit formation and goal setting

### 6. Task Checklist Agent (`task_checklist`)
- **Purpose**: Optimizes to-do lists, project tasks, and workflow management
- **Agent File**: `@app/agents/smart_notes_typed/task_checklist_agent.py`
- **Prompts**: `@app/prompts/smart_notes_typed/task_checklist/`
- **Focus Areas**:
  - Task assessment and clarity optimization
  - Priority management and impact evaluation
  - Workflow optimization and sequencing
  - Productivity enhancement strategies
  - Progress tracking and milestone identification

## System Architecture

### Core Components

1. **Runner (`@app/agents/smart_notes_typed/runner.py`)**:
   - Routes notes to appropriate agents based on type
   - Validates schema compliance
   - Handles error management and logging
   - Provides utility functions for type management

2. **Route Handler (`@app/routes/smart_note_typed.py`)**:
   - Exposes RESTful API endpoints
   - Handles request validation and user authentication
   - Provides system health checks and metadata

3. **Agent Factory**:
   - Each agent is independently configured with specialized prompts
   - Uses consistent Gemini 2.0 Flash model configuration
   - Maintains debug mode for development transparency

### Agent Routing Logic

```python
AGENT_MAP = {
    "idea_bank": idea_bank_agent,
    "content_script": content_script_agent,
    "collaboration_note": collaboration_note_agent,
    "analytics_insight": analytics_insight_agent,
    "reflection_journal": reflection_journal_agent,
    "task_checklist": task_checklist_agent,
}
```

## API Endpoints

### Core Analysis Endpoint
- **POST** `/api/v1/smart-note-typed/analyze`
- **Purpose**: Analyze a note using the appropriate typed agent
- **Authentication**: Required (user_id from request state)
- **Request Body**: `TypedSmartNoteAnalyzeRequest`
- **Response**: Structured analysis with agent metadata

### Utility Endpoints
- **GET** `/api/v1/smart-note-typed/supported-types` - List all supported note types
- **POST** `/api/v1/smart-note-typed/validate` - Validate note schema without analysis
- **GET** `/api/v1/smart-note-typed/agent-info/{note_type}` - Get agent information
- **GET** `/api/v1/smart-note-typed/health` - System health check

## Usage Examples

### Basic Analysis Request

```python
# Example request body
{
  "content": "AI-powered fitness coach using computer vision...",
  "title": "AI Fitness Form Coach Concept",
  "type": "idea_bank",
  "platform": "mobile app",
  "tags": ["AI", "fitness", "computer vision"],
  "important": true,
  "references": ["market research", "cv papers"]
}
```

### Response Structure

```python
{
  "success": true,
  "data": {
    "analysis": "# Idea Bank Analysis\n\n## Executive Summary...",
    "original_note": "AI-powered fitness coach...",
    "note_type": "idea_bank",
    "agent_used": "Idea Bank Agent",
    "processed_at": 1234567890.123
  },
  "metadata": {
    "title": "AI Fitness Form Coach Concept",
    "platform": "mobile app",
    "tags": ["AI", "fitness", "computer vision"],
    "important": true,
    "references": ["market research", "cv papers"],
    "type": "idea_bank",
    "user_id": "user_123"
  }
}
```

## Implementation Best Practices

### 1. Type Selection
- Choose the most specific type that matches the note's primary purpose
- Use `idea_bank` for creative concepts and opportunities
- Use `content_script` for production-ready content plans
- Use `collaboration_note` for team communications and meetings
- Use `analytics_insight` for data analysis and performance reviews
- Use `reflection_journal` for personal growth and introspection
- Use `task_checklist` for productivity and workflow management

### 2. Content Preparation
- Ensure notes have clear, descriptive titles
- Include relevant tags for better context
- Specify the target platform when applicable
- Add references for supporting materials
- Mark important notes for priority handling

### 3. Error Handling
- Always validate schema before analysis
- Handle unsupported note types gracefully
- Provide meaningful error messages to users
- Log errors for debugging and improvement

### 4. Performance Optimization
- Use appropriate agent for each note type to ensure optimal analysis
- Leverage the built-in schema validation to prevent processing errors
- Monitor agent performance through the health check endpoint

## Development Guidelines

### Adding New Agent Types
1. Create new agent file in `@app/agents/smart_notes_typed/`
2. Create corresponding prompt files in `@app/prompts/smart_notes_typed/`
3. Update the `AGENT_MAP` in `runner.py`
4. Update the schema validation in the route handler
5. Add the new type to the supported types list

### Prompt Development
- Follow the established framework structure for each agent type
- Include clear analysis sections and output formatting
- Provide specific guidance for the agent's domain expertise
- Use markdown formatting for structured output
- Test prompts with diverse content samples

### Testing
- Use the built-in test runner: `@app/agents/smart_notes_typed/test_runner.py`
- Test each agent type with representative content samples
- Validate schema compliance for all test cases
- Verify API endpoints respond correctly to various inputs

## Integration Points

### Frontend Integration
- Use the `/supported-types` endpoint to populate type selectors
- Validate notes client-side before submission
- Handle the structured response format appropriately
- Display agent metadata for transparency

### Database Integration
- Store the `analysis` field from the response in the notes table
- Preserve the original `type` field for future routing
- Track `typeGenerated` for automatically classified content
- Update `updatedAt` timestamps when analysis is performed

### Monitoring and Analytics
- Track agent usage patterns by type
- Monitor analysis success rates and error frequencies
- Measure response times for performance optimization
- Collect feedback on analysis quality for prompt improvement 