import httpx
from typing import Dict, Any, Tuple, List

INSTAGRAM_API_BASE = "https://graph.instagram.com"

async def exchange_code_for_token(code: str, client_id: str, client_secret: str, redirect_uri: str) -> Dict[str, Any]:
    """Exchange code for long-lived access token and fetch user data and media."""
    async with httpx.AsyncClient() as client:
        # Exchange code for short-lived token
        token_response = await client.post(
            "https://api.instagram.com/oauth/access_token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
                "code": code
            }
        )
        token_response.raise_for_status()
        token_data = token_response.json()

        # Exchange short-lived token for long-lived token
        long_lived_response = await client.get(
            f"{INSTAGRAM_API_BASE}/access_token",
            params={
                "grant_type": "ig_exchange_token",
                "client_secret": client_secret,
                "access_token": token_data["access_token"]
            }
        )
        long_lived_response.raise_for_status()
        long_lived_data = long_lived_response.json()
        access_token = long_lived_data["access_token"]

        #Add logic to save to convex