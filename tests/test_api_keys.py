import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock, AsyncMock
import hashlib
import secrets
from fastapi import HTTPException # Ensure HTTPException is imported

# Assuming your FastAPI app instance is created in 'app.main.main:app'
# Adjust the import path if necessary
try:
    from app.main import app
except ImportError:
    # Provide a fallback or handle the case where app cannot be imported directly
    # This might happen if tests are run from a different context.
    # For simplicity, we'll raise an error if the app cannot be found.
    raise ImportError("Could not import 'app' from 'app.main'. Ensure the path is correct "
                      "and necessary initializations (like environment variables) are handled "
                      "if required for app creation.")


# Import the functions to be unit tested
from app.auth.api_keys.generate import generate_raw_api_key, hash_api_key
# Import Convex functions to test directly and for validation
from app.convex_toolkit.api.api_keys import insert_api_key, validate_api_key


# --- Constants ---
MOCK_USER_ID = "jK1kZhEM1ATjSiF9HPRPoM2Zhdu1"
MOCK_USER_DATA = {"uid": MOCK_USER_ID, "email": "test@example.com"}
MOCK_RAW_KEY = secrets.token_hex(32) # Generate a realistic key for mocking
MOCK_HASHED_KEY = hashlib.sha256(MOCK_RAW_KEY.encode('utf-8')).hexdigest()
# Unique ID/hash for direct Convex tests to avoid collisions
LIVE_TEST_USER_ID = f"live_test_user_{secrets.token_hex(4)}"
LIVE_TEST_KEY_HASH = hash_api_key(f"live_test_key_{secrets.token_hex(16)}")

# --- Fixtures ---

@pytest.fixture
def client():
    """Provides a FastAPI TestClient instance."""
    return TestClient(app)

# --- Unit Tests for Helper Functions ---

def test_generate_raw_api_key_format():
    """Test if the generated key has the correct format and length."""
    key = generate_raw_api_key("test_user_id")  # Pass a dummy user_id
    assert isinstance(key, str)
    assert len(key) == 64  # 32 bytes * 2 hex chars/byte
    assert all(c in '0123456789abcdef' for c in key)

def test_generate_raw_api_key_uniqueness():
    """Test if generated keys are unique (highly probable)."""
    keys = {generate_raw_api_key(f"user_{i}") for i in range(100)}
    assert len(keys) == 100

def test_hash_api_key_consistency():
    """Test if hashing the same key produces the same hash."""
    key = "mysecretkey"
    hash1 = hash_api_key(key)
    hash2 = hash_api_key(key)
    assert hash1 == hash2
    expected_hash = hashlib.sha256(key.encode('utf-8')).hexdigest()
    assert hash1 == expected_hash

def test_hash_api_key_difference():
    """Test if hashing different keys produces different hashes."""
    key1 = "mysecretkey1"
    key2 = "mysecretkey2"
    hash1 = hash_api_key(key1)
    hash2 = hash_api_key(key2)
    assert hash1 != hash2

# --- Integration Tests for API Endpoint ---

@patch('app.auth.auth_service.authenticate_request', return_value=MOCK_USER_ID)
@patch('app.routes.api_keys.generate_raw_api_key', return_value=MOCK_RAW_KEY)
@patch('app.routes.api_keys.hash_api_key', return_value=MOCK_HASHED_KEY)
@pytest.mark.asyncio # Mark test as async to use await
async def test_create_api_key_success_live(mock_hash_key: MagicMock, mock_generate_key: MagicMock, mock_authenticate: MagicMock, client: TestClient):
    """Test successful API key creation with LIVE Convex interaction."""
    response = client.post("/api/create-api-key") # FastAPI TestClient handles async endpoint correctly

    assert response.status_code == 200
    assert response.json() == {"api_key": MOCK_RAW_KEY}

    # Verify mocks for non-Convex parts were called
    mock_authenticate.assert_called_once()
    mock_generate_key.assert_called_once()
    mock_hash_key.assert_called_once_with(MOCK_RAW_KEY)

    # --- Live Convex Validation ---
    # Add a small delay if needed, although Convex updates are usually fast
    # import asyncio
    # await asyncio.sleep(1)
    # Now, directly validate if the key was stored in Convex
    validated_user_id = await validate_api_key(MOCK_HASHED_KEY)
    assert validated_user_id == MOCK_USER_ID, f"Live Convex validation failed for hash {MOCK_HASHED_KEY}"

@patch('app.auth.auth_service.authenticate_request', side_effect=HTTPException(status_code=401, detail="Not authenticated"))
def test_create_api_key_unauthenticated(mock_authenticate: MagicMock, client: TestClient):
    """Test API key creation when user is not authenticated."""
    # Side effect is already set in the patch decorator

    response = client.post("/api/create-api-key")

    assert response.status_code == 401
    assert "Not authenticated" in response.json()["detail"]
    mock_authenticate.assert_called_once()

@patch('app.auth.auth_service.authenticate_request', return_value=MOCK_USER_ID)
@patch('app.routes.api_keys.generate_raw_api_key', return_value=MOCK_RAW_KEY)
@patch('app.routes.api_keys.hash_api_key', return_value=MOCK_HASHED_KEY)
def test_create_api_key_valid_user_data(mock_hash_key: MagicMock, mock_generate_key: MagicMock, mock_authenticate: MagicMock, client: TestClient):
    """Test API key creation succeeds when dependency provides a valid user ID."""
    response = client.post("/api/create-api-key")

    # Expect success now
    assert response.status_code == 200 
    assert response.json() == {"api_key": MOCK_RAW_KEY}
    mock_authenticate.assert_called_once()
    mock_generate_key.assert_called_once()
    mock_hash_key.assert_called_once_with(MOCK_RAW_KEY)

# --- Direct Convex API Function Tests (Live) ---

@pytest.mark.asyncio
async def test_convex_insert_and_validate_live():
    """
    Tests inserting a key directly via insert_api_key and then validating it
    using validate_api_key against the live Convex deployment.
    Requires CONVEX_HTTP_URL and CONVEX_DEPLOYMENT_KEY env vars to be set.
    """
    print(f"\nRunning live Convex test with User ID: {LIVE_TEST_USER_ID}, Key Hash: {LIVE_TEST_KEY_HASH[:10]}...") # Print part of hash

    # 1. Insert the key
    await insert_api_key(user_id=LIVE_TEST_USER_ID, key_hash=LIVE_TEST_KEY_HASH)

    # Optional: Add a small delay if running into race conditions, though usually not needed
    # import asyncio
    # await asyncio.sleep(1)

    # 2. Validate the newly inserted key
    validated_user_id = await validate_api_key(LIVE_TEST_KEY_HASH)
    assert validated_user_id == LIVE_TEST_USER_ID, f"Validation failed for live test key hash {LIVE_TEST_KEY_HASH[:10]}..."

    # 3. Validate a non-existent key
    non_existent_hash = f"non_existent_{secrets.token_hex(16)}"
    validated_non_existent = await validate_api_key(non_existent_hash)
    assert validated_non_existent is None, f"Validation for non-existent hash {non_existent_hash[:10]}... should return None"

    print(f"Live Convex test for User ID: {LIVE_TEST_USER_ID} completed.")

# Consider adding cleanup logic here if needed, e.g., using a fixture
# or calling a hypothetical `delete_api_key` function. 