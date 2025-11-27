# HeyContext Backend

> Async-first AI productivity platform with autonomous project execution

## 🎯 Overview

HeyContext is a multi-agent AI platform that enables autonomous project execution through:
- **Living Projects**: Self-managing projects with widget-based automation
- **Multi-Agent Intelligence**: Specialized AI agents for different tasks
- **Background Processing**: Redis-backed async job queue with 17+ job types
- **Real-time Sync**: Convex database with instant frontend updates
- **Multi-Provider LLMs**: Google Gemini, Azure (GPT-4o, Grok, Phi-4), AWS Claude

## 🏗️ Architecture

### Core Systems

#### 1. **Chat Engine** (`app/agents/chat_engine/`)
- Main conversational interface with streaming responses
- Context enrichment using multi-armed bandit learning
- Adaptive model selection based on performance
- Session management and conversation history

#### 2. **Widget System**
- **Generation** (`app/agents/project_widgets/`): AI-powered widget creation from project fingerprints
- **Execution** (`app/agents/widget_agents/`): Background widget execution via job queue
- **Scheduling** (`app/services/widget_scheduler.py`): Scheduled and on-demand runs
- **Orchestration** (`app/services/assignment_orchestrator.py`): Parallel widget coordination

#### 3. **Project Intelligence** (`app/agents/project_fingerprint/`)
- Discovery conversations to understand project goals
- 30+ dimension fingerprinting (domain, patterns, intentions)
- AI-powered widget family generation
- Dynamic project adaptation

#### 4. **Intelligence Processing**
- **Crystals** (`app/agents/persona_crystallization/`): Psychological insights from user interactions
- **Cognitive Fields** (`app/agents/cognitive_field_layered/`): Contextual intelligence layers
- **Stardust** (`app/agents/persona_crystallization/stardust/`): Embryonic insights and patterns
- **Unified Intelligence** (`app/agents/unified_intelligence/`): Intelligence orchestration

#### 5. **Background Jobs** (`app/background_jobs/`)
Redis-backed async processing with auto-discovered executors:
- Widget execution
- Intelligence processing (shards, crystals, cognitive fields)
- Email operations (send, reply tracking)
- Convergence optimization
- ChatGPT import
- Conversation title generation
- Chaos insights generation

**Key Features:**
- Worker pool with configurable concurrency
- Delayed job scheduling
- Job recovery on restart
- Priority-based execution
- Comprehensive error handling

#### 6. **Subscription Management** (`app/subscription/`)
- Stripe integration with webhook handling
- Metered billing (flat fee + overage)
- Plan management (Free, Basic, Pro)
- Usage tracking and enforcement
- Automatic plan sync to Convex

#### 7. **Email Integration**
- **Gmail OAuth** (`app/routes/gmail*.py`): Secure Gmail access
- **Email Campaigns** (`app/agents/email_campaigns/`): Campaign management
- **Reply Tracking** (`app/background_jobs/executors/email_reply_check.py`): Automated reply detection
- **Email Artifacts**: Structured email data

#### 8. **Convergence Runtime** (`app/services/convergence_runtime_service.py`)
- Multi-armed bandit optimization for context strategies
- Adaptive model selection based on performance
- Natural selection evolution for intelligence entities
- Continuous learning and improvement

### Technology Stack

**Backend Framework:**
- **FastAPI**: Modern async web framework
- **Python 3.11+**: Latest Python features
- **Pydantic**: Data validation and settings
- **Uvicorn**: ASGI server

**AI/ML:**
- **Google Gemini**: Via Vertex AI (primary)
- **Azure AI Foundry**: GPT-4o, Grok-4, Phi-4, Llama-4-Scout
- **AWS Bedrock**: Claude models
- **Agno Framework**: Agent orchestration and composition

**Data Layer:**
- **Convex**: Real-time database with reactive queries
- **Redis**: Job queue, caching, rate limiting, distributed locks
- **Vector Embeddings**: Semantic search and similarity matching

**Infrastructure:**
- **Google Cloud Run**: Serverless deployment
- **Cloud Build**: CI/CD pipeline
- **Docker**: Containerization
- **Firebase**: Authentication

