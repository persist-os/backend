import pytest
import httpx

BASE_URL = "https://your-convex-url.convex.cloud"  # Change to your deployed Convex URL
REAL_USER_ID = "test-user-id"  # User ID of the user you want to test with
TEST_EMAIL = "test@example.com"
TEST_STRIPE_CUSTOMER_ID = "cus_test"
TEST_STRIPE_SUBSCRIPTION_ID = "sub_test"
TEST_NOTE_CONTENT = "test"
TEST_ANALYSIS_ID = "dummy-analysis-id"
TEST_API_KEY = "testkey"

# Only endpoints that do NOT require a real noteId/analysisId
ENDPOINTS = [
    # (METHOD, PATH, PAYLOAD)
    ("GET", "/getNotesByUser", {"userId": REAL_USER_ID}),
    ("GET", "/getAnalysesByUser", {"userId": REAL_USER_ID, "limit": 1}),
    ("GET", "/getAnalysesByUserPlatform", {"userId": REAL_USER_ID, "platform": "web", "limit": 1}),
    ("POST", "/api/users/testuser/stripe/customer", {"stripeCustomerId": "cus_test"}),
    ("GET", "/api/users/testuser/stripe/customer", None),
    ("POST", "/api/users/testuser/stripe/customer/update", {"email": "test@example.com"}),
    ("POST", "/api/users/testuser/stripe/subscription", {
        "userId": REAL_USER_ID,
        "stripeSubscriptionId": "sub_test",
        "stripeCustomerId": "cus_test",
        "status": "active",
        "planId": "monthly_basic",
        "plan": "monthly_basic",
        "priceId": "price_test",
        "meteredPriceId": "price_metered",
        "currentPeriodStart": 1717000000,
        "currentPeriodEnd": 1719600000,
        "cancelAtPeriodEnd": False,
        "includedRequests": 100,
        "items": []
    }),
    ("GET", "/api/users/testuser/stripe/subscription", None),
    ("GET", "/api/users/testuser/stripe/subscription/item?meterName=api_requests", None),
    ("POST", "/api/users/testuser/usage/log", {
        "userId": REAL_USER_ID,
        "timestamp": 1717000000,
        "model": "test",
        "status": "test",
        "qty": 1
    }),
    ("GET", "/api/users/testuser/usage/summary", None),
    ("POST", "/api/users/testuser/usage/reset", {
        "userId": REAL_USER_ID,
        "periodStart": 1717000000,
        "periodEnd": 1719600000,
        "includedRequests": 100
    }),
    # ...add all other endpoints that do not require a real noteId/analysisId...
]

@pytest.fixture(scope="module")
async def real_note_id():
    async with httpx.AsyncClient() as client:
        payload = {"userId": REAL_USER_ID, "content": TEST_NOTE_CONTENT, "platform": "web"}
        response = await client.post(BASE_URL + "/createNote", json=payload)
        assert response.status_code in (200, 201)
        data = response.json()
        assert data.get("success")
        print("createNote response:", data)
        return data["note"]["_id"]

@pytest.mark.asyncio
@pytest.mark.parametrize("method,path,payload", ENDPOINTS)
async def test_http_action_endpoint(method, path, payload):
    async with httpx.AsyncClient() as client:
        url = BASE_URL + path
        if method == "GET":
            if payload:
                response = await client.get(url, params=payload)
            else:
                response = await client.get(url)
        elif method == "POST":
            response = await client.post(url, json=payload)
        elif method == "PATCH":
            response = await client.patch(url, json=payload)
        elif method == "DELETE":
            response = await client.delete(url, params=payload)
        else:
            pytest.fail(f"Unsupported method: {method}")

        assert response.status_code < 500, f"{method} {path} failed: {response.text}"
        print(f"{method} {path} => {response.status_code} {response.text}")

@pytest.mark.asyncio
async def test_note_endpoints(real_note_id):
    note_id = await real_note_id
    async with httpx.AsyncClient() as client:
        # GET /getNote
        response = await client.get(BASE_URL + "/getNote", params={"noteId": note_id, "userId": REAL_USER_ID})
        assert response.status_code == 200

        # PATCH /updateNote
        response = await client.patch(BASE_URL + "/updateNote", json={"noteId": note_id, "updates": {"content": "updated"}, "userId": REAL_USER_ID})
        assert response.status_code < 500

        # DELETE /deleteNote
        response = await client.delete(BASE_URL + "/deleteNote", params={"noteId": note_id, "userId": REAL_USER_ID})
        assert response.status_code < 500

        # GET /getAnalysesByNote
        response = await client.get(BASE_URL + "/getAnalysesByNote", params={"noteId": note_id})
        assert response.status_code < 500

        # You can add more note-related endpoints here, using note_id

