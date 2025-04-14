import logging
import warnings
from google.adk.agents.llm_agent import LlmAgent
from google.genai import types
from .config import Config
import os

def load_prompt(filename: str) -> str:
    """
    Load a prompt file from the prompts directory using an absolute path.

    Args:
        filename (str): Name of the prompt file without .txt extension

    Returns:
        str: The contents of the prompt file
    """
    current_dir = os.path.dirname(os.path.abspath(__file__))
    prompt_path = os.path.join(current_dir, f"{filename}.txt")
    try:
        with open(prompt_path, "r") as f:
            return f.read().strip()
    except FileNotFoundError:
        print(f"Error: Prompt file not found: {prompt_path}")
        raise

# Set up credentials path
current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
credentials_path = os.path.join(current_dir, "key.json")
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = credentials_path
    
# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize configuration
configs = Config()

# Load prompts
prompt = load_prompt("instructions")

# Configure content generation settings
generate_content_config = types.GenerateContentConfig(
    temperature=0.7,  # Adjust based on your needs
    top_p=0.95,
    top_k=40,
    max_output_tokens=2048,
)

# Initialize the agent with Google ADK
root_agent = LlmAgent(
    name="content_chat_agent",
    model=configs.agent_settings.model,
    instruction=prompt,
    generate_content_config=generate_content_config,
    disallow_transfer_to_parent=True,  # Prevent transfer to parent agent
    disallow_transfer_to_peers=True,   # Prevent transfer to peer agents
    include_contents='default'         # Include all contents in model request
)
 