"""Explicit HTTPS bookmarks and search providers only."""
import re
from urllib.parse import urlencode, urlsplit

from .common import Unavailable, config, open_default

BOOKMARKS = config("bookmarks")
ALIASES = {"github repository": "jarvis repository", "jarvis github repository": "jarvis repository",
           "github repo": "jarvis repository",
           "stack overflow": "stack overflow", "stackoverflow": "stack overflow",
           "chat gpt": "chatgpt", "you tube": "youtube", "यूट्यूब": "youtube", "गूगल": "google"}


def url(action):
    if action.kind == "search" and action.target in {"google", "youtube"} and 0 < len(action.value) <= 400:
        if action.target == "youtube":
            return "https://www.youtube.com/results?" + urlencode({"search_query": action.value})
        return "https://www.google.com/search?" + urlencode({"q": action.value})
    address = BOOKMARKS.get(action.value) if action.kind == "bookmark" else None
    if isinstance(address, str) and not re.search(r"[\s\\\x00-\x1f]", address):
        try:
            parsed = urlsplit(address)
            if (parsed.scheme == "https" and parsed.hostname and parsed.port in (None, 443)
                    and parsed.username is None and re.fullmatch(r"[a-zA-Z0-9.-]+", parsed.hostname)):
                return address
        except ValueError:
            pass
    raise Unavailable("Choose a configured HTTPS bookmark or a short Google or YouTube query.")


def browse(action):
    open_default(url(action))
    return f"Sent {action.target or action.value} to your default browser."
