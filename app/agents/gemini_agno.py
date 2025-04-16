from agno.agent import Agent
from agno.models.google import Gemini
import os
from google import genai
from dotenv import load_dotenv
from app.utility.google_credentials import get_credentials

# Load environment variables
load_dotenv()

project = os.getenv("GOOGLE_PROJECT_ID")
location = os.getenv("GOOGLE_LOCATION")


def main():
    credentials = get_credentials()
    client = genai.Client(
        vertexai=True,
        project=project,
        location=location,
        credentials=credentials
    )

    agent = Agent(
        model=Gemini(id="gemini-2.0-flash", vertexai=True, project_id = project, location = location, client=client),
        add_datetime_to_instructions=True,

    )
    agent.print_response(
        "Give me the latest details on Tariffs?", stream=True, markdown=True
    )

if __name__ == "__main__":
    main()

