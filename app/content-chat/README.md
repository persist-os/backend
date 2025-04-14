# Content Chat Agent

This module implements a content chat agent using Google's Agent Development Kit (ADK) and Gemini AI. The agent is designed to provide intelligent content-related assistance and conversation capabilities.

## Overview

The Content Chat Agent leverages:
- Google ADK for agent development
- Gemini AI for natural language processing
- Vertex AI for model hosting
- Google Cloud Platform for infrastructure

## Project Structure

```
content-chat/
├── agent.py          # Main agent implementation
├── config.py         # Agent configuration
├── instructions.txt  # Agent prompt instructions
└── README.md         # This documentation
```

## Prerequisites

Before setting up the Content Chat Agent, ensure you have:

- Python 3.11 or higher
- Poetry (for dependency management)
- Google Cloud Project with Vertex AI access
- Google Cloud SDK installed

## Installation

1. **Install Poetry** (if not already installed):
   ```bash
   pip install poetry
   ```

2. **Install Dependencies**:
   ```bash
   poetry install
   ```

3. **Activate Virtual Environment**:
   ```bash
   poetry env activate
   ```

## Google Cloud Setup

1. **Authenticate with Google Cloud**:
   ```bash
   gcloud auth login
   ```

2. **Enable Required APIs**:
   ```bash
   gcloud services enable aiplatform.googleapis.com
   ```

3. **Configure Environment Variables**:
   Create a `.env` file with the following variables:
   ```
   GOOGLE_CLOUD_PROJECT=your-project-name
   GOOGLE_GENAI_USE_VERTEXAI=1
   GOOGLE_CLOUD_LOCATION=us-central1
   ```
   Alternatively, you can set these in `config.py` or your shell environment.

## Running the Agent

### Local Development

1. **Run in CLI Mode**:
   ```bash
   adk run content_chat
   ```

2. **Run with Web UI**:
   ```bash
   adk web
   ```
   Then select `content_chat` from the dropdown menu.

### Deployment

To deploy the agent to Google Agent Engine:

1. **Build the Agent Package**:
   ```bash
   poetry build --format=wheel --output=deployment
   ```

2. **Deploy the Agent**:
   ```bash
   cd deployment
   python deploy.py
   ```

## Configuration

The agent's behavior can be customized through:
- `config.py`: Agent configuration settings
- `instructions.txt`: Agent prompt and behavior instructions

## Support

For issues or questions, please refer to the main project documentation or contact the development team.
