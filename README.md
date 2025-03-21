# Content Backend System

This is the backend system for a comprehensive AI content creation support app called Content. It is built with FastAPI and uses the Agno framework for AI agents. The system provides intelligent insights, content analysis, and user engagement features through various AI-powered agents.

## Project Structure

```
backend/
├── app/                    # Main application package
│   ├── agents/            # AI agents for different tasks. These are meant to be used together and individually in the routes. 
│   ├── models/           # Pydantic models for data validation
│   ├── prompts/          # Prompt templates for AI agents
│   ├── routes/           # FastAPI route handlers
│   ├── utility/          # Utility functions and helpers
│   ├── convex_toolkit/   # Toolkit for Convex database operations
│   ├── youtube_comment_toolkit/  # Toolkit for YouTube data
│   └── main.py           # FastAPI application entry point
├── tests/                # Test suite
├── data/                # Data files and resources
├── static/              # Static files for documentation assets
└── requirements.txt     # Python dependencies
```

## Key Components

### AI Agents (`app/agents/`)

- Modular AI agents built using the Agno framework
- Each agent is specialized for specific tasks (Youtube analysis, content analysis, etc.)
- Agents can be configured and reused across different routes
- Uses Groq and OpenAI models for AI processing

### Data Models (`app/models/`)

- Pydantic models for request/response validation
- Structured data schemas for API endpoints
- Type-safe data handling

### Prompts (`app/prompts/`)

- Prompt templates for AI agents
- Organized by agent and functionality
- Easy to modify and maintain

### Toolkits

- **Convex Toolkit**: Handles database operations with Convex
- **YouTube Toolkit**: Manages YouTube data retrieval and processing

### API Routes (`app/routes/`)

- FastAPI route handlers
- Organized by feature/functionality
- Implements business logic and agent coordination

## Setup and Installation

1. Create and activate a Python virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Set up environment variables:

```bash
cp .env.example .env
# Edit .env with your configuration
```

4. Create required directories:

```bash
# Make sure you're in the root directory of the project
mkdir -p static  # Required for FastAPI static files
```

Note: The `static` directory must be created in the root directory of the project (same level as `app/` and `tests/`), not inside any subdirectory.

## Running the Application

Start the FastAPI server:

```bash
# Make sure you're in the root directory of the project
uvicorn app.main:app --reload
```

The server will be available at `http://localhost:8000`

Note: The command uses `app.main:app` because the main.py file is located in the app directory. This tells uvicorn to look for the FastAPI application instance named `app` in the `main.py` file within the `app` directory.

## Testing

Run the test suite:

```bash
cd tests
pytest
```

To test the chat:

```bash
cd tests
python test_chat.py
```

## Development

- The project uses FastAPI for the web framework
- AI agents are built using the Agno framework
- Pydantic for data validation and serialization
- Convex for database operations
- YouTube API integration for content analysis

## API Documentation

Once the server is running, you can access:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Contributing

1. Create a new branch for your feature
2. Make your changes
3. Run tests to ensure everything works
4. Submit a pull request

## License

[Add your license information here]
