# Content Backend System

Welcome to the backend system for **Content**, an AI-powered platform designed to assist creators with content generation, analysis, and engagement. This FastAPI application utilizes the Agno framework for modular AI agents, integrates with external services like YouTube, and leverages Google Gemini via Vertex AI for sophisticated AI capabilities.

## Core Features

* **AI-Driven Content Insights:** Analyze YouTube comments, video performance, and other sources to provide actionable insights.
* **Content Generation Assistance:** Help users brainstorm ideas, draft scripts, and refine content using generative AI.
* **Modular Agent Architecture:** Flexible and extensible system using the Agno framework.
* **Database Integration:** Stores and retrieves user data, analysis results, and configurations using Convex.
* **External API Integration:** Connects seamlessly with YouTube Data & Analytics APIs.

## Project Structure

```
backend/
├── app/                    # Main application source code
│   ├── agents/            # Contains modular AI agents built with the Agno framework. Each agent focuses on a specific task (e.g., YouTube comment analysis, text generation).
│   ├── auth/              # Handles authentication (e.g., token validation) and authorization logic.
│   ├── config.py          # Manages application settings and environment variable loading (using Pydantic's BaseSettings).
│   ├── convex_toolkit/    # Provides tools and utilities for interacting with the Convex database (schemas, query helpers).
│   ├── docs_config.py     # Defines configuration for generating API documentation (Swagger UI / ReDoc).
│   ├── models/            # Defines Pydantic models for API request/response validation and data structuring.
│   ├── prompts/           # Stores prompt templates used by the AI agents, organized by agent/functionality.
│   ├── rate_limiter/      # Implements rate limiting logic to protect API endpoints.
│   ├── routes/            # Defines FastAPI API endpoints (routers), coordinating agent calls and business logic.
│   ├── tests/             # Contains integration or unit tests specific to components within the 'app' module.
│   ├── utility/           # General utility functions, helpers, and shared resources (e.g., prompt loading, credential management).
│   ├── youtube_toolkit/   # Provides tools for interacting with the YouTube Data API (fetching comments, video details, etc.).
│   └── main.py            # The main FastAPI application entry point, initializes the app and includes routers.
├── tests/                # Top-level directory for integration and end-to-end tests for the entire application.
├── data/                 # Directory for storing persistent data files or resources (if needed).
├── static/               # Contains static assets, potentially used for API documentation branding or other purposes.
├── .env.example          # Example environment variable file. Copy to .env and fill in your credentials.
├── .env                  # Local environment variables (should be in .gitignore).
└── requirements.txt      # Lists Python package dependencies for the project.
```

## Key Components Explained

### AI Agents (`app/agents/`)

Leverages the **Agno framework** to create modular, reusable AI components. These agents interact with **Google Gemini models via Vertex AI** to perform tasks like:

* Natural Language Processing (NLP) for text analysis (e.g., sentiment analysis of comments).
* Content summarization and generation.
* Data interpretation and insight extraction.
Each agent typically has associated prompt templates in `app/prompts/` and uses utility functions for tasks like API calls or data processing.

### Data Models (`app/models/`)

Uses **Pydantic** models extensively for:

* **API Validation:** Defining the expected structure and data types for incoming requests and outgoing responses.
* **Type Safety:** Ensuring data consistency throughout the application.
* **Data Structuring:** Providing clear schemas for data representation internally.

### Prompts (`app/prompts/`)

Centralized location for all prompts fed to the AI models.

* Organized by agent or feature for maintainability.
* Allows for easy iteration and tuning of AI instructions.
* Loaded dynamically using utility functions (e.g., `app.utility.util_functions.load_prompt`).

### Toolkits (`app/convex_toolkit/`, `app/youtube_toolkit/`)

Specialized modules abstracting interactions with external services or databases:

* **Convex Toolkit:** Simplifies communication with the Convex database backend, handling data fetching and mutations.
* **YouTube Toolkit:** Encapsulates logic for making calls to the YouTube Data API, managing authentication, and parsing responses.

### API Routes (`app/routes/`)

The public-facing interface of the backend, built with **FastAPI**.

* Organized into logical groups using FastAPI Routers.
* Handle incoming HTTP requests, validate data using Pydantic models.
* Orchestrate calls to AI agents, toolkits, and utility functions.
* Return structured JSON responses.

## Technologies Used

* **Backend Framework:** FastAPI
* **AI Framework:** Agno
* **AI Models:** Google Gemini via Vertex AI
* **Data Validation:** Pydantic
* **Database:** Convex
* **External APIs:** YouTube Data API v3
* **Language:** Python 3.x
* **Dependency Management:** pip

