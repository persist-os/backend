# AWS Bedrock Claude Setup Guide

## Overview
The agent factory now supports AWS Bedrock Claude models through the `aws` provider. This gives you access to Claude models running on AWS infrastructure with your AWS credentials.

## Environment Variables

Add these to your `.env` file:

```bash
# AWS Credentials
AWS_ACCESS_KEY=your-aws-access-key
AWS_SECRET_KEY=your-aws-secret-key
AWS_REGION=us-east-1  # Optional, defaults to us-east-1
```

## Available Models

AWS Bedrock Claude models use the format: `anthropic.claude-{version}-{size}-{date}-v1:0`

**Default Model:** `anthropic.claude-3-5-sonnet-20240620-v1:0`

**Common Models:**
- `anthropic.claude-3-5-sonnet-20240620-v1:0` - Latest Claude 3.5 Sonnet
- `anthropic.claude-3-sonnet-20240229-v1:0` - Claude 3 Sonnet
- `anthropic.claude-3-opus-20240229-v1:0` - Claude 3 Opus (most capable)
- `anthropic.claude-3-haiku-20240307-v1:0` - Claude 3 Haiku (fastest)

## Usage Examples

### Basic Usage (Default Model)
```python
from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider

# Using enum
config = AgentConfig(
    agent_type="chat",
    provider=ModelProvider.AWS
)

# Or using string
config = AgentConfig(
    agent_type="chat",
    provider="aws"
)

agent = create_agent(user_id="user123", agent_config=config)
```

### Custom Model
```python
config = AgentConfig(
    agent_type="chat",
    provider="aws",
    model_id="anthropic.claude-3-opus-20240229-v1:0"
)

agent = create_agent(user_id="user123", agent_config=config)
```

### Custom AWS Configuration
```python
config = AgentConfig(
    agent_type="chat",
    provider="aws",
    model_id="anthropic.claude-3-5-sonnet-20240620-v1:0",
    aws_access_key="custom-key",
    aws_secret_key="custom-secret",
    aws_region="us-west-2"
)

agent = create_agent(user_id="user123", agent_config=config)
```

### With Model Settings
```python
from app.agents.agent_factory import AIModelConfig

config = AgentConfig(
    agent_type="chat",
    provider="aws",
    model_settings=AIModelConfig(
        temperature=0.7,
        max_tokens=4096,
        top_p=0.9,
        top_k=250,
        stop_sequences=["Human:", "Assistant:"]
    )
)

agent = create_agent(user_id="user123", agent_config=config)
```

## AWS Bedrock-Specific Parameters

AWS Bedrock Claude supports these parameters:

- **max_tokens** (int): Maximum tokens to generate (default: 4096)
- **temperature** (float): Controls randomness (0.0 to 1.0)
- **top_p** (float): Nucleus sampling threshold
- **top_k** (int): Top-k sampling parameter
- **stop_sequences** (list[str]): Sequences that stop generation

## Multi-Region Support

```python
# Use different regions for different agents
us_east_agent = create_agent(
    user_id="user123",
    agent_config=AgentConfig(
        agent_type="chat",
        provider="aws",
        aws_region="us-east-1"
    )
)

eu_west_agent = create_agent(
    user_id="user123",
    agent_config=AgentConfig(
        agent_type="chat",
        provider="aws",
        aws_region="eu-west-1"
    )
)
```

## AWS Session Support

For advanced use cases with boto3 sessions:

```python
from boto3.session import Session

# Create a custom session
session = Session(
    aws_access_key_id="your-key",
    aws_secret_access_key="your-secret",
    region_name="us-west-2"
)

# Note: Direct session support requires modifying ProviderConfig
# Currently use environment variables or explicit credentials
```

## Error Handling

```python
try:
    agent = create_agent(
        user_id="user123",
        agent_config=AgentConfig(
            agent_type="chat",
            provider="aws"
        )
    )
    response = agent.run("Hello!")
except ValueError as e:
    # Missing AWS credentials
    print(f"Configuration error: {e}")
except Exception as e:
    # AWS API errors, rate limits, etc.
    print(f"AWS error: {e}")
```

## Comparison with Other Providers

### AWS Bedrock vs Direct Anthropic
- **AWS Bedrock:** Pay per use, integrated with AWS services, may have different pricing
- **Direct Anthropic:** Direct billing with Anthropic, may have different rate limits

### When to Use AWS Bedrock
- ✅ Already using AWS infrastructure
- ✅ Need AWS IAM integration
- ✅ Want AWS CloudWatch logging
- ✅ Prefer AWS billing consolidation

### When to Use Direct Anthropic
- ✅ Not on AWS
- ✅ Want simplest setup
- ✅ Need latest models immediately

## IAM Permissions

Your AWS user/role needs these permissions:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": [
                "bedrock:InvokeModel",
                "bedrock:InvokeModelWithResponseStream"
            ],
            "Resource": "arn:aws:bedrock:*::foundation-model/anthropic.claude-*"
        }
    ]
}
```

## Cost Optimization

```python
# Use Haiku for simple tasks (fastest, cheapest)
haiku_config = AgentConfig(
    agent_type="simple_task",
    provider="aws",
    model_id="anthropic.claude-3-haiku-20240307-v1:0"
)

# Use Sonnet for balanced performance
sonnet_config = AgentConfig(
    agent_type="chat",
    provider="aws",
    model_id="anthropic.claude-3-5-sonnet-20240620-v1:0"
)

# Use Opus for complex tasks (most capable, expensive)
opus_config = AgentConfig(
    agent_type="complex_analysis",
    provider="aws",
    model_id="anthropic.claude-3-opus-20240229-v1:0"
)
```

## Troubleshooting

### "AWS provider requires aws_access_key and aws_secret_key"
- Set `AWS_ACCESS_KEY` and `AWS_SECRET_KEY` environment variables
- Or pass them explicitly in `AgentConfig`

### "Access Denied" errors
- Check IAM permissions (see IAM Permissions section)
- Verify AWS credentials are correct
- Ensure Bedrock is enabled in your region

### Model not available
- Check if model is available in your region
- Some models may require opt-in in AWS console
- Visit AWS Bedrock console → Model access

### Rate limiting
- AWS Bedrock has different rate limits per region
- Consider implementing exponential backoff
- Use multiple regions for high throughput

## Migration from Groq

If you were using Groq:

```python
# Old Groq configuration
old_config = AgentConfig(
    agent_type="chat",
    provider="groq",  # Removed
)

# New AWS Bedrock configuration
new_config = AgentConfig(
    agent_type="chat",
    provider="aws",  # Use this instead
    model_id="anthropic.claude-3-5-sonnet-20240620-v1:0"
)
```

## Next Steps

1. Set up AWS credentials in `.env`
2. Verify IAM permissions
3. Enable Bedrock models in AWS console
4. Test with default model
5. Optimize model selection based on use case

## References

- [AWS Bedrock Documentation](https://docs.aws.amazon.com/bedrock/)
- [Claude Model Parameters](https://docs.aws.amazon.com/bedrock/latest/userguide/model-parameters-anthropic.html)
- [Agno AWS Models](https://github.com/agno-agi/agno)

