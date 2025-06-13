import asyncio
import logging
import os
from dotenv import load_dotenv
import httpx

# Load environment variables
load_dotenv()

PROD_CONVEX_URL = os.getenv('PROD_CONVEX_URL')  # e.g. https://your-prod.convex.cloud
DEV_CONVEX_URL = os.getenv('DEV_CONVEX_URL')    # e.g. http://127.0.0.1:8000 or your dev convex url
USER_ID = os.getenv('GMAIL_TEST_USER_ID')
PROD_CONVEX_API_KEY = os.getenv('PROD_CONVEX_API_KEY')  # if needed
DEV_CONVEX_API_KEY = os.getenv('DEV_CONVEX_API_KEY')    # if needed

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def migrate_gmail_data():
    try:
        logger.info("Fetching Gmail data from Convex production...")
        async with httpx.AsyncClient(timeout=60) as client:
            # 1. Fetch from prod
            prod_url = f"{PROD_CONVEX_URL}/api/users/{USER_ID}/gmail/full_profile"
            prod_headers = {"x-api-key": PROD_CONVEX_API_KEY} if PROD_CONVEX_API_KEY else {}
            prod_resp = await client.get(prod_url, headers=prod_headers)
            prod_resp.raise_for_status()
            gmail_data = prod_resp.json().get("result") or prod_resp.json().get("data") or prod_resp.json()
            logger.info(f"Fetched Gmail data from prod: {type(gmail_data)}")

            # 2. Post to dev
            logger.info("Posting Gmail data to Convex dev...")
            dev_url = f"{DEV_CONVEX_URL}/api/users/{USER_ID}/gmail/full_profile"
            dev_headers = {"x-api-key": DEV_CONVEX_API_KEY} if DEV_CONVEX_API_KEY else {}
            dev_resp = await client.post(dev_url, json=gmail_data, headers=dev_headers)
            dev_resp.raise_for_status()
            logger.info(f"Dev response: {dev_resp.json()}")

        logger.info("Migration complete!")

    except Exception as e:
        logger.exception(f"Error during Gmail data migration: {str(e)}")
        raise

if __name__ == "__main__":
    asyncio.run(migrate_gmail_data())