## 📁 Project Structure

```
backend/
├── app/
│   ├── agents/                    # AI agent systems
│   │   ├── chat_engine/           # Main chat interface
│   │   ├── widget_agents/         # Widget execution
│   │   ├── project_fingerprint/   # Project discovery
│   │   ├── project_widgets/       # Widget generation
│   │   ├── persona_crystallization/  # Intelligence extraction
│   │   │   ├── crystal_dam/       # Content accumulation
│   │   │   ├── shard_formation/   # Insight extraction
│   │   │   ├── crystal_formation/ # ML clustering + synthesis
│   │   │   └── stardust/          # Embryonic insights
│   │   ├── cognitive_field_layered/  # Context processing
│   │   ├── unified_intelligence/  # Intelligence orchestration
│   │   ├── smart_notes/           # Note processing
│   │   ├── chaos_engine/          # Serendipitous discovery
│   │   ├── translation/           # AI translation
│   │   ├── email_campaigns/       # Email management
│   │   ├── shared/                # Shared utilities
│   │   ├── shared_services/       # Shared services (embeddings, etc.)
│   │   ├── agent_factory.py       # Agent creation
│   │   ├── agent_registry.py      # Agent registration
│   │   └── model_providers.py     # LLM provider abstraction
│   ├── background_jobs/           # Async job processing
│   │   ├── executors/             # Job handlers (auto-discovered)
│   │   ├── types/                 # Job type definitions
│   │   ├── worker_pool.py         # Worker management
│   │   ├── redis_job_queue.py     # Redis queue implementation
│   │   └── delayed_job_scheduler.py  # Delayed execution
│   ├── convex_toolkit/            # Database integration
│   │   ├── api/                   # Convex API wrappers
│   │   └── atomic_operations/     # Thread-safe operations
│   ├── routes/                    # FastAPI endpoints
│   │   ├── chat.py                # Chat endpoints
│   │   ├── widget_*.py            # Widget endpoints
│   │   ├── project_*.py           # Project endpoints
│   │   ├── gmail*.py              # Email endpoints
│   │   └── ...                    # Other routes
│   ├── services/                  # Business logic
│   │   ├── assignment_orchestrator.py  # Widget orchestration
│   │   ├── widget_scheduler.py    # Widget scheduling
│   │   ├── convergence_runtime_service.py  # MAB optimization
│   │   ├── adaptive_model_selector.py  # Model selection
│   │   └── ...                    # Other services
│   ├── models/                    # Pydantic models
│   ├── subscription/              # Stripe integration
│   ├── auth/                      # Firebase authentication
│   ├── rate_limiter/              # Rate limiting
│   ├── prompts/                   # AI prompt templates
│   ├── config.py                  # Configuration
│   └── main.py                    # Application entry point
├── tests/                         # Test suite
├── requirements.txt               # Python dependencies
├── Dockerfile                     # Container configuration
├── cloudbuild.yaml                # Cloud Build config
└── README.md                      # This file
```

## 🚀 Quick Start

### Prerequisites

- Python 3.11 or higher
- Redis server (for background jobs)
- Google Cloud account (for Gemini via Vertex AI)
- Convex account (for database)

### Installation

