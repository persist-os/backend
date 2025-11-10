# Adding New Providers - Complete Examples

## Example 1: Adding OpenAI Provider

### 1. Add to model_providers.py (~15 lines)
```python
@register_provider("openai", default_model="gpt-4o")
def create_openai_model(config: ProviderConfig) -> Any:
    """Create an OpenAI model instance."""
    from agno.models.openai import OpenAI
    
    api_key = config.api_key or os.getenv("OPENAI_API_KEY")
    
    if not api_key:
        raise ValueError("OpenAI provider requires OPENAI_API_KEY in environment")
    
    return OpenAI(
        id=config.model_id,
        api_key=api_key,
        temperature=config.temperature,
        max_tokens=config.max_tokens
    )
```

### 2. (Optional) Add to enum for type safety
```python
# In agent_factory.py
class ModelProvider(str, Enum):
    GOOGLE = "google"
    AZURE = "azure"
    GROK = "grok"
    GROQ = "groq"
    OPENAI = "openai"  # Add this line
```

### 3. Use immediately
```python
# String-based (preferred)
config = AgentConfig(
    agent_type="chat",
    provider="openai",
    model_id="gpt-4o"
)

# Or enum-based
config = AgentConfig(
    agent_type="chat",
    provider=ModelProvider.OPENAI,
    model_id="gpt-4o"
)

agent = create_agent(user_id="user123", agent_config=config)
```

---

## Example 2: AWS Bedrock Claude (Already Implemented!)

The AWS Bedrock provider is already available - here's how it was implemented:

### Implementation in model_providers.py
```python
@register_provider("aws", default_model="anthropic.claude-3-5-sonnet-20240620-v1:0")
def create_aws_claude_model(config: ProviderConfig) -> AWSClaude:
    """Create an AWS Bedrock Claude model instance."""
    aws_access_key = config.aws_access_key or os.getenv("AWS_ACCESS_KEY")
    aws_secret_key = config.aws_secret_key or os.getenv("AWS_SECRET_KEY")
    aws_region = config.aws_region or os.getenv("AWS_REGION", "us-east-1")
    
    if not aws_access_key or not aws_secret_key:
        raise ValueError(
            "AWS provider requires aws_access_key and aws_secret_key. "
            "Set AWS_ACCESS_KEY and AWS_SECRET_KEY in environment."
        )
    
    return AWSClaude(
        id=config.model_id,
        aws_access_key=aws_access_key,
        aws_secret_key=aws_secret_key,
        aws_region=aws_region,
        max_tokens=config.max_tokens or 4096,
        temperature=config.temperature,
        top_p=config.top_p,
        top_k=config.top_k,
        stop_sequences=config.stop_sequences,
    )
```

### Usage
```python
# Use default AWS Bedrock Claude
agent = create_agent(
    user_id="user123",
    agent_config=AgentConfig(
        agent_type="chat",
        provider="aws"
    )
)

# Use different Claude model on AWS
agent = create_agent(
    user_id="user123",
    agent_config=AgentConfig(
        agent_type="chat",
        provider="aws",
        model_id="anthropic.claude-3-opus-20240229-v1:0"
    )
)

# Custom region
agent = create_agent(
    user_id="user123",
    agent_config=AgentConfig(
        agent_type="chat",
        provider="aws",
        aws_region="us-west-2"
    )
)
```

See `AWS_BEDROCK_SETUP.md` for complete setup guide.

---

## Example 3: Adding Cohere Provider

### 1. Add to model_providers.py
```python
@register_provider("cohere", default_model="command-r-plus")
def create_cohere_model(config: ProviderConfig) -> Any:
    """Create a Cohere model instance."""
    from agno.models.cohere import Cohere
    
    api_key = config.api_key or os.getenv("COHERE_API_KEY")
    
    if not api_key:
        raise ValueError("Cohere provider requires COHERE_API_KEY")
    
    return Cohere(
        id=config.model_id,
        api_key=api_key,
        temperature=config.temperature,
        max_tokens=config.max_tokens
    )
```

### 2. Use immediately
```python
agent = create_agent(
    user_id="user123",
    agent_config=AgentConfig(
        agent_type="chat",
        provider="cohere",
        model_id="command-r-plus"
    )
)
```

---

## Example 4: Custom Provider with Special Configuration

