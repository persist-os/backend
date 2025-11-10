# HeyContent Backend Rules: main.md

This document provides the global structure, standards, and conventions for the HeyContent backend codebase. Adhering to these rules is essential for maintaining a clean, scalable, and AI-friendly environment.

NEVER guess, always look for similar implementations and follow pre existing patterns that way. review the full prd in detail and the current implemmntation before amking any changes.

---

## 1. Project Overview

The backend is a high-performance, AI-driven platform built with **FastAPI**. It serves as the backbone for the HeyContent application, providing intelligent content analysis, generation, and user engagement features. The system is designed to be modular and scalable, leveraging modern Python practices and a robust set of integrated tools.

- **Framework**: FastAPI
- **AI Integration**: Custom agents built with the `Agno` framework, powered by Google's Gemini models.
- **Database/Data**: Primarily interacts with Convex for data storage and retrieval.
- **Deployment**: Deployed as a containerized application using Docker and Google Cloud Build.

---

## 2. CRITICAL: Convex Save Patterns (ZERO TOLERANCE)

**🚨 MANDATORY READING: `rules/convex_save_patterns.md`**

**95% OF OUR BUGS ARE CONVEX SAVE FAILURES.** Before writing ANY code that saves to Convex, you MUST verify ALL of these:

### Mandatory Pre-Save Checklist

- [ ] **Response handling uses attributes** (`.success`, `.data`, `.error`) NOT dict access (`.get()`)
- [ ] **Creation model excludes auto-generated fields** (no `createdAt`, `updatedAt`, `status`, `_id`)
- [ ] **Pydantic model matches TypeScript validator EXACTLY** (field names, types, optionality)
- [ ] **No overly restrictive validators** (no arbitrary `max_length` on AI-generated fields)
- [ ] **Using correct async function** (not convenience function that returns model)
- [ ] **Proper error handling** (check `.success`, handle `.error`)

### Common Errors → Quick Fixes

| Error | Fix |
|-------|-----|
| `'StandardConvexResponse' object has no attribute 'get'` | Change `response.get("success")` → `response.success` |
| `Object contains extra field 'createdAt'` | Use `CognitiveFieldCreate` instead of `CognitiveField.to_convex_dict()` |
| `Field required` or `Field not found` | Add `alias="camelCase"` to Pydantic, verify TypeScript |
| `String should have at most X characters` | Remove `max_length` from AI-generated fields |
| `missing required positional arguments` | Call async API function, not convenience function |

### Verification Command (MUST run before committing)

```bash
# Should return 0
grep -r "response\.get(" backend/app/routes/ | wc -l
```

### Reference Implementation

**ALWAYS** check `app/convex_toolkit/api/shard_convex.py` - shard saves work correctly. Follow those patterns EXACTLY.

**Read the full guide:** `rules/convex_save_patterns.md`

---

## 3. Directory Structure

The project follows a standard layout to keep code organized and discoverable.

``` bash
backend-new/
├── app/                  # Core application source code
│   ├── agents/           # AI agents (business logic)
│   ├── auth/             # Authentication services (Firebase, JWT)
│   ├── convex_toolkit/   # Toolkit for Convex DB interactions
│   ├── models/           # Pydantic data models
│   ├── prompts/          # Prompt templates for AI agents
│   ├── routes/           # FastAPI API route handlers
│   ├── subscription/     # Stripe subscription and payment logic
│   ├── utility/          # Shared utility functions
│   └── main.py           # FastAPI application entry point
├── tests/                # Unit and integration tests
├── rules/                # Codebase rules and documentation
├── static/               # Static assets
├── .env                  # Environment variables (not committed)
├── requirements.txt      # Python dependencies
├── Dockerfile            # Container definition
└── cloudbuild.yaml       # Google Cloud Build configuration
```

---

## 3. Coding Standards & Conventions

### 3.1. FastAPI & API Routes

- **Application Entry Point**: The main FastAPI instance is created and configured in `app/main.py`.
- **Modular Routes**: API endpoints are defined in separate files within `app/routes/`. Each file should represent a distinct feature (e.g., `app/routes/chat.py`).
- **Routers**: Use `fastapi.APIRouter` to organize endpoints. Routers are imported and included in `app/main.py`.
- **API Versioning**: All production API routes should be prefixed with `/api/v1`.
- **Dependency Injection**: Use FastAPI's `Depends` system for managing dependencies like authentication and database clients.
- **Error Handling**: Return appropriate HTTP status codes and clear error messages.

### 3.2. Pydantic Models

- **Data Validation**: Use Pydantic models for all request and response data validation.
- **Location**: Define models in `app/models/`. For feature-specific models, create a dedicated file (e.g., `app/models/smart_note.py`).
- **Clarity**: Models must include clear, descriptive field names and accurate type hints.

### 3.3. AI Agents & Agno Framework

- **Framework**: AI logic is encapsulated in agents built using the `Agno` framework.
- **Base Class**: Agents should inherit from `agno.agent.Agent`.
- **Location**: Each agent should reside in its own file under a relevant subdirectory in `app/agents/` (e.g., `app/agents/smart_notes/agent.py`).
- **Initialization**: Agents are configured to use Google Gemini models, with clients and credentials managed via `app/utility/google_credentials.py` and `app/config.py`.

### 3.4. Prompt Management

- **Location**: All prompts are stored as `.txt` files in the `app/prompts/` directory.
- **Structure**: Prompts are organized into subdirectories named after the agent they serve (e.g., `app/prompts/smart_notes/`).
- **Required Files**: Each agent subdirectory in `prompts` should contain at least `instructions.txt` and `description.txt`.
- **Loading Prompts**: Use the `app.utility.util_functions.load_prompt()` or `load_prompts()` functions to load prompts into agents. Never hardcode prompts in agent files.

### 3.5. Configuration

- **Environment Variables**: All configuration values (API keys, database URLs, etc.) must be managed through environment variables.
- **Loading**: Use a `.env` file for local development, loaded by `python-dotenv`.
- **Access**: Access configuration variables through the `app.config` module. **Never** hardcode sensitive values directly in the code.

### 3.6. Testing

- **Location**: All tests are located in the `tests/` directory.
- **Framework**: Use `pytest` for writing and running tests.
- **Naming**: Test files must be named `test_*.py`. Test functions must be named `test_*()`.
- **Coverage**: Aim for high test coverage for all new features and bug fixes.

---

## 4. File Naming Conventions

- **Python Files**: Use `snake_case` (e.g., `smart_note_agent.py`).
- **Directories**: Use `snake_case` (e.g., `app/smart_notes_typed/`).
- **Pydantic Models**: If in a dedicated file, name it after the feature in `snake_case` (e.g., `app/models/persona_models.py`).
- **Test Files**: Prefix with `test_` (e.g., `tests/test_smart_note_api.py`).
