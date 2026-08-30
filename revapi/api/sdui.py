"""
High-level SDUI component invocation.

Wraps `client.sdui_component()` with the standard profile-component
payload shape (isSelfView, vanityName, profileId, screenId).
"""

from __future__ import annotations

from typing import Any, Optional


_PROFILE_SCREEN_ID = "com.linkedin.sdui.flagshipnav.profile.Profile"


def sdui_profile_component(
    client: Any,
    component_id: str,
    *,
    vanity: str,
    is_self_view: bool = False,
    extra_state: Optional[dict] = None,
) -> dict:
    """
    POST to the SDUI component endpoint with the standard profile payload.

    `component_id` is e.g. `com.linkedin.sdui.generated.profile.dsl.impl.profileCardsBelowActivityPart1WithoutExp`.
    `extra_state` lets callers pass extra fields like `cardType`.
    """
    payload: dict = {
        "isSelfView": is_self_view,
        "vanityName": vanity,
        "profileComponentState": {"profileId": vanity},
        "screenId": _PROFILE_SCREEN_ID,
    }
    if extra_state:
        payload["profileComponentState"].update(extra_state)
    return client.sdui_component(component_id, payload)
