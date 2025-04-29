from agno.agent import Agent
from agno.models.google import Gemini
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION

def main():
    client = get_gemini_flash_client()
    agent = Agent(
        model=Gemini(id="gemini-2.0-flash", 
        vertexai=True, 
        project_id = GOOGLE_PROJECT_ID, 
        location = GOOGLE_LOCATION, 
        client=client),
        add_datetime_to_instructions=True,
    )
    agent.print_response(
        "Give me the latest details on Tariffs?", stream=True, markdown=True
    )

if __name__ == "__main__":
    main()

