"""Private Google event properties used to round-trip Gnosi travel times."""

from typing import Any

_TRAVEL_FIELDS = {
    "gnosiTravelBeforeMinutes": "travel_time",
    "gnosiTravelAfterMinutes": "travel_time_after",
}


def private_event_properties(event: dict[str, Any]) -> dict[str, Any]:
    properties = event.get("extendedProperties")
    if not isinstance(properties, dict):
        return {}
    values = properties.get("private")
    return values if isinstance(values, dict) else {}


def _valid_minutes(value: object) -> bool:
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 5
        and value.isascii()
        and value.isdecimal()
        and int(value) > 0
    )


def google_travel_times(event: dict[str, Any]) -> dict[str, str]:
    """Normalize our keys only; never expose other private event properties."""
    private = private_event_properties(event)
    return {
        field: private[key]
        for key, field in _TRAVEL_FIELDS.items()
        if _valid_minutes(private.get(key))
    }


def google_travel_patch(
    patch: dict[str, Any], event: dict[str, Any]
) -> dict[str, dict[str, str | None]]:
    requested = private_event_properties(patch)
    current = private_event_properties(event)
    changes = {
        key: requested[key]
        for key in _TRAVEL_FIELDS
        if key in requested
        and (requested[key] is None or _valid_minutes(requested[key]))
        and requested[key] != current.get(key)
    }
    # The Calendar PATCH API leaves omitted extended-property keys unchanged.
    # An explicit null is Google's documented way to clear just one key.
    return {"private": changes} if changes else {}
