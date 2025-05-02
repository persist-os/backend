from fastapi import APIRouter, Request, HTTPException
from app.utility.gmail_auth import create_oauth_flow
from app.convex_toolkit import ConvexToolkit
from fastapi.responses import RedirectResponse

router = APIRouter()
convex_toolkit = ConvexToolkit()

@router.get("/auth/gmail/callback")
async def gmail_oauth_callback(request: Request):
    code = request.query_params.get("code")
    state = request.query_params.get("state")  # Should contain user_id if set in frontend

    if not code:
        raise HTTPException(status_code=400, detail="Missing code in callback")

    # You should validate the state parameter if you use it for user_id or CSRF protection
    user_id = state
    if not user_id:
        raise HTTPException(status_code=400, detail="Missing user_id in state parameter")

    try:
        flow = create_oauth_flow()
        flow.fetch_token(code=code)
        credentials = flow.credentials

        # Store tokens in Convex
        convex_toolkit.save_gmail_token(
            user_id=user_id,
            email=credentials.id_token.get("email") if credentials.id_token else None,
            access_token=credentials.token,
            refresh_token=credentials.refresh_token,
        )
        # Optionally redirect to a frontend page
        return RedirectResponse(url="/success?gmail=connected")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to complete Gmail OAuth: {str(e)}")
