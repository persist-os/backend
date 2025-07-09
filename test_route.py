import httpx
import asyncio

async def test_route():
    async with httpx.AsyncClient() as client:
        response = await client.post(
            'http://localhost:8000/api/v1/instagram/fetch-next-page',
            headers={
                'Authorization': 'Bearer heycontent_test_123',
                'Content-Type': 'application/json'
            },
            json={
                'userId': 'test',
                'instagramAccountId': 'test'
            }
        )
        print(f'Status: {response.status_code}')
        print(f'Response: {response.text}')

if __name__ == "__main__":
    asyncio.run(test_route()) 