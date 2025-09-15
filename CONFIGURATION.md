# HeyContent Backend Configuration Guide

This document provides comprehensive information about configuring the HeyContent backend application.

## Environment Variables

### Required Environment Variables

#### BACKEND_URL

- **Description**: URL of the backend service itself
- **Required**: Yes
- **Format**: Must start with `http://` or `https://`
- **Examples**:
  - Development: `http://localhost:8000`
  - Production: `https://api.heycontent.co`
- **Validation**:
  - Cannot be empty
  - Must be a valid URL
  - Cannot use localhost in production

#### FRONTEND_URL

- **Description**: URL of the frontend application that will connect to this backend
- **Required**: Yes
- **Format**: Must start with `http://` or `https://`
- **Examples**:
  - Development: `http://localhost:3000`
  - Production: `https://app.heycontent.co`

### Convex Configuration (Required for Database Features)

#### CONVEX_HTTP_URL

- **Description**: Convex deployment HTTP URL for database operations
- **Required**: No (but needed for database features)
- **Format**: Must start with `https://`
- **Example**: `https://your-convex-deployment.convex.cloud`
- **Impact**: Required for smart notes, persona crystallization, user data

#### Convex Authentication

- **Description**: Authentication is handled automatically by the convex toolkit
- **Required**: No additional token configuration needed
- **Security**: All Convex operations go through the secure convex toolkit

### Optional Environment Variables

#### Google OAuth Configuration

```bash
GOOGLE_CLIENT_ID=your-google-client-id
GOOGLE_CLIENT_SECRET=your-google-client-secret
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
GOOGLE_PROJECT_ID=your-gcp-project-id
GOOGLE_LOCATION=us-central1
```

#### Third-Party API Keys

```bash
STRIPE_API_KEY=sk_test_... # or sk_live_... for production
RESEND_API_KEY=re_... # for email services
GROQ_API_KEY=gsk_... # for AI services
```

#### Redis Configuration (for Caching and Rate Limiting)

```bash
REDIS_ENABLED=true # or false
REDIS_HOST=localhost # or VPC IP for Cloud Run
REDIS_PORT=6379
REDIS_MAX_CONNECTIONS=10
REDIS_TIMEOUT=3.0
REDIS_RETRY_LIMIT=2
REDIS_POOL_TIMEOUT=5.0
```

#### Rate Limiting Configuration

```bash
RATE_LIMIT_REQUESTS=100
RATE_LIMIT_WINDOW_MINUTES=15
```

#### Application Configuration

```bash
ENVIRONMENT=development # or production, staging
API_VERSION=v1 # API version prefix
```

## Configuration Validation

The backend performs comprehensive configuration validation on startup:

### Startup Validation Process

1. **Environment Variable Validation**
   - Checks all required variables are present
   - Validates URL formats and accessibility
   - Ensures production-safe configurations

2. **Service Health Checks**
   - Tests Convex service connectivity
   - Validates Redis connectivity (if enabled)
   - Checks critical service dependencies

3. **Route Registration Logging**
   - Logs all registered API routes
   - Validates persona crystallization endpoints
   - Confirms health check availability

### Validation Levels

#### Critical Errors (Will Prevent Startup)

- Missing required environment variables
- Invalid URL formats
- Localhost URLs in production
- Configuration conflicts

#### Warnings (Allow Startup with Degraded Functionality)

- Missing optional environment variables
- Service connectivity issues (non-critical)
- Development configurations in production

## API Endpoint Configuration

The backend automatically configures API endpoints based on the API_VERSION:

```python
API_VERSION = "v1"  # Configurable
API_PREFIX = "/api/v1"

# Service endpoints
PERSONA_CRYSTALLIZATION_ENDPOINT = "/api/v1/persona-crystallization"
SMART_NOTES_ENDPOINT = "/api/v1/smart-notes"
CHAT_ENDPOINT = "/api/v1/chat"
SUBSCRIPTION_ENDPOINT = "/api/v1/subscription"
```

## Service Dependencies

### Convex Database

- **Purpose**: Primary database for user data, notes, insights
- **Health Check**: `GET {CONVEX_HTTP_URL}/api/health`
- **Required For**: Smart notes, persona crystallization, user management
- **Configuration**: `CONVEX_HTTP_URL`

### Redis Cache

- **Purpose**: Rate limiting, session caching
- **Health Check**: Basic connectivity test
- **Required For**: Enhanced performance, rate limiting
- **Configuration**: `REDIS_*` variables

### Google Cloud Services

- **Purpose**: Authentication, file storage, analytics
- **Health Check**: Credential validation
- **Required For**: Google OAuth, file uploads
- **Configuration**: `GOOGLE_*` variables

### Third-Party APIs

- **Purpose**: Payment processing, email, AI services
- **Health Check**: Not performed (to avoid quota usage)
- **Required For**: Specific features
- **Configuration**: Individual API keys

