import json
import os
from string import Template
from agno.agent import Agent
from agno.models.google import Gemini
from app.utility.google_credentials import get_credentials
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from google import genai
from app.models.instagram import CommentAnalysis, UserDataAnalysis

PROMPT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    'prompts', 'instagram'
)

class InstagramAnalysisAgent:
    def __init__(self):
        credentials = get_credentials()
        client = genai.Client(
            vertexai=True,
            project=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            credentials=credentials
        )
        self.gemini = Gemini(
            id="gemini-2.0-flash-exp",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        )
        self.agent = Agent(
            name="Instagram Analysis Agent",
            model=self.gemini,
            instructions="You are an expert at analyzing Instagram user and comment data for insights.",
            description="Analyzes Instagram user profile, media, and comments for insights.",
            debug_mode=False
        )
        self.user_prompt = self._load_prompt('user_analysis.txt')
        self.comments_prompt = self._load_prompt('comments_analysis.txt')

    def _load_prompt(self, filename):
        path = os.path.join(PROMPT_DIR, filename)
        with open(path, 'r', encoding='utf-8') as f:
            return Template(f.read())

    def analyze_user(self, user_data):
        prompt = self.user_prompt.safe_substitute(
            user_profile=json.dumps(user_data, indent=2),
            user_media=json.dumps(user_data.get('user_media', []), indent=2) if 'user_media' in user_data else ''
        )
        response = self.agent.run(prompt)
        return response.content

    def analyze_comments(self, comments):
        prompt = self.comments_prompt.safe_substitute(
            comments=json.dumps(comments, indent=2)
        )
        response = self.agent.run(prompt)
        return response.content
