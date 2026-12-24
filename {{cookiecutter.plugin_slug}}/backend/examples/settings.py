"""Run with bash tests/compat.sh using the selected platform SDK."""
from fuzzypeanut_sdk.settings import limit_conflict, merge_lists, resolve_limit, resolve_override

# Resolve validated settings for one member in one organization.
topics = merge_lists({
    "server": ["announcements"],
    "organization": ["events", "announcements"],
    "personal": ["birthdays"],
})
assert topics == [
    {"value": "announcements", "source": "server"},
    {"value": "events", "source": "organization"},
    {"value": "birthdays", "source": "personal"},
]

greeting = resolve_override({
    "server": {"value": "Hello"},
    "organization": {"value": "Welcome", "locked": True},
    "personal": {"value": "Hi"},
})
assert greeting == {"value": "Welcome", "locked": True, "source": "organization"}

# A tighter limit changes the page size without overwriting the saved choice.
saved = 20
server = {"min": 1, "max": 50}
page = resolve_limit({"server": server, "organization": {"max": 10}}, saved)
assert page["value"] == 10 and page["maxSource"] == "organization"
assert resolve_limit({"server": server}, saved)["value"] == saved

# Check a new write before saving it. Clearing the choice is still allowed.
bounds = {"min": page["min"], "max": page["max"]}
assert limit_conflict(bounds, saved) == {"code": "LIMIT_CONFLICT", "min": 1, "max": 10}
assert limit_conflict(bounds, None) is None
print("PASS settings example", topics, greeting, page)
