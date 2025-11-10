# Agent Factory Refactoring Opportunities

## Current State Analysis

### ✅ AWS Integration - Complete
- [x] ModelProvider enum includes AWS
- [x] AgentConfig has aws_access_key, aws_secret_key, aws_region
- [x] AIModelConfig has top_k and stop_sequences (Claude-specific)
- [x] _create_model_from_config passes AWS parameters
- [x] ProviderConfig has AWS fields
- [x] AWS provider registered with decorator
- [x] create_aws_claude_model implemented
- [x] Documentation created (AWS_BEDROCK_SETUP.md)
- [x] Examples updated

**Verdict: AWS is fully integrated! ✅**

---

## Identified Opportunities for Further Abstraction

### 1. CRITICAL: Azure and Grok Providers Are Nearly Identical (80% Duplicate Code)

**Current Problem:**
```python
# Azure provider - 50 lines
@register_provider("azure", default_model="gpt-4o")
def create_azure_model(config: ProviderConfig) -> AzureAIFoundry:
    api_key = config.api_key or AZURE_API_KEY
    endpoint = config.endpoint or AZURE_ENDPOINT
    api_version = config.api_version or AZURE_API_VERSION or "2024-06-01"
    deployment = config.deployment or AZURE_DEPLOYMENT_NAME or config.model_id
    # validation...
    # endpoint formatting...
    # logging...
    return AzureAIFoundry(...)

# Grok provider - 50 lines, almost identical!
@register_provider("grok", default_model="grok-4-fast-reasoning")
def create_grok_model(config: ProviderConfig) -> AzureAIFoundry:
    api_key = config.api_key or GROK_API_KEY
    endpoint = config.endpoint or GROK_BASE_URL
    api_version = config.api_version or AZURE_API_VERSION or "2024-06-01"
    deployment = config.deployment or GROK_DEPLOYMENT_NAME or config.model_id
    # validation... (IDENTICAL)
    # endpoint formatting... (IDENTICAL)
    # logging... (IDENTICAL)
    return AzureAIFoundry(...) # IDENTICAL
```

**Proposed Solution: Factory Helper Function**
```python
def _create_azure_foundry_model(
    config: ProviderConfig,
    provider_name: str,
    env_api_key: Optional[str],
    env_endpoint: Optional[str],
    env_deployment: Optional[str],
) -> AzureAIFoundry:
    """Shared helper for Azure AI Foundry-based providers."""
    api_key = config.api_key or env_api_key
    endpoint = config.endpoint or env_endpoint
    api_version = config.api_version or AZURE_API_VERSION or "2024-06-01"
    deployment = config.deployment or env_deployment or config.model_id

    if not api_key or not endpoint:
        raise ValueError(
            f"{provider_name} provider requires api_key and endpoint. "
            f"Set environment variables."
        )

    endpoint = _format_azure_endpoint(endpoint, deployment)

    logger.info(
        f"[ModelProvider] {provider_name} - model={config.model_id}, "
        f"deployment={deployment}, temp={config.temperature}"
    )

    return AzureAIFoundry(
        id=deployment,
        api_key=api_key,
        azure_endpoint=endpoint,
        api_version=api_version,
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        top_p=config.top_p,
        frequency_penalty=config.frequency_penalty,
        presence_penalty=config.presence_penalty,
        stop=config.stop,
        seed=config.seed,
    )

# Now providers become 5 lines each:
@register_provider("azure", default_model="gpt-4o")
def create_azure_model(config: ProviderConfig) -> AzureAIFoundry:
    return _create_azure_foundry_model(
        config, "Azure AI", AZURE_API_KEY, AZURE_ENDPOINT, AZURE_DEPLOYMENT_NAME
    )

@register_provider("grok", default_model="grok-4-fast-reasoning")
def create_grok_model(config: ProviderConfig) -> AzureAIFoundry:
    return _create_azure_foundry_model(
        config, "Grok", GROK_API_KEY, GROK_BASE_URL, GROK_DEPLOYMENT_NAME
    )
```

**Benefits:**
- Reduces 100 lines to ~60 lines (40% reduction)
- Single source of truth for Azure AI Foundry logic
- Easier to maintain and test
- Future Azure-based providers are 5 lines each

---

### 2. Duplicate Docstring in create_agent()

**Current Problem:**
```python
def create_agent(...) -> Agent:
    """
    Creates a configured agent with the specified provider (Google or Azure).
    
    Tool Configuration:
    - tools: List of tools...
    """
    """
    Creates a configured agent with the specified provider (Google or Azure).
    
    Parameters:
        user_id: User identifier...
    """
```

**Solution:**
Merge into single comprehensive docstring.

---

### 3. Consistent Error Messages

