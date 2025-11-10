from typing import Dict, Iterable, List, Union

from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import ConvexResponseHandler, StandardConvexResponse
from app.models.agno_run_event_model import AgnoRunEvent


async def record_agno_run_events(events: Iterable[Union[AgnoRunEvent, Dict[str, object]]]) -> StandardConvexResponse:
    """Persist Agno run events to Convex via shared mutation."""

    payload: List[Dict[str, object]] = []
    for event in events:
        if isinstance(event, AgnoRunEvent):
            payload.append(event.to_convex_payload())
        else:
            payload.append(dict(event))

    response = await call_convex_api(
        path="api/agnoRunEvents/recordAgnoRunEvents",
        method="POST",
        args={"events": payload},
    )

    return ConvexResponseHandler.unwrap_convex_response(response, context="record_agno_run_events")