ALL_ENDPOINTS = [
    # USER ROUTES
    ("GET", "/api/http/getUserById", {"userId": REAL_USER_ID}),
    ("POST", "/api/http/createUser", {"userId": "testuser", "email": TEST_EMAIL}),
    ("PATCH", "/api/http/updateUser", {"userId": REAL_USER_ID, "updates": {"email": "new@example.com"}}),
    ("GET", "/api/http/getUserByEmail", {"email": TEST_EMAIL}),
    ("GET", "/api/http/getUserPersona", {"userId": REAL_USER_ID}),
    # API KEY ROUTES
    ("POST", "/insertApiKey", {"userId": REAL_USER_ID, "name": "test", "key": TEST_API_KEY}),
    ("POST", "/validateApiKey", {"apiKey": TEST_API_KEY}),
    ("GET", "/getUserApiKeys", {"userId": REAL_USER_ID}),
    ("DELETE", "/deleteApiKey", {"userId": REAL_USER_ID, "apiKeyId": "dummy"}),
    # NOTES ROUTES
    ("POST", "/createNote", {"userId": REAL_USER_ID, "content": TEST_NOTE_CONTENT, "platform": "web"}),
    ("GET", "/getNotesByUser", {"userId": REAL_USER_ID}),
    ("POST", "/linkAnalysisToNote", {"noteId": "dummy", "analysisId": TEST_ANALYSIS_ID}),
    ("POST", "/createAnalysis", {"userId": REAL_USER_ID, "noteId": "dummy", "platform": "web", "type": "test"}),
    ("GET", "/getAnalysesByUser", {"userId": REAL_USER_ID}),
    ("GET", "/getAnalysesByUserPlatform", {"userId": REAL_USER_ID, "platform": "web"}),
    # GMAIL ROUTES
    ("GET", "/getGmailTokens", {"userId": REAL_USER_ID}),
    ("POST", "/updateGmailToken", {"userId": REAL_USER_ID, "token": "dummy"}),
    ("POST", "/saveGmailAccount", {"userId": REAL_USER_ID, "email": TEST_EMAIL, "token": "dummy"}),
    ("POST", "/storeGmailFullProfile", {"userId": REAL_USER_ID, "profile": {}}),
    # YOUTUBE ROUTES
    ("GET", "/api/users/testuser/youtube/tokens", None),
    ("POST", "/api/users/testuser/youtube/videos/testvideo/analysis", {"userId": REAL_USER_ID, "videoId": "testvideo", "analysis": {}}),
    ("POST", "/api/users/testuser/youtube/token", {"userId": REAL_USER_ID, "token": "dummy"}),
    ("POST", "/api/users/testuser/youtube/full_profile", {"userId": REAL_USER_ID, "profile": {}}),
    ("POST", "/api/users/testuser/youtube/channel", {"userId": REAL_USER_ID, "channel": {}}),
    ("GET", "/api/users/testuser/youtube/video-data", {"userId": REAL_USER_ID, "videoId": "testvideo"}),
    # CONVERSATION ROUTES
    ("POST", "/createConversation", {"userId": REAL_USER_ID, "participants": [REAL_USER_ID]}),
    ("POST", "/addMessageToConversation", {"conversationId": "dummy", "userId": REAL_USER_ID, "message": "hi"}),
    # INSTAGRAM ROUTES
    ("POST", "/instagram/testuser/delete", {"userId": REAL_USER_ID}),
    ("GET", "/api/users/testuser/instagram/tokens", None),
    ("POST", "/api/users/testuser/instagram/token", {"userId": REAL_USER_ID, "token": "dummy"}),
    ("POST", "/api/users/testuser/instagram/posts/bulk", {"userId": REAL_USER_ID, "posts": []}),
    ("POST", "/api/users/testuser/instagram/profile", {"userId": REAL_USER_ID, "profile": {}}),
    ("GET", "/api/users/testuser/instagram/post/testpost", None),
    ("GET", "/api/users/testuser/instagram/post/testpost/insights", None),
    ("GET", "/api/users/testuser/instagram/post/testpost/comments", None),
    # STRIPE/SUBSCRIPTION ROUTES
    ("GET", "/api/users/testuser/stripe/subscription", None),
    ("POST", "/api/users/testuser/stripe/customer", {"stripeCustomerId": TEST_STRIPE_CUSTOMER_ID}),
    ("GET", "/api/users/testuser/stripe/customer", None),
    ("POST", "/api/users/testuser/stripe/customer/update", {"email": TEST_EMAIL}),
    ("POST", "/api/users/testuser/stripe/subscription", {
        "userId": REAL_USER_ID,
        "stripeSubscriptionId": TEST_STRIPE_SUBSCRIPTION_ID,
        "stripeCustomerId": TEST_STRIPE_CUSTOMER_ID,
        "status": "active",
        "planId": "monthly_basic",
        "plan": "monthly_basic",
        "priceId": "price_test",
        "meteredPriceId": "price_metered",
        "currentPeriodStart": 1717000000,
        "currentPeriodEnd": 1719600000,
        "cancelAtPeriodEnd": False,
        "includedRequests": 100,
        "items": []
    }),
    ("PATCH", "/api/stripe/subscriptions/testsub", {"status": "active"}),
    ("GET", "/api/users/testuser/stripe/subscription/item", {"meterName": "api_requests"}),
    # RATE LIMITING ROUTES
    ("POST", "/getRateLimitData", {"userId": REAL_USER_ID}),
    ("POST", "/addRateLimitRequest", {"userId": REAL_USER_ID}),
    # USAGE EVENTS ROUTES
    ("POST", "/api/users/testuser/usage/log", {
        "userId": REAL_USER_ID,
        "timestamp": 1717000000,
        "model": "test",
        "status": "test",
        "qty": 1
    }),
    ("GET", "/api/users/testuser/usage/summary", None),
    ("POST", "/api/users/testuser/usage/reset", {
        "userId": REAL_USER_ID,
        "periodStart": 1717000000,
        "periodEnd": 1719600000,
        "includedRequests": 100
    }),
]

