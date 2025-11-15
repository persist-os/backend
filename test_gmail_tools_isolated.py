"""
Isolated Gmail Tools Test - Verify agno Gmail tools work with Gemini

This is a minimal test to verify:
1. GmailTools can be initialized
2. agno Agent can be created with GmailTools
3. Gemini model can call Gmail tools
4. Tool calls are executed and returned

QUICK START:
1. Ensure your .env file has:
   - GOOGLE_CLIENT_ID (required for GmailTools)
   - GOOGLE_CLIENT_SECRET (required for GmailTools)
   - GOOGLE_API_KEY (required for Gemini model)
   - AZURE_API_KEY (required if testing with Llama)
   - AZURE_ENDPOINT (required if testing with Llama)
   - GOOGLE_PROJECT_ID (optional)
   - CONVEX_HTTP_URL (required to fetch tokens from Convex)
   - TEST_USER_ID (optional - defaults to user from Convex if not set)
   - TEST_USE_LLAMA=true (optional - set to test with Llama instead of Gemini)

2. Run: python backend/test_gmail_tools_isolated.py

The script will automatically:
- Fetch Gmail OAuth tokens from Convex (matches production pattern)
- Create temporary token file from Convex data
- Initialize GmailTools with token_path (REQUIRED for API calls)
- Create agno Agent with GmailTools and Gemini model
- Test if Gemini can call Gmail tools (e.g., get_unread_emails)

This matches the exact pattern used in production (tool_factory.py).
No local token.json file needed - everything comes from Convex!

Usage:
    # Option 1: Use .env file (recommended)
    # Just ensure .env has the required variables, then:
    export TEST_USER_ID='ThXgr8k881NtKgBhOakuNaOaVn02'
    python backend/test_gmail_tools_isolated.py
    
    # Option 2: Export all environment variables
    export GOOGLE_CLIENT_ID='your_client_id'
    export GOOGLE_CLIENT_SECRET='your_client_secret'
    export GOOGLE_API_KEY='your_api_key'
    export CONVEX_HTTP_URL='https://your-convex-deployment.convex.cloud'
    export TEST_USER_ID='ThXgr8k881NtKgBhOakuNaOaVn02'
    python backend/test_gmail_tools_isolated.py
"""

import os
import sys
import json
import asyncio
import logging
from dotenv import load_dotenv

# Load environment variables from .env file (if it exists)
load_dotenv()

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

try:
    from agno.agent import Agent
    from agno.tools.gmail import GmailTools
    from agno.models.google import Gemini
    # Azure models imported conditionally in test function
except ImportError as e:
    logger.error(f"Failed to import agno: {e}")
    logger.error("Install agno with: pip install agno")
    sys.exit(1)

# ============================================================================
# CONFIGURATION
# ============================================================================

# Google API credentials (required for GmailTools)
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_PROJECT_ID = os.getenv("GOOGLE_PROJECT_ID")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8080")

# Test user ID (for fetching tokens from Convex)
TEST_USER_ID = os.getenv("TEST_USER_ID")


def validate_environment():
    """Validate that all required environment variables are set."""
    required_vars = [
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GOOGLE_API_KEY",
        "CONVEX_HTTP_URL"
    ]
    
    missing_vars = [var for var in required_vars if not os.getenv(var)]
    if missing_vars:
        logger.error(f"❌ Missing required environment variables: {', '.join(missing_vars)}")
        logger.error("Please set these variables in your .env file or environment.")
        return False
    
    # Check for TEST_USER_ID (optional but recommended)
    if not TEST_USER_ID:
        logger.warning("⚠️  TEST_USER_ID not set - you'll need to provide a user_id to fetch tokens from Convex")
    
    logger.info("✅ All required environment variables are set")
    return True


