# 📄 PRD: AI Writing & Analysis Assistant — Inline Notion-Like Command Menu

## Overview

We're building an **inline AI assistant with a Notion-style Command Menu** triggered via `⌘ + K` or `/`, allowing users to:

1. **Ask AI Anything**: continue writing or answer arbitrary prompts.
2. **Request Type-Specific Analysis**: invoke a smart-notes-typed agent to analyze note content.
3. **Request Ideas**: get tailored suggestions for content hooks, remixes, or next steps.

### 🔒 Immutable Principle

> **All outputs are appended — never overwrite user data.**

* `note.body` → append below cursor.
* `note.analysis` → append new `analysis_entry` with timestamp.
* `note.metadata.ideas` → push to array, never replace.

---

## ✨ Available AI Menu Actions

| Action                         | Trigger     | Result Location         | UX Behavior                     | Backend Endpoint |
| ------------------------------ | ----------- | ----------------------- | ------------------------------- | ---------------- |
| Ask AI Anything                | `⌘K` → Menu | `note.body`             | Append inline at cursor         | `POST /api/v1/smart-notes-inline/generic-writing` |
| Request Type-Specific Analysis | `⌘K` → Menu | `note.analysis_log[]`   | Append new entry with timestamp | `POST /api/v1/smart-notes-inline/smart-note-analysis` |
| Request Ideas                  | `⌘K` → Menu | `note.metadata.ideas[]` | Append idea suggestions         | `POST /api/v1/smart-notes-inline/note-idea-suggestions` |

---

## 🧠 AI Agents & Backend Implementation

### ✅ COMPLETED BACKEND IMPLEMENTATION

#### 1. **GenericWritingAgent** ✅
**Purpose:** Continue writing or answer open-ended prompt  
**Route:** `POST /api/v1/smart-notes-inline/generic-writing`  
**Status:** ✅ **IMPLEMENTED**

**Request Model:**
```typescript
interface GenericWritingRequest {
  noteId?: string;           // Optional note ID
  noteContent: string;       // Current note content
  userPrompt: string;        // User's question/request
  title?: string;            // Note title
  platform?: string;        // Platform context
  tags?: string[];           // Note tags
}
```

**Response Model:**
```typescript
interface GenericWritingResponse {
  success: boolean;
  continuation: string;      // Content to append to note.body
  metadata?: {
    user_id: string;
    note_id?: string;
    platform?: string;
    prompt_length: number;
    note_length: number;
  };
}
```

---

#### 2. **SmartNoteTypedRouter (Proxy)** ✅
**Purpose:** Route note to appropriate typed analysis agent  
**Route:** `POST /api/v1/smart-notes-inline/smart-note-analysis`  
**Status:** ✅ **IMPLEMENTED** (Delegates to existing smart-notes-typed system)

**Request Model:**
```typescript
interface SmartNoteAnalysisRequest {
  noteId?: string;
  noteContent: string;       // Current note content
  noteType: string;          // Type: idea_bank, content_script, etc.
  title?: string;
  platform?: string;
  tags?: string[];
}
```

**Response Model:**
```typescript
interface SmartNoteAnalysisResponse {
  success: boolean;
  analysis: string;          // Markdown analysis to append to analysis_log
  type: string;              // Note type analyzed
  metadata?: {
    user_id: string;
    note_id?: string;
    agent_used: string;
    processed_at: number;
  };
}
```

**Storage Format:**
```ts
note.analysis_log.push({ 
  type: response.type, 
  analysis: response.analysis, 
  created_at: Date.now() 
})
```

---

#### 3. **NoteIdeasAgent (Enhanced)** ✅
**Purpose:** Suggest new directions, hooks, prompts with note context  
**Route:** `POST /api/v1/smart-notes-inline/note-idea-suggestions`  
**Status:** ✅ **IMPLEMENTED** (Enhanced with note context)

**Request Model:**
```typescript
interface NoteIdeaSuggestionsRequest {
  noteId?: string;
  noteContent: string;       // Current note content for context
  platform: string;         // Required platform context
  limit?: number;            // Default: 5
}
```

**Response Model:**
```typescript
interface NoteIdeaSuggestionsResponse {
  success: boolean;
  ideas: Array<{
    content: string;         // Main idea content
    summary?: string;        // Brief summary
    actionable_steps?: string[];
    confidence?: number;
  }>;
  metadata?: {
    user_id: string;
    note_id?: string;
    platform: string;
    note_length: number;
    ideas_count: number;
  };
}
```

**Storage:** Each idea gets `note.metadata.ideas.push(idea.content)`

---

## 🔄 Convex Schema Updates

