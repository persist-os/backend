# HeyContent Feature Rules: Smart Notes

This document details the business logic, AI agent interactions, and technical specifications for the **Smart Notes** feature. It serves as the definitive guide for understanding, maintaining, and extending this core functionality.

---

## 1. Core Concept: The Inline AI Assistant

The Smart Notes feature is centered around a powerful **Inline AI Assistant** that integrates directly into the user's writing workflow. Instead of a separate analysis step, AI capabilities are invoked on-demand from within the note editor.

The assistant unifies three core AI functionalities:

1. **Generic Writing (Ask AI Anything)**: Users can provide any instruction or prompt to the AI based on the current note's content (e.g., "continue writing," "summarize this," "change the tone to be more professional").
2. **Typed Analysis**: For notes that have a specific type (e.g., `Content Script`, `Idea Bank`), users can request structured feedback from a specialist AI agent tailored to that type.
3. **Idea Suggestions**: Users can ask the AI to generate new content ideas based on the context of the note they are currently writing.

---

## 2. AI Agent Architecture

The Inline AI Assistant is orchestrated by the API routes in `app/routes/smart_notes_inline.py`, which delegates tasks to a set of specialized agents.

### 2.1. Generic Writing Agent

- **Agent**: `app.agents.smart_notes_inline.generic_writing_agent`
- **Functionality**: Powers the "Ask AI Anything" feature. It is designed to be a flexible, general-purpose writing assistant.
- **Process**: It takes the current note content, metadata (title, platform, tags), and a specific user prompt. It combines this with the user's persona information to generate a relevant, contextual response or content continuation.

### 2.2. Typed Note Specialists

- **Agents**: Located in `app/agents/smart_notes_typed/`.
- **Functionality**: The inline assistant acts as a proxy to these specialist agents. When a user requests analysis for a typed note (e.g., a `collaboration_note`), the corresponding agent is invoked.
- **Note Types**:
  - `idea_bank`
  - `content_script`
  - `collaboration_note`
  - `analytics_insight`
  - `reflection_journal`
  - `task_checklist`

### 2.3. Idea Suggestion Agent

- **Agent**: `app.agents.smart_notes.smart_notes_ideas.agent.idea_agent`
- **Functionality**: This agent is used to brainstorm new ideas.
- **Process**: It receives the current note content as context and generates a list of new, related ideas that the user can explore.

---

## 3. Utility & Background Agents

### 3.1. Metadata Generation Agent

- **Agent**: `app.agents.smart_notes.metadata_agent.NoteMetadataAgent`
- **Functionality**: A background agent triggered after a note is saved. It analyzes the entire note content to automatically generate a title, a list of relevant tags, and classify the note's type based on the content. This is distinct from the inline agents and is meant to provide a baseline organization for notes without explicit user action.

### 3.2. Type Classification

- **(TODO: Document the `TypeClassifierAgent` and its usage for auto-classifying notes.)**

---

## 4. Data Flow & Storage

1. **Request & Response Models**: All interactions are strictly typed using Pydantic models defined in `app/routes/smart_notes_inline.py` (e.g., `GenericWritingRequest`, `SmartNoteAnalysisRequest`).
2. **Convex Integration**: All note data, including content, titles, and types, is persisted in the Convex database.
3. **Data Access**: The `app/convex_toolkit/api/smart_note_convex.py` module contains all functions for interacting with the Smart Notes table in Convex. It is the designated interface for all database operations.

---

## 5. Key API Endpoints

The feature's functionality is exposed through the router defined in `app/routes/smart_notes_inline.py`. This single file provides a unified interface for all inline AI actions.

- `POST /api/v1/smart-notes-inline/generic-writing`: The endpoint for the "Ask AI Anything" functionality.
- `POST /api/v1/smart-notes-inline/smart-note-analysis`: The proxy endpoint that triggers analysis from a typed-note specialist.
- `POST /api/v1/smart-notes-inline/note-idea-suggestions`: The endpoint for generating new content ideas based on the current note.
- `POST /api/v1/smart-notes/generate-metadata`: A background endpoint designed to be called after a note is saved. It analyzes the note's content to generate and persist a title, tags, and a classified note type.