1. **Clone and setup virtual environment:**
   ```bash
   git clone <repository-url>
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate  # Windows: .venv\Scripts\activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   ```bash
   cp .env.example .env
   # Edit .env with your credentials
   ```

4. **Required environment variables:**
   ```env
   # Convex Database
   CONVEX_URL=https://your-deployment.convex.cloud
   CONVEX_DEPLOYMENT_KEY=your_deployment_key
   
   # Google Cloud (for Gemini)
   GOOGLE_APPLICATION_CREDENTIALS=path/to/service-account.json
   PROJECT_ID=your-gcp-project-id
   GOOGLE_LOCATION=us-central1
   
   # Redis
   REDIS_URL=redis://localhost:6379
   
   # Backend URL
   BACKEND_URL=http://localhost:8000
   
   # Optional: Azure (for GPT-4o, Grok, etc.)
   AZURE_API_KEY=your_azure_key
   AZURE_ENDPOINT=your_azure_endpoint
   
   # Optional: AWS (for Claude)
   AWS_ACCESS_KEY=your_aws_key
   AWS_SECRET_KEY=your_aws_secret
   AWS_REGION=us-east-1
   ```

5. **Start Redis server:**
   ```bash
   redis-server
   ```

6. **Run the development server:**
   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

7. **Access the application:**
   - **API Documentation**: http://localhost:8000/docs
   - **Alternative Docs**: http://localhost:8000/redoc
   - **Health Check**: http://localhost:8000/health

## 📡 API Overview

### Main Endpoint Categories

#### Chat & Messaging
- `POST /api/v1/chat/stream` - Streaming chat with context enrichment
- `POST /api/v1/lab/message` - Thinking lab interface with enhanced context

#### Project & Widgets
- `POST /api/v1/project-widgets/generate` - Generate widgets from project fingerprint
- `POST /api/v1/widget/run` - Execute widget manually
- `GET /api/v1/widget/schedule` - Get widget execution schedules
- `POST /api/v1/projects/{id}/start` - Start project execution
- `POST /api/v1/projects/{id}/wake` - Wake sleeping project

#### Intelligence Processing
- `POST /api/v1/cognitive-field/formation` - Create cognitive fields
- `POST /api/v1/stardust/promote` - Promote stardust to projects
- `POST /api/v1/chaos/generate` - Generate serendipitous insights
- `POST /api/v1/intelligence/process` - Process intelligence entities

#### Background Jobs
- `GET /api/v1/jobs/status` - Job queue status
- `GET /api/v1/jobs/{job_id}` - Get job details
- `GET /api/v1/jobs/stats` - Job statistics

#### Subscription & Billing
- `POST /api/v1/subscription/create` - Create subscription
- `GET /api/v1/subscription/usage` - Get usage metrics
- `POST /api/v1/subscription/webhook` - Stripe webhook handler

#### Email
- `GET /api/v1/gmail/oauth` - Initiate Gmail OAuth
- `POST /api/v1/email/send` - Send email via Gmail
- `GET /api/v1/email/campaigns` - List email campaigns

#### System & Monitoring
- `GET /health` - Basic health check
- `GET /api/v1/system/status` - Detailed system metrics
- `GET /api/v1/convergence/config` - Convergence runtime config

**Complete API documentation available at `/docs` when server is running.**

## 🧪 Testing

```bash
# Run all tests
pytest

# Run with coverage report
pytest --cov=app --cov-report=html

# Run specific test file
pytest tests/test_widget_execution.py

# Run background job tests
pytest tests/test_background_jobs.py

# Run intelligence tests
pytest tests/test_crystal_formation.py
```

## 🛠️ Development Guide

### Adding a New Agent

1. **Create agent directory** in `app/agents/your_agent/`
2. **Implement agent logic** with Agno framework
3. **Register agent** in `app/agents/agent_registry.py`:
   ```python
   AGENT_REGISTRY.register(
       agent_id="your_agent",
       agent_def=AgentDefinition(
           name="Your Agent",
           description="What it does",
           # ... configuration
       )
   )
   ```
4. **Add route** in `app/routes/your_agent.py`
5. **Include router** in `app/main.py`

### Adding a New Background Job

Background jobs are **auto-discovered** - just create an executor file!

1. **Create executor** in `app/background_jobs/executors/your_job.py`:
   ```python
   from app.background_jobs.executors import executor
   
   @executor("your_job_type")
   async def execute_your_job(payload: dict, user_id: str) -> dict:
       """Your job logic here"""
       # Process job
       return {"success": True, "result": "data"}
   ```

2. **Define payload** in `app/background_jobs/types/job_types.py`:
   ```python
   class JobType(str, Enum):
       YOUR_JOB = "your_job_type"
   
   @dataclass
   class YourJobPayload(JobPayload):
       field1: str
       field2: int
   ```

3. **Trigger job** anywhere in your code:
   ```python
   from app.background_jobs.job_trigger import trigger_background_job
   
   job_id = await trigger_background_job(
       job_type=JobType.YOUR_JOB,
       user_id=user_id,
       payload={"field1": "value", "field2": 42}
   )
   ```

That's it! The executor is automatically discovered and registered on startup.

### Adding a New LLM Provider

See `app/agents/ADD_NEW_PROVIDER_EXAMPLE.md` for detailed guide.

**Quick example:**
```python
from app.agents.model_providers import register_provider, ProviderConfig

