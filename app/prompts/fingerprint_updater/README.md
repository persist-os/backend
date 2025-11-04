# Fingerprint Updater Agent

## Purpose
Updates project fingerprints based on new user messages during project conversations. Runs as a post-action after every other message to capture evolving project understanding.

## How It Works

### Trigger
- Automatically triggered by `UpdateProjectFingerprintAction` post-action
- Runs every 2nd message in project conversations (messages 2, 4, 6, etc.)
- Only runs for conversations with a `project_id`

### Process
1. **Fetch Current State**: Gets full project fingerprint from Convex
2. **Extract New Insights**: Agent analyzes user message against current fingerprint
3. **Return Updates**: Agent returns JSON extractions with field/value/confidence
4. **Save Changes**: Updates are merged into fingerprint with timestamp

### Agent Configuration
- **Agent Type**: `fingerprint_updater`
- **Input**: User's message (the actual text they sent)
- **Template Context**:
  - `project_id`: Project ID
  - `user_message`: User's message (also available as input)
  - `current_fingerprint`: Full fingerprint JSON (not summarized!)

### Response Format
Agent returns multiple JSON blocks, one per extraction:

```json
{
  "field": "field_name",
  "value": "new_value",
  "confidence": 0.7,
  "reasoning": "Evidence from message",
  "type": "new|update|refinement"
}
```

Or single empty object if no updates:
```json
{}
```

## Key Principles

### Conservative Updates
- Only extract when there's CLEAR, NEW information
- Minimum confidence: 0.5
- Empty response `{}` if message doesn't add anything new
- Better to miss an update than create noise

### Full Fingerprint Access
- Agent receives the FULL fingerprint (not a summary)
- Prompts decide what to show/use
- No cherry-picking of fields in the code

### High-Value Fields Priority
1. Core identity (domain, complexity_level, core_intention)
2. Timeline (time_horizon, natural_rhythm)
3. Work patterns (collaboration_style, decision_making)
4. Evolution settings (learning_sensitivity, growth_edges, stability_zones)
5. Deliverables (tangible_deliverables, intangible_benefits)

## Files

### `description.txt`
Agent's mission and principles. Emphasizes:
- Conservative extraction (only NEW info)
- Quality over quantity (1-3 solid updates ideal)
- High-value field prioritization

### `instructions.txt`
Detailed extraction guide with:
- Field-by-field priorities
- Data type requirements (arrays must be arrays, numbers must be numbers)
- Extraction examples
- Confidence guidelines
- Output format specification

## Integration

### Called From
`backend/app/agents/shared/post_actions.py` → `UpdateProjectFingerprintAction`

### Uses
- `agent_factory.run_agent()` for execution
- `get_fingerprint_by_project()` to fetch current state
- `call_convex_api()` to save updates

### Saves To
Convex via `api/project-fingerprint/update` endpoint

## Example Flow

```
User: "Actually, I want to create a video course on this too"

Agent extracts:
{
  "field": "tangible_deliverables",
  "value": ["video course"],
  "confidence": 0.9,
  "reasoning": "User explicitly mentioned new deliverable",
  "type": "new"
}

Result: Fingerprint updated with new deliverable + timestamp
```

## Related

- Original extraction: `project_extraction/` agent (initial fingerprint creation)
- Service: `fingerprint_updater.py` (batch update service)
- Post-actions: `post_actions.py` (triggers this agent)

