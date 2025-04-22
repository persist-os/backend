# Content Backend System

This is the backend system for Content, a comprehensive AI content creation support app. Built with FastAPI and leveraging the Agno framework for AI agents, this system provides intelligent insights, content analysis, and user engagement features. It integrates with various APIs, including YouTube (Data and Analytics) and potentially others, using models like Google Gemini via Vertex AI for advanced analysis.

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

## Running the Application

Start the FastAPI server:

```bash
# Make sure you're in the root directory of the project
uvicorn app.main:app --reload
```

The server will be available at `http://127.0.0.1:8000`

Note: The command uses `app.main:app` because the main.py file is located in the app directory. This tells uvicorn to look for the FastAPI application instance named `app` in the `main.py` file within the `app` directory.

## Testing

To test the Convex toolkit:

Go to test_request.py and run each test individually (use PyCharm for easy debugging)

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

Deploying to Cloud Run:

``` bash
gcloud run deploy content-backend --source . --platform managed --region us-central1
```

Getting token for Google Cloud Run:

``` bash
gcloud auth print-identity-token
```

Put this token in the Authorization header of the request to the backend.

## API Documentation

The live API documentation is available at https://backend.hicontent.co/docs

Once the server is running, you can access:

- Swagger UI: `baseurl/docs`
- ReDoc: `baseurl/redoc`

## Contributing

1. Create a new branch for your feature
2. Make your changes
3. Run tests to ensure everything works
4. Submit a pull request