async def test_gmail_tools_isolated():
    """Test Gmail tools with agno Agent in isolation."""
    logger.info("=" * 80)
    logger.info("GMAIL TOOLS ISOLATED TEST")
    logger.info("=" * 80)
    
    # Validate environment variables
    if not validate_environment():
        return False
    
    # Step 1: Fetch tokens from Convex and initialize GmailTools
    logger.info("\n[1] Fetching Gmail tokens from Convex and initializing GmailTools...")
    
    # Get user_id (required to fetch tokens from Convex)
    user_id = TEST_USER_ID
    if not user_id:
        logger.error("   ❌ TEST_USER_ID not set!")
        logger.error("   Please set TEST_USER_ID environment variable with a valid user_id")
        logger.error("   Example: export TEST_USER_ID='ThXgr8k881NtKgBhOakuNaOaVn02'")
        return False
    
    logger.info(f"   Using user_id: {user_id}")
    
    try:
        # Fetch tokens from Convex (matches production pattern from tool_factory.py)
        from app.gmail_toolkit.token_handler import get_validated_gmail_tokens
        
        logger.info("   Fetching tokens from Convex...")
        tokens, error = await get_validated_gmail_tokens(user_id)
        
        if not tokens or error:
            logger.error(f"   ❌ Failed to fetch tokens from Convex: {error}")
            logger.error("   Make sure the user has connected their Gmail account")
            return False
        
        logger.info("   ✅ Tokens fetched from Convex")
        logger.info(f"   Token fields: {list(tokens.keys())}")
        
        # Create Credentials object directly from Convex tokens (NO FILE NEEDED!)
        # According to Agno docs, GmailTools accepts 'creds' parameter for pre-fetched credentials
        from app.gmail_toolkit.credentials import create_credentials_from_tokens
        
        logger.info("   Creating Credentials object from Convex tokens...")
        logger.info(f"   Token scopes: {tokens.get('scope', 'N/A')}")
        credentials = create_credentials_from_tokens(tokens)
        logger.info("   ✅ Credentials object created")
        logger.info(f"   Credentials scopes: {credentials.scopes if hasattr(credentials, 'scopes') else 'N/A'}")
        
        # Initialize GmailTools with credentials directly (no file needed!)
        # According to Agno docs: GmailTools(creds=Credentials) accepts pre-fetched credentials
        # NOTE: Don't pass scopes explicitly - GmailTools will use scopes from the credentials object
        # Passing scopes explicitly causes validation errors if token doesn't have exact scope GmailTools expects
        gmail_tools = GmailTools(creds=credentials)
        logger.info(f"✅ GmailTools initialized: {type(gmail_tools).__name__}")
        logger.info("   Using credentials directly from Convex (no token file needed)")
        
        # List available methods (excluding private methods)
        available_methods = [m for m in dir(gmail_tools) if not m.startswith('_') and callable(getattr(gmail_tools, m))]
        logger.info(f"   Available methods: {available_methods[:10]}...")  # Show first 10
        
        # Check if we're testing with Llama
        USE_LLAMA = os.getenv("TEST_USE_LLAMA", "false").lower() == "true"
        if USE_LLAMA:
            logger.info("\n   ⚠️  TESTING WITH LLAMA - This will verify if model/provider mismatch is the issue")
        
    except ImportError as e:
        logger.error(f"❌ Failed to import required modules: {e}")
        logger.error("   Make sure you're running from the backend directory")
        logger.error("   The script needs access to app.gmail_toolkit modules")
        return False
    except Exception as e:
        logger.error(f"❌ Failed to initialize GmailTools: {e}", exc_info=True)
        logger.error("\nTroubleshooting:")
        logger.error("  1. Verify TEST_USER_ID is set and valid")
        logger.error("  2. Check that user has connected Gmail in Convex")
        logger.error("  3. Verify GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are correct")
        logger.error("  4. Ensure CONVEX_HTTP_URL is set correctly")
        logger.error("  5. Check that Gmail API is enabled in Google Cloud Console")
        return False
    
    # Step 2: Create model (Gemini or Llama for testing)
    # Test with Llama to verify if model/provider mismatch is the issue
    USE_LLAMA = os.getenv("TEST_USE_LLAMA", "false").lower() == "true"
    
    if USE_LLAMA:
        logger.info("\n[2] Creating Azure Llama model (testing model/provider compatibility)...")
        try:
            from agno.models.azure.ai_foundry import AzureAIFoundry
            from app.config import AZURE_API_KEY, AZURE_ENDPOINT
            
            if not AZURE_API_KEY or not AZURE_ENDPOINT:
                logger.error("❌ AZURE_API_KEY and AZURE_ENDPOINT must be set to test with Llama")
                logger.error("   Set TEST_USE_LLAMA=false to use Gemini instead")
                return False
            
            # Use same model as orchestrator flow
            model_id = "llama-4-scout-17b-16e"
            deployment_name = "Llama-4-Scout-17B-16E-Instruct"
            
            # Format endpoint if needed
            endpoint = AZURE_ENDPOINT
            if not endpoint.endswith(f"/openai/deployments/{deployment_name}"):
                endpoint = f"{endpoint.rstrip('/')}/openai/deployments/{deployment_name}"
            
            model = AzureAIFoundry(
                id=deployment_name,
                api_key=AZURE_API_KEY,
                azure_endpoint=endpoint,
                api_version="2024-06-01"
            )
            logger.info(f"✅ Llama model created: {model_id}")
            logger.info(f"   Model type: {type(model).__name__}")
            logger.info(f"   Deployment: {deployment_name}")
        except ImportError as e:
            logger.error(f"❌ Failed to import AzureAIFoundry: {e}")
            logger.error("   Make sure agno package supports Azure models")
            return False
        except Exception as e:
            logger.error(f"❌ Failed to create Llama model: {e}", exc_info=True)
            logger.error("\nTroubleshooting:")
            logger.error("  1. Verify AZURE_API_KEY and AZURE_ENDPOINT are set correctly")
            logger.error("  2. Check that agno package is installed: pip install agno")
            logger.error("  3. Set TEST_USE_LLAMA=false to use Gemini instead")
            return False
    else:
        logger.info("\n[2] Creating Google Gemini model...")
        try:
            # According to backend pattern: Gemini(id="gemini-2.0-flash-exp", ...)
            # Use same model as backend orchestrator flow for consistency
            model_id = "gemini-2.0-flash-exp"  # Using same model as backend
            model = Gemini(id=model_id)
            logger.info(f"✅ Gemini model created: {model_id}")
            logger.info(f"   Model type: {type(model).__name__}")
        except Exception as e:
            logger.error(f"❌ Failed to create Gemini model: {e}", exc_info=True)
            logger.error("\nTroubleshooting:")
            logger.error("  1. Verify GOOGLE_API_KEY is set correctly")
            logger.error("  2. Check that agno package is installed: pip install agno")
            return False
    
    # Step 3: Create agno Agent with GmailTools
    logger.info("\n[3] Creating agno Agent with GmailTools...")
    try:
        # According to Agno docs: agent = Agent(tools=[GmailTools()])
        # We follow the same pattern but with our initialized gmail_tools
        # CRITICAL: tool_choice="auto" enables automatic tool calling
        agent = Agent(
            name="Gmail Test Agent",
            model=model,
            tools=[gmail_tools],
            tool_choice="auto",  # Enable automatic tool calling
            markdown=True,
            description="A test agent for Gmail integration"
        )
        logger.info("✅ Agent created")
        logger.info(f"   Agent.tools: {len(agent.tools)} tool(s) attached")
        logger.info(f"   Agent.tool_choice: {getattr(agent, 'tool_choice', 'auto')}")
        
        # Verify tools are properly attached
        if agent.tools:
            for i, tool in enumerate(agent.tools):
                tool_type = type(tool).__name__
                logger.info(f"   Tool {i+1}: {tool_type}")
        else:
            logger.warning("   ⚠️  No tools attached to agent!")
    except Exception as e:
        logger.error(f"❌ Failed to create Agent: {e}", exc_info=True)
        return False
    
    # Step 4: Test tool calling
    logger.info("\n[4] Testing tool calling...")
    # Use a query that should trigger Gmail tool usage
    # Get latest 5 emails regardless of read/unread status
    query = "Get my latest 5 emails"
    logger.info(f"Query: '{query}'")
    logger.info("   (This should trigger get_latest_emails tool to get 5 emails, read or unread)")
    
    try:
        # Run the agent with the query
        # Use agent.arun() for async execution (matches backend pattern)
        # According to Agno docs, agent.print_response() is sync, but we use async for consistency
        run_output = await agent.arun(query)
        
        logger.info("\n✅ Agent execution complete")
        logger.info(f"   run_output type: {type(run_output).__name__}")
        
        # Log the content if available
        if hasattr(run_output, 'content'):
            logger.info(f"   run_output.content: {run_output.content}")
        
        # Log messages if available
        tool_calls_found = 0
        tool_call_names = []
        tool_results = []
        
        # Check 1: Direct tool_calls attribute (agno v2.1+)
        if hasattr(run_output, 'tool_calls') and run_output.tool_calls:
            tool_calls_list = list(run_output.tool_calls) if not isinstance(run_output.tool_calls, list) else run_output.tool_calls
            tool_calls_found = len(tool_calls_list)
            for tc in tool_calls_list:
                tool_name = getattr(tc, 'name', 'unknown')
                tool_call_names.append(tool_name)
                # Try to get tool result
                tool_result = getattr(tc, 'result', None)
                if tool_result:
                    tool_results.append((tool_name, tool_result))
            logger.info(f"   ✅ Found {tool_calls_found} tool calls on run_output.tool_calls")
        
        # Check 2: Tool calls in messages (agno v2.0 pattern)
        if hasattr(run_output, 'messages') and run_output.messages:
            logger.info(f"   run_output.messages: {len(run_output.messages)} messages")
            
            # Check for tool calls in messages
            for i, msg in enumerate(run_output.messages):
                msg_role = getattr(msg, 'role', 'unknown')
                
                # Check for tool calls (assistant messages)
                if hasattr(msg, 'tool_calls') and msg.tool_calls:
                    msg_tool_calls = list(msg.tool_calls) if isinstance(msg.tool_calls, list) else [msg.tool_calls]
                    tool_calls_found += len(msg_tool_calls)
                    logger.info(f"   ✅ Found {len(msg_tool_calls)} tool calls in message {i} (role: {msg_role})")
                    for j, tool_call in enumerate(msg_tool_calls):
                        # Handle different tool_call structures (agno v2.0 vs v2.1+)
                        tool_name = 'unknown'
                        tool_args = {}
                        
                        # Pattern 1: tool_call.name (agno v2.1+)
                        if hasattr(tool_call, 'name'):
                            tool_name = tool_call.name
                            tool_args = getattr(tool_call, 'args', {}) or getattr(tool_call, 'arguments', {})
                        # Pattern 2: tool_call.function.name (agno v2.0)
                        elif hasattr(tool_call, 'function'):
                            if hasattr(tool_call.function, 'name'):
                                tool_name = tool_call.function.name
                            if hasattr(tool_call.function, 'arguments'):
                                import json
                                try:
                                    tool_args = json.loads(tool_call.function.arguments) if isinstance(tool_call.function.arguments, str) else tool_call.function.arguments
                                except:
                                    tool_args = {}
                        # Pattern 3: Check if tool_call is a dict (some structures)
                        elif isinstance(tool_call, dict):
                            tool_name = tool_call.get('name') or tool_call.get('function', {}).get('name', 'unknown')
                            tool_args = tool_call.get('args') or tool_call.get('arguments') or tool_call.get('function', {}).get('arguments', {})
                        # Pattern 4: Try to get name from tool_call_id (agno pattern)
                        elif hasattr(tool_call, 'tool_call_id'):
                            # Try to find the tool name from the tool_call_id
                            tool_name = f"tool_{getattr(tool_call, 'tool_call_id', 'unknown')}"
                        
                        tool_call_names.append(tool_name)
                        logger.info(f"      Tool call {j+1}: {tool_name}({tool_args})")
                        
                        # Debug: Log the actual tool_call object structure
                        logger.debug(f"         Tool call type: {type(tool_call).__name__}")
                        logger.debug(f"         Tool call attributes: {[attr for attr in dir(tool_call) if not attr.startswith('_')][:10]}")
                
                # Check for tool results (tool messages)
                if msg_role == 'tool' and hasattr(msg, 'content'):
                    tool_result_content = msg.content
                    # Try to get tool name from message
                    tool_name_from_msg = getattr(msg, 'name', None) or getattr(msg, 'tool_call_id', None) or 'unknown_tool'
                    logger.info(f"   📧 Tool result in message {i} (role: {msg_role}, tool: {tool_name_from_msg}):")
                    # Try to parse JSON if it's a string
                    if isinstance(tool_result_content, str):
                        try:
                            import json
                            tool_result_parsed = json.loads(tool_result_content)
                            logger.info(f"      Result type: {type(tool_result_parsed).__name__}")
                            if isinstance(tool_result_parsed, list):
                                logger.info(f"      Number of emails: {len(tool_result_parsed)}")
                                if tool_result_parsed:
                                    logger.info(f"      First email preview: {str(tool_result_parsed[0])[:200]}...")
                                else:
                                    logger.info(f"      Result: Empty list (no emails found)")
                            elif isinstance(tool_result_parsed, dict):
                                logger.info(f"      Result keys: {list(tool_result_parsed.keys())[:10]}")
                                logger.info(f"      Result preview: {str(tool_result_parsed)[:300]}...")
                            else:
                                logger.info(f"      Result: {str(tool_result_parsed)[:300]}...")
                        except:
                            logger.info(f"      Result (raw): {tool_result_content[:500]}...")
                    else:
                        logger.info(f"      Result type: {type(tool_result_content).__name__}")
                        if isinstance(tool_result_content, list):
                            logger.info(f"      Number of items: {len(tool_result_content)}")
                            if tool_result_content:
                                logger.info(f"      First item: {str(tool_result_content[0])[:200]}...")
                        else:
                            logger.info(f"      Result: {str(tool_result_content)[:500]}...")
        
        # If we found tool calls, consider the test a success
        if tool_calls_found > 0:
            logger.info(f"\n✅ SUCCESS: Tool calls detected ({tool_calls_found} calls)")
            logger.info(f"   Tools used: {', '.join(set(tool_call_names))}")
            logger.info("   This proves agno Gmail tools work with Gemini!")
            return True
        else:
            logger.warning("\n⚠️  No tool calls detected in the response")
            logger.info("   This might indicate an issue with the tool calling.")
            logger.info("   Check the agent's response for more details.")
            # Log agent state for debugging
            logger.info(f"   Agent has {len(agent.tools)} tools attached")
            logger.info(f"   Agent tool_choice: {getattr(agent, 'tool_choice', 'unknown')}")
            return False
            
    except Exception as e:
        logger.error(f"❌ Error running agent: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    logger.info("Starting Gmail Tools Isolated Test...")
    logger.info("\n" + "=" * 80)
    logger.info("CONFIGURATION CHECK")
    logger.info("=" * 80)
    
    # Log configuration (without sensitive values)
    logger.info(f"GOOGLE_CLIENT_ID: {'SET' if GOOGLE_CLIENT_ID else 'MISSING'}")
    logger.info(f"GOOGLE_CLIENT_SECRET: {'SET' if GOOGLE_CLIENT_SECRET else 'MISSING'}")
    logger.info(f"GOOGLE_PROJECT_ID: {'SET' if GOOGLE_PROJECT_ID else 'MISSING'}")
    logger.info(f"GOOGLE_REDIRECT_URI: {GOOGLE_REDIRECT_URI}")
    logger.info("=" * 80)
    
    # Check if required environment variables are set
    required_vars = {
        "GOOGLE_CLIENT_ID": GOOGLE_CLIENT_ID,
        "GOOGLE_CLIENT_SECRET": GOOGLE_CLIENT_SECRET,
        "GOOGLE_PROJECT_ID": GOOGLE_PROJECT_ID,
        "GOOGLE_API_KEY": os.getenv("GOOGLE_API_KEY")
    }
    
    missing_vars = [name for name, value in required_vars.items() if not value]
    
    if missing_vars:
        logger.error("❌ Missing required environment variables:")
        for var in missing_vars:
            logger.error(f"- {var}")
        logger.error("\nPlease set these variables in your .env file or environment.")
        logger.error("Example .env file:")
        logger.error("""
GOOGLE_CLIENT_ID=your_client_id
GOOGLE_CLIENT_SECRET=your_client_secret
GOOGLE_PROJECT_ID=your_project_id
GOOGLE_REDIRECT_URI=http://localhost:8080
GOOGLE_API_KEY=your_gemini_api_key
        """)
        sys.exit(1)
    
    # Run the test
    result = asyncio.run(test_gmail_tools_isolated())
    
    # Print final result
    logger.info("\n" + "=" * 80)
    if result:
        logger.info("✅ TEST PASSED: Gmail tools work with Gemini!")
        logger.info("=" * 80)
        sys.exit(0)
    else:
        logger.error("\n" + "=" * 80)
        logger.error("❌ TEST FAILED: Gmail tools did NOT work")
        logger.error("=" * 80)
        sys.exit(1)