### 1. Add provider with complex setup
```python
@register_provider("custom_llm", default_model="custom-model-v1")
def create_custom_llm_model(config: ProviderConfig) -> Any:
    """Create a custom LLM instance with special configuration."""
    from your_package.models import CustomLLM
    
    # Environment-based configuration
    api_key = config.api_key or os.getenv("CUSTOM_LLM_API_KEY")
    endpoint = config.endpoint or os.getenv("CUSTOM_LLM_ENDPOINT")
    
    if not api_key or not endpoint:
        raise ValueError("Custom LLM requires CUSTOM_LLM_API_KEY and CUSTOM_LLM_ENDPOINT")
    
    # Format endpoint if needed
    if not endpoint.endswith("/v1"):
        endpoint = f"{endpoint.rstrip('/')}/v1"
    
    logger.info(f"[ModelProvider] Custom LLM - endpoint={endpoint}, model={config.model_id}")
    
    return CustomLLM(
        id=config.model_id,
        api_key=api_key,
        base_url=endpoint,
        temperature=config.temperature or 0.7,
        max_tokens=config.max_tokens or 2048,
        # Custom provider-specific settings
        use_cache=True,
        retry_count=3
    )
```

### 2. Use with full configuration
```python
config = AgentConfig(
    agent_type="chat",
    provider="custom_llm",
    model_id="custom-model-v2",
    api_key="sk-custom-key",
    endpoint="https://api.custom.com",
    model_settings=AIModelConfig(
        temperature=0.9,
        max_tokens=4096
    )
)

agent = create_agent(user_id="user123", agent_config=config)
```

---

## Example 5: Using Multiple Models in Same Application

```python
# Chat with Google Gemini (fast, efficient)
gemini_agent = create_agent(
    user_id="user123",
    agent_config=AgentConfig(
        agent_type="chat",
        provider="google"
    )
)

# Analysis with GPT-4 (complex reasoning)
gpt4_agent = create_agent(
    user_id="user123",
    agent_config=AgentConfig(
        agent_type="analysis",
        provider="azure",
        model_id="gpt-4o"
    )
)

# Code generation with Claude on AWS (excellent at coding)
claude_agent = create_agent(
    user_id="user123",
    agent_config=AgentConfig(
        agent_type="code_gen",
        provider="aws",
        model_id="anthropic.claude-3-5-sonnet-20240620-v1:0"
    )
)

# Quick responses with Grok (fast reasoning)
grok_agent = create_agent(
    user_id="user123",
    agent_config=AgentConfig(
        agent_type="quick_answer",
        provider="grok"
    )
)
```

---

## Example 6: Dynamic Provider Selection

```python
def create_optimal_agent(user_id: str, task_type: str) -> Agent:
    """Create agent with provider optimized for task type."""
    
    provider_map = {
        "chat": "google",           # Fast, efficient
        "code": "aws",              # Claude best for coding
        "analysis": "azure",        # Complex reasoning
        "translation": "google",    # Fast multilingual
        "creative": "grok",         # Creative tasks
        "summarization": "google",  # Fast inference
    }
    
    provider = provider_map.get(task_type, "google")
    
    return create_agent(
        user_id=user_id,
        agent_config=AgentConfig(
            agent_type=task_type,
            provider=provider
        )
    )
```

---

## Example 7: Environment-Specific Providers

```python
import os

def get_provider_for_environment() -> str:
    """Select provider based on deployment environment."""
    
    env = os.getenv("DEPLOYMENT_ENV", "development")
    
    if env == "production":
        return "azure"  # GPT-4 for production
    elif env == "staging":
        return "anthropic"  # Claude for staging
    else:
        return "google"  # Gemini for development
    
# Usage
agent = create_agent(
    user_id="user123",
    agent_config=AgentConfig(
        agent_type="chat",
        provider=get_provider_for_environment()
    )
)
```

---

## Utility Functions

### List Available Providers
```python
from app.agents.model_providers import list_providers, get_default_model

# Get all registered providers
providers = list_providers()
print(f"Available providers: {providers}")
# Output: ['google', 'azure', 'grok', 'groq', 'openai', 'anthropic']

# Get default model for each provider
for provider in providers:
    default = get_default_model(provider)
    print(f"{provider}: {default}")
```

### Validate Provider Configuration
```python
def validate_provider_config(provider: str) -> bool:
    """Check if provider is registered and configured."""
    from app.agents.model_providers import list_providers, get_default_model
    
    if provider not in list_providers():
        return False
    
    default_model = get_default_model(provider)
    return default_model is not None

# Usage
if validate_provider_config("openai"):
    agent = create_agent(user_id="user123", agent_config=AgentConfig(
        agent_type="chat",
        provider="openai"
    ))
```

---

## Key Takeaways

1. **15 lines of code** to add any provider
2. **Immediate availability** after registration
3. **No factory modification** required
4. **Backward compatible** with enum pattern
5. **Environment-based config** with fallbacks
6. **Type safe** with Pydantic validation
7. **Discoverable** via `list_providers()`

## Questions?

See `AGENT_FACTORY_REFACTOR.md` for architecture details or `model_providers.py` for implementation examples.