@pytest.mark.asyncio
@pytest.mark.parametrize("method,path,payload", ALL_ENDPOINTS)
async def test_all_http_actions(method, path, payload, real_note_id):
    # Substitute noteId if needed
    if payload and "noteId" in payload and payload["noteId"] == "dummy":
        payload["noteId"] = await real_note_id
    if "noteId" in path and "dummy" in path:
        path = path.replace("dummy", real_note_id)
    async with httpx.AsyncClient() as client:
        url = BASE_URL + path
        if method == "GET":
            if payload:
                response = await client.get(url, params=payload)
            else:
                response = await client.get(url)
        elif method == "POST":
            response = await client.post(url, json=payload)
        elif method == "PATCH":
            response = await client.patch(url, json=payload)
        elif method == "DELETE":
            response = await client.delete(url, params=payload)
        else:
            pytest.fail(f"Unsupported method: {method}")
        assert response.status_code < 500, f"{method} {path} failed: {response.text}"
        print(f"{method} {path} => {response.status_code} {response.text}")

@pytest.mark.asyncio
async def test_note_endpoints(real_note_id):
    note_id = await real_note_id
    async with httpx.AsyncClient() as client:
        # GET /getNote
        response = await client.get(BASE_URL + "/getNote", params={"noteId": note_id, "userId": REAL_USER_ID})
        assert response.status_code == 200

        # PATCH /updateNote
        response = await client.patch(BASE_URL + "/updateNote", json={"noteId": note_id, "updates": {"content": "updated"}, "userId": REAL_USER_ID})
        assert response.status_code < 500

        # DELETE /deleteNote
        response = await client.delete(BASE_URL + "/deleteNote", params={"noteId": note_id, "userId": REAL_USER_ID})
        assert response.status_code < 500

        # GET /getAnalysesByNote
        response = await client.get(BASE_URL + "/getAnalysesByNote", params={"noteId": note_id})
        assert response.status_code < 500

        # You can add more note-related endpoints here, using note_id