@register_provider("my_provider")
def create_my_model(config: ProviderConfig):
    return MyModelClass(
        id=config.model_id,
        api_key=config.api_key,
        temperature=config.temperature,
        max_tokens=config.max_tokens
    )
```

Then use it in agent definitions:
```python
AgentDefinition(
    provider="my_provider",
    model_id="my-model-name",
    # ...
)
```

## 🚢 Deployment

### Google Cloud Run

```bash
# Deploy using Cloud Build
gcloud run deploy heycontext-backend \
  --source . \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars ENVIRONMENT=production
```

### Docker

```bash
# Build image
docker build -t heycontext-backend .

# Run container
docker run -p 8000:8000 \
  --env-file .env \
  heycontext-backend
```

### Environment Variables (Production)

**Required:**
- `CONVEX_URL`, `CONVEX_DEPLOYMENT_KEY`
- `GOOGLE_APPLICATION_CREDENTIALS`, `PROJECT_ID`
- `REDIS_URL`
- `ENVIRONMENT=production`

**Optional (for additional providers):**
- `AZURE_API_KEY`, `AZURE_ENDPOINT`
- `AWS_ACCESS_KEY`, `AWS_SECRET_KEY`

## 📊 System Monitoring

### Health Checks

- `GET /health` - Basic health status
- `GET /api/v1/system/status` - Detailed system metrics including:
  - Background job queue status
  - Redis connection status
  - Worker pool health
  - Active job counts

### Background Jobs Monitoring

- `GET /api/v1/jobs/status` - Current queue status
- `GET /api/v1/jobs/stats` - Job execution statistics
- `GET /api/v1/jobs/{job_id}` - Individual job details

### Logs

**Local development:**
```bash
tail -f backend.log
```

**Google Cloud Run:**
```bash
gcloud run logs read heycontext-backend --limit 100 --format json
```

### Performance Metrics

- **Throughput**: 100-1000 shards per user processed efficiently
- **Crystal Formation**: 30-120 seconds (depending on cluster count)
- **Output**: 5-50 crystals per user with intelligent evolution
- **Cost Efficiency**: 95% reduction vs naive embedding approach

## 🔒 Security

- **Authentication**: Firebase authentication on all endpoints
- **CORS**: Configured in `app/cors_config.py` with strict origin validation
- **Rate Limiting**: Redis-backed rate limiting per user
- **Subscription Enforcement**: Middleware enforces usage limits
- **HTTPS**: Automatic redirect in production
- **Security Headers**: CSP, HSTS, X-Frame-Options, etc.
- **Input Validation**: Pydantic models validate all inputs
- **Secrets Management**: Environment variables, never committed

## 📚 Additional Documentation

- **Convex Integration**: `app/convex_toolkit/ARCHITECTURE.md`
- **Background Jobs**: `app/background_jobs/executors/README.md`
- **Agent System**: `app/agents/shared/README.md`
- **Crystal Intelligence**: `app/agents/persona_crystallization/README.md`
- **Cognitive Fields**: `app/agents/cognitive_field_layered/README.md`
- **Chaos Engine**: `app/agents/chaos_engine/README.md`

## 🤝 Contributing

### Development Practices

1. **Code Style**: Follow PEP 8 conventions
2. **Type Hints**: Add type hints to all functions
3. **Async/Await**: Use async patterns for all I/O operations
4. **Testing**: Write tests for new features
5. **Documentation**: Update relevant docs
6. **Atomic Operations**: Use distributed locks for thread-safety
7. **Error Handling**: Comprehensive error handling and logging

### Commit Guidelines

- Use clear, descriptive commit messages
- Separate concerns (one feature per commit)
- Reference issues/tickets when applicable

## 📝 License

Proprietary - All rights reserved

---

**Questions or Issues?** Check `/docs` for API documentation or review the additional documentation links above.
