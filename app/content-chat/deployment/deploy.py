import logging
import argparse
import sys
import os
import vertexai
from content_chat.agent import root_agent
from content_chat.config import Config
from vertexai import agent_engines
from vertexai.preview.reasoning_engines import AdkApp
from google.api_core.exceptions import NotFound
from dotenv import load_dotenv

# Load environment variables from root .env
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

configs = Config()

# Get project and location from environment variables
CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
CLOUD_LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION")

if not CLOUD_PROJECT or not CLOUD_LOCATION:
    raise ValueError("GOOGLE_CLOUD_PROJECT and GOOGLE_CLOUD_LOCATION must be set in .env")

STAGING_BUCKET = f"gs://{CLOUD_PROJECT}-adk-content-chat-staging"

# Get the directory where this script is located
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

ADK_WHL_FILE = os.path.join(SCRIPT_DIR, "google_adk-0.0.2.dev20250404+nightly743987168-py3-none-any.whl")
AGENT_WHL_FILE = os.path.join(SCRIPT_DIR, "content_chat-0.0.1-py3-none-any.whl")

try:
    vertexai.init(
        project=CLOUD_PROJECT,
        location=CLOUD_LOCATION,
        staging_bucket=STAGING_BUCKET,
    )
    logger.info("Successfully initialized Vertex AI")
except Exception as e:
    logger.error(f"Failed to initialize Vertex AI: {str(e)}")
    raise

parser = argparse.ArgumentParser(description="Content Chat Agent")

parser.add_argument(
    "--delete",
    action="store_true",
    dest="delete",
    required=False,
    help="Delete deployed agent",
)
parser.add_argument(
    "--resource_id",
    required="--delete" in sys.argv,
    action="store",
    dest="resource_id",
    help="The resource id of the agent to be deleted in the format projects/PROJECT_ID/locations/LOCATION/reasoningEngines/REASONING_ENGINE_ID",
)

args = parser.parse_args()

if args.delete:
    try:
        agent_engines.get(resource_name=args.resource_id)
        agent_engines.delete(resource_name=args.resource_id)
        print(f"Agent {args.resource_id} deleted successfully")
    except NotFound as e:
        print(e)
        print(f"Agent {args.resource_id} not found")

else:
    try:
        logger.info("Deploying app...")
        app = AdkApp(agent=root_agent, enable_tracing=False)

        logger.debug("Deploying agent to agent engine...")
        remote_app = agent_engines.create(
            app,
            requirements=[
                "cloudpickle==3.1.1",
                "google-cloud-aiplatform==1.88.0",
                "google-cloud-storage==2.15.0",
                "google-auth==2.28.1",
            ],
            extra_packages=[AGENT_WHL_FILE],
        )

        logger.debug("Testing deployment...")
        session = remote_app.create_session(user_id="123")
        for event in remote_app.stream_query(
                user_id="123",
                session_id=session["id"],
                message="hello!",
        ):
            if event.get("content", None):
                logger.info(f"Agent deployed successfully under resource name: {remote_app.resource_name}")
                break
    except Exception as e:
        logger.error(f"Failed to deploy agent: {str(e)}")
        raise