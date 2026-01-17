# Contributing

Thank you for your interest in contributing!

## Getting Started

1. Fork the repository
2. Clone your fork locally
3. Copy `.env.example` to `.env` and configure
4. Install dependencies: `pip install -r requirements.txt`
5. Run tests: `pytest`

## Development Guidelines

### Code Style

- Follow PEP 8 for Python code
- Use type hints where possible
- Run `black` and `isort` before committing (see Makefile)

### Security

- **Never commit API keys, tokens, or credentials**
- Use `.env` files for local development (gitignored)
- All sensitive values must come from environment variables
- Review `.env.example` for required configuration

### Testing

- Write tests for new features
- Ensure all tests pass before submitting PR
- Use pytest fixtures from `tests/conftest.py`

### Pull Requests

1. Create a feature branch from `main`
2. Make your changes with clear commit messages
3. Ensure tests pass
4. Submit PR with description of changes

## Questions?

Open an issue for questions or discussion.