## Setup and Installation

1. **Clone the repository:**

    ```bash
    git clone <repository-url>
    cd backend-new # Or your repository directory name
    ```

2. **Create and activate a Python virtual environment:**

    ```bash
    python3 -m venv venv
    source venv/bin/activate
    # On Windows use `venv\Scripts\activate`
    ```

3. **Install dependencies:**

    ```bash
    pip install -r requirements.txt
    ```

4. **Set up environment variables:**
    * Copy the example file: `cp .env.example .env`
    * Edit the `.env` file and provide your specific credentials and configuration values (API keys, database URLs, etc.). **Never commit your `.env` file to version control.**

## Running the Application

1. **Ensure your environment variables are set** in the `.env` file.
2. **Start the FastAPI development server:**

    ```bash
    # Make sure you're in the root directory of the project (e.g., backend-new/)
    uvicorn app.main:app --reload
    ```

    * `--reload`: Enables auto-reloading when code changes. Ideal for development.
    * `--host 0.0.0.0`: Makes the server accessible on your local network.
    * `--port 8000`: Specifies the port to run on.

The server will be available at `http://127.0.0.1:8000` (or `http://<your-local-ip>:8000`).

## Testing

* **App-specific tests:** Run tests located within `app/tests/`.
* **Integration/End-to-end tests:** Execute tests from the top-level `tests/` directory.

    ```bash
    # Example: Navigate to the tests directory and run a specific test file
    cd tests
    python -m pytest test_some_feature.py # Or use your test runner commands
    ```

* Refer to specific test file comments or documentation for detailed instructions (e.g., setting up test data for `test_request.py`).

* **Stripe Webhook System:**
    Production-ready webhook handling with complete event tracking in Convex. All 20 critical webhook events are handled with automatic error logging, processing metrics, and retry capabilities.
    
    To test Stripe webhooks locally, use the following command:
    ```bash
    stripe listen --forward-to localhost:8000/api/v1/subscription/webhook
    ```
    
    **Supported Events (20 total):**
    - **Subscription**: created, updated, deleted, paused, resumed, trial_will_end
    - **Invoice**: created, finalized, payment_succeeded, payment_failed, payment_action_required
    - **Payment**: payment_method attached/detached, payment_intent succeeded/failed
    - **Customer**: updated, deleted
    - **Checkout**: async_payment_succeeded/failed
    
    **Features:**
    - Complete webhook event tracking in Convex `webhook_events` table
    - Automatic error logging with full stack traces
    - Processing duration metrics and monitoring
    - Failed webhook retry capability
    - Privacy-aware logging (redacts sensitive data)
    - Request metadata tracking (IP, user agent)
    
    **Configuration:**
    - Set `STRIPE_WEBHOOK_SECRET` environment variable for signature verification
    - Webhook endpoint: `/api/v1/subscription/webhook`
    - All events are processed asynchronously and synced to Convex database
    
    See `/.cursor/STRIPE_WEBHOOK_IMPLEMENTATION_COMPLETE.md` for full documentation.

## Development Practices

* Follow standard Python coding conventions (PEP 8).
* Write clear, concise code with appropriate type hints.
* Add unit or integration tests for new features or significant changes.
* Keep dependencies updated.
* Use the Agno framework conventions for agent development.
* Manage prompts effectively in the `app/prompts` directory.

## Deployment (Example: Google Cloud Run)

1. **Ensure your code is committed and pushed to your repository.**
2. **Use the Google Cloud SDK (gcloud):**

    ```bash
    # Deploy the service (replace placeholders)
    gcloud run deploy content-backend --source . --platform managed --region us-central1 
    ```

## API Documentation

Once the server is running locally or deployed, interactive API documentation is available:

* **Swagger UI:** `http://127.0.0.1:8000/docs`
* **ReDoc:** `http://127.0.0.1:8000/redoc`

Live docs at 

* **Swagger UI:** `https://backend.hicontent.co/docs`
* **ReDoc:** `https://backend.hicontent.co/redoc`


## Contributing

Contributions are welcome! Please follow these steps:

1. Fork the repository.
2. Create a new branch for your feature or bug fix (`git checkout -b feature/your-feature-name`).
3. Make your changes, adhering to the development practices.
4. Ensure all tests pass.
5. Commit your changes with clear messages.
6. Push your branch to your fork.
7. Submit a pull request to the main repository.