**Current:**
```python
# Azure
"Azure provider requires api_key and endpoint."

# Grok
"Grok provider requires api_key and endpoint."

# AWS
"AWS provider requires aws_access_key and aws_secret_key."
```

**Improvement:**
Include env variable names in error messages:
```python
f"{provider_name} requires {field}. Set {ENV_VAR_NAME} in environment."
```

---

### 4. Provider Metadata Pattern

**Opportunity:**
Instead of scattering environment variable names throughout code, centralize them:

```python
PROVIDER_CONFIGS = {
    "azure": {
        "env_vars": {
            "api_key": "AZURE_API_KEY",
            "endpoint": "AZURE_ENDPOINT",
            "deployment": "AZURE_DEPLOYMENT_NAME",
        },
        "required": ["api_key", "endpoint"],
    },
    "grok": {
        "env_vars": {
            "api_key": "GROK_API_KEY", 
            "endpoint": "GROK_BASE_URL",
            "deployment": "GROK_DEPLOYMENT_NAME",
        },
        "required": ["api_key", "endpoint"],
    },
    "aws": {
        "env_vars": {
            "aws_access_key": "AWS_ACCESS_KEY",
            "aws_secret_key": "AWS_SECRET_KEY",
            "aws_region": "AWS_REGION",
        },
        "required": ["aws_access_key", "aws_secret_key"],
    },
}
```

**Benefits:**
- Self-documenting
- Easy to add validation helpers
- Can generate better error messages
- Could power dynamic documentation

---

### 5. Model Parameter Mapping

**Current:** Manual parameter passing in each provider
```python
return AzureAIFoundry(
    temperature=config.temperature,
    max_tokens=config.max_tokens,
    top_p=config.top_p,
    # ... 5 more lines
)
```

**Opportunity:**
```python
def _extract_common_params(config: ProviderConfig) -> Dict[str, Any]:
    """Extract common model parameters from config."""
    return {
        k: v for k, v in {
            'temperature': config.temperature,
            'max_tokens': config.max_tokens,
            'top_p': config.top_p,
            'frequency_penalty': config.frequency_penalty,
            'presence_penalty': config.presence_penalty,
            'stop': config.stop,
            'seed': config.seed,
        }.items() if v is not None
    }
```

**Note:** May not be worth it - explicit is better than implicit for model params.

---

## Priority Ranking

### 🔴 High Priority (Implement Now)
1. **Azure/Grok Abstraction** - 40% code reduction, major DRY violation
2. **Duplicate Docstring** - Easy fix, improves code quality

### 🟡 Medium Priority (Consider)
3. **Error Message Improvement** - Better DX, minimal effort
4. **Provider Metadata Pattern** - Good for scaling, moderate effort

### 🟢 Low Priority (Optional)
5. **Parameter Mapping Helper** - Small benefit, may reduce clarity

---

## Recommended Implementation Order

### Phase 1: Quick Wins (15 minutes)
1. Fix duplicate docstring in `create_agent()`
2. Improve error messages with env var hints

### Phase 2: Major Refactor (30 minutes)
3. Create `_create_azure_foundry_model()` helper
4. Refactor Azure and Grok providers to use helper
5. Add tests

### Phase 3: Future Enhancement (1 hour)
6. Add provider metadata pattern
7. Create validation helpers
8. Auto-generate documentation from metadata

---

## Code Quality Metrics

### Current State
- **Lines of Code:** 357 (agent_factory.py) + 289 (model_providers.py) = 646 total
- **Duplication:** ~50 lines (Azure/Grok)
- **Provider Addition Complexity:** 15-50 lines depending on type

### After Phase 1+2
- **Lines of Code:** ~600 total (-7% reduction)
- **Duplication:** ~0 lines
- **Provider Addition Complexity:** 5-30 lines (more consistent)

### After Phase 3
- **Lines of Code:** ~580 total (-10% reduction)
- **Maintainability:** Significantly improved
- **Self-Documentation:** Much better

---

## Testing Strategy

After refactoring:
1. Test all 4 providers still work
2. Test environment variable fallbacks
3. Test error messages are clear
4. Test backward compatibility with ModelProvider enum
5. Verify no performance regression

---

## Decision

**Recommend:** Implement Phase 1 + 2 now.

**Reasoning:**
- Significant code reduction (40% in duplicated sections)
- Improves maintainability
- Low risk (internal refactor, no API changes)
- Makes future provider additions even easier

**Not Recommended Yet:** Phase 3
- More complex
- Diminishing returns
- Can be added later if needed

---

## Implementation Notes

When refactoring, maintain:
- ✅ Backward compatibility
- ✅ Zero linter errors
- ✅ All existing tests pass
- ✅ Documentation updates
- ✅ Type safety
- ✅ Clear error messages

Do NOT compromise:
- ❌ Readability for brevity
- ❌ Explicit configuration
- ❌ Type hints
- ❌ Error handling

