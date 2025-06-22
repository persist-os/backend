# HeyContent API Integration Rules

This document provides rules and guidelines for integrating with external third-party APIs, such as Google (Gmail, YouTube) and Meta (Instagram). It is the source of truth for how the backend communicates with these platforms.

---

## 1. General Principles

- **Modularity & Location**: All logic for a specific API is encapsulated within its own "toolkit" directory. This isolates dependencies and makes the integration easier to maintain.
  - Gmail: `app/gmail_toolkit/`
  - YouTube: `app/youtube_toolkit/`
  - Instagram: `app/instagram_toolkit/`
- **Authentication**: All integrations use OAuth 2.0. User-specific credentials (access and refresh tokens) are securely fetched from the Convex database via helper functions.
  - `app.gmail_toolkit.credentials.get_gmail_credentials()`
  - `app.youtube_toolkit.credentials.get_youtube_credentials()`
  - `app.instagram_toolkit.credentials.get_instagram_credentials()`
- **Toolkit Structure**: Each integration has a primary `Toolkit` class (e.g., `GmailToolkit`) that inherits from `agno.tools.Toolkit`. This class registers the main functions (e.g., `get_emails`, `get_comments`) and often includes a caching mechanism for credentials to optimize performance within a single request.
- **Error Handling**: Functions should anticipate and handle API-specific errors, such as expired tokens, insufficient permissions, or not-found resources. Errors should be logged clearly.
- **Data Models**: Whenever possible, the data returned from external APIs should be parsed into Pydantic models (defined in `app/models/`) to ensure data consistency and validation.

---

## 2. Google (Gmail & YouTube)

The Google integrations use the `google-api-python-client` library. The OAuth 2.0 flow is managed via dedicated callback routes, and credentials are exchanged and stored securely in Convex.

### 2.1. Gmail Integration

- **Location**: `app/gmail_toolkit/`
- **Core Class**: `GmailToolkit` in `core.py`.
- **Authentication**: Uses the `https://www.googleapis.com/auth/gmail.readonly` scope. User credentials are fetched by `get_gmail_credentials(user_id)`.
- **Key Functionalities**:
  - `fetch_emails()`: Retrieves a list of emails, filterable by labels.
  - `fetch_threads()`: Retrieves email threads.
  - `fetch_attachments()`: Fetches attachments from a specific message.

### 2.2. YouTube Integration

- **Location**: `app/youtube_toolkit/`
- **Core Class**: `YoutubeToolkit` in `core.py`.
- **Authentication**: Uses multiple scopes, including `youtube.force-ssl` (for public data) and `yt-analytics.readonly` (for private analytics). Credentials are fetched by `get_youtube_credentials(user_id)`.
- **Key Functionalities**:
  - `fetch_all_channel_videos()`: Retrieves all videos for the user's channel.
  - `fetch_public_video_stats()`: Fetches public metrics like views and likes for any video.
  - `fetch_comments()`: Fetches the comment thread for a video.
  - `fetch_captions()`: Retrieves available captions/subtitles for a video.
  - `fetch_video_analytics()`: Fetches private analytics (e.g., watch time, demographics) for the user's own videos.

---

## 3. Meta (Instagram)

The Instagram integration uses the Instagram Graph API via direct `httpx` calls.

- **Location**: `app/instagram_toolkit/`
- **Authentication**:
  - The OAuth 2.0 authorization code flow is handled by `exchange_code_for_token()` in `instagram_api.py`. It exchanges a short-lived code for a long-lived access token.
  - User credentials (access token, user ID) are fetched from Convex by `get_instagram_credentials(user_id)`.
- **Core Logic**:
  - The `fetch_ig_data()` function in `fetch_ig_data.py` is the central, generic function for all API calls. It handles adding the access token, making the request, and processing pagination and errors.
- **Key Functionalities** (Implemented in various `fetch_*.py` files):
  - **Fetch User Data**: Retrieves profile information for the authenticated user.
  - **Fetch Media**: Retrieves a user's photos, videos, and stories.
  - **Fetch Post Insights**: Gathers metrics for specific media items (likes, comments, reach).
  - **Fetch Profile Insights**: Gathers aggregate analytics for the entire account.
  - **Fetch Comments**: Retrieves comments on a specific media item.
- **Webhooks**: The application has endpoints (e.g., `app/routes/instagram_delete.py`) to handle webhook notifications from Meta, such as when a user deauthorizes the app.