```ts
interface Note {
  _id: string
  body: string
  metadata: {
    ideas: string[]          // ← Array of idea strings
  }
  analysis_log: {            // ← Array of analysis entries
    type: string             // Note type (idea_bank, content_script, etc.)
    analysis: string         // Markdown analysis content
    created_at: number       // Timestamp
  }[]
}
```

All AI responses are **additive**. No field is ever overwritten.

---

## 🧑‍💻 Frontend Integration Guide

### API Base URL
```typescript
const API_BASE = "/api/v1/smart-notes-inline";
```

### Authentication
All endpoints require authentication via the existing system. User ID is extracted from `request.state.user_id`.

### Error Handling
All endpoints return consistent error format:
```typescript
interface APIError {
  detail: string;  // Error message
}
```

Common HTTP status codes:
- `200`: Success
- `400`: Bad Request (validation error)
- `403`: Forbidden (authentication failed)
- `500`: Internal Server Error

### Integration Steps:

1. **Command Menu Trigger**
   - Listen for `⌘K` or `/` in NoteEditor.tsx only
   - Show floating menu with 3 options
   - Handle cursor position tracking

2. **Ask AI Anything Flow**
   ```typescript
   const response = await fetch(`${API_BASE}/generic-writing`, {
     method: 'POST',
     headers: { 'Content-Type': 'application/json' },
     body: JSON.stringify({
       noteContent: currentNoteBody,
       userPrompt: userInput,
       title: noteTitle,
       platform: notePlatform,
       tags: noteTags
     })
   });
   
   const data = await response.json();
   // Append data.continuation to note.body at cursor position
   ```

3. **Type-Specific Analysis Flow**
   ```typescript
   const response = await fetch(`${API_BASE}/smart-note-analysis`, {
     method: 'POST',
     headers: { 'Content-Type': 'application/json' },
     body: JSON.stringify({
       noteContent: currentNoteBody,
       noteType: selectedType, // idea_bank, content_script, etc.
       title: noteTitle,
       platform: notePlatform
     })
   });
   
   const data = await response.json();
   // Add to analysis_log: { type, analysis: data.analysis, created_at: Date.now() }
   ```

4. **Ideas Flow**
   ```typescript
   const response = await fetch(`${API_BASE}/note-idea-suggestions`, {
     method: 'POST',
     headers: { 'Content-Type': 'application/json' },
     body: JSON.stringify({
       noteContent: currentNoteBody,
       platform: notePlatform,
       limit: 5
     })
   });
   
   const data = await response.json();
   // Add each idea to metadata.ideas array
   data.ideas.forEach(idea => note.metadata.ideas.push(idea.content));
   ```

---

## 🧱 UI/UX Design

### Command Menu
* Triggered via `⌘ + K` or `/` at any cursor position in NoteEditor.tsx
* Appears as a floating popover (Notion-style)
* Three options with descriptions:
  * "Ask AI Anything" - Continue writing or get help
  * "Request Type-Specific Analysis" - Analyze with specialized agent
  * "Request Ideas" - Get content suggestions
* ESC to close, arrow keys to navigate

### Insertion UX
* All insertions animated inline
* Undo button visible for 10s after action
* Retry (refresh icon) option on AI failure
* Loading states during API calls
* Error handling with user-friendly messages

---

## ⚙️ System Health & Monitoring

### Health Check Endpoint
`GET /api/v1/smart-notes-inline/health`

Response:
```typescript
{
  success: true,
  data: {
    status: "healthy",
    system: "smart_notes_inline",
    endpoints: [
      "/generic-writing",
      "/smart-note-analysis", 
      "/note-idea-suggestions"
    ]
  }
}
```

---

## ✅ Implementation Status

### Backend ✅ COMPLETE
- [x] Generic Writing Agent created with Gemini 2.0 Flash
- [x] Prompts created (description.txt, instructions.txt)
- [x] API routes implemented with proper error handling
- [x] Integration with existing user context system
- [x] Delegation to smart-notes-typed and smart-notes-ideas
- [x] Added to main.py router configuration
- [x] Proper authentication and user ID extraction

### Frontend 🔄 PENDING
- [ ] Command Menu component creation
- [ ] Keyboard shortcuts (⌘K, /) implementation
- [ ] Cursor position tracking in NoteEditor.tsx
- [ ] API integration with error handling
- [ ] Convex schema updates for analysis_log and ideas arrays
- [ ] UI for undo/retry functionality

### Key Requirements Satisfied
✅ All AI outputs are strictly **appended**, never overwritten  
✅ Convex schema designed to support `analysis_log[]` and `ideas[]`  
✅ All interactions logged and observable (timestamped)  
✅ Command menu logic isolated to NoteEditor.tsx component only  
✅ Full integration with existing user context and agent systems