## Environment-Specific Configuration

### Development Environment

```bash
# Required
BACKEND_URL=http://localhost:8000
FRONTEND_URL=http://localhost:3000

# Optional (for local development)
CONVEX_HTTP_URL=https://dev-deployment.convex.cloud
REDIS_ENABLED=false
ENVIRONMENT=development
```

### Staging Environment

```bash
# Required
BACKEND_URL=https://staging-api.heycontent.co
FRONTEND_URL=https://staging.heycontent.co

# Recommended
CONVEX_HTTP_URL=https://staging-deployment.convex.cloud
REDIS_ENABLED=true
REDIS_HOST=staging-redis-host
ENVIRONMENT=staging
```

### Production Environment

```bash
# Required
BACKEND_URL=https://api.heycontent.co
FRONTEND_URL=https://app.heycontent.co

# Required for full functionality
CONVEX_HTTP_URL=https://prod-deployment.convex.cloud
REDIS_ENABLED=true
REDIS_HOST=prod-redis-host
GOOGLE_CLIENT_ID=your-prod-google-client-id
GOOGLE_CLIENT_SECRET=your-prod-google-client-secret
STRIPE_API_KEY=sk_live_...
ENVIRONMENT=production
```

## Startup Logs and Debugging

### Configuration Validation Logs

```
🔧 [CONFIG] Backend configuration validation:
   Status: ✅ Valid
   Environment: production
   Cloud Run: True
   Backend URL: https://api.heycontent.co
   Frontend URL: https://app.heycontent.co
   Convex URL: https://prod-deployment.convex.cloud
   Features:
     Convex Integration: ✅
     Redis Caching: ✅
```

### Service Health Check Logs

```
🏥 [HEALTH] Service health check results:
   ✅ convex: healthy (245ms)
     Details: status_code=200, configured=true
```

### Route Registration Logs

```
📋 [ROUTES] Registered API routes:
   GET      /
   GET      /health
   POST     /api/v1/persona-crystallization/extract-traces
   POST     /api/v1/persona-crystallization/crystallize-insights
   GET      /api/v1/persona-crystallization/health
📊 [ROUTES] Total routes registered: 127
🧠 [ROUTES] Persona Crystallization routes:
   GET      /api/v1/persona-crystallization/health
   POST     /api/v1/persona-crystallization/extract-traces
   POST     /api/v1/persona-crystallization/crystallize-insights
   GET      /api/v1/persona-crystallization/insights/{user_id}
```

## Troubleshooting

### Common Configuration Issues

#### "Required environment variable BACKEND_URL is not set"

- **Cause**: Missing required environment variable
- **Solution**: Set `BACKEND_URL` in your environment
- **Example**: `export BACKEND_URL=http://localhost:8000`

#### "BACKEND_URL cannot use localhost in production"

- **Cause**: Development URL used in production
- **Solution**: Use proper production backend URL
- **Example**: Use `https://api.heycontent.co` not `http://localhost:8000`

#### "CONVEX_HTTP_URL not configured"

- **Cause**: Missing Convex configuration
- **Solution**: Set CONVEX_HTTP_URL to your Convex deployment URL
- **Impact**: Database features will not work

### Service Health Issues

#### Convex Service Unreachable

```
❌ convex: unhealthy (timeout)
```

- Check Convex deployment status
- Verify CONVEX_HTTP_URL is correct
- Check network connectivity
- Verify authentication token

#### Redis Connection Issues

```
⚠️ Redis connectivity issues but continuing
```

- Check Redis server status
- Verify REDIS_HOST and REDIS_PORT
- Check network connectivity (VPC for Cloud Run)
- May continue with in-memory fallback

### Route Registration Issues

#### "No Persona Crystallization routes found!"

```
⚠️ [ROUTES] No Persona Crystallization routes found!
```

- Check that persona_crystallization router is imported
- Verify router is included in main.py
- Check for import errors in the module

## Health Check Endpoints

### General Health Check

- **URL**: `GET /health`
- **Purpose**: Basic service health
- **Response**: `{"status": "healthy", "version": "0.0.1"}`

### Persona Crystallization Health

- **URL**: `GET /api/v1/persona-crystallization/health`
- **Purpose**: Persona service health
- **Response**: Detailed service status and available endpoints

### Root Status

- **URL**: `GET /`
- **Purpose**: Basic service information
- **Response**: Service name, version, and status

## Best Practices

### Environment Variable Management

- Use `.env` files for local development
- Use secure secret management for production
- Never commit sensitive environment variables
- Validate configuration on deployment

### Service Dependencies

- Design for graceful degradation
- Handle missing optional services
- Monitor service health continuously
- Implement fallback mechanisms

### Configuration Updates

- Test configuration changes in staging first
- Monitor startup logs after changes
- Use configuration validation before deployment
- Document configuration changes
