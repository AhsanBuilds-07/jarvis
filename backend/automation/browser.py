"""Explicit HTTP(S) bookmarks and search providers only."""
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
            ports = {"http": 80, "https": 443}
            host = parsed.hostname or ""
            labels = host.rstrip(".").split(".")
            if (parsed.scheme in ports and parsed.port in (None, ports[parsed.scheme])
                    and parsed.username is None and len(labels) >= 2 and labels[-1].isalpha()
                    and labels[-1].lower() not in {"localhost", "local"}
                    and all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                            for label in labels)):
                return address
        except ValueError:
            pass
    raise Unavailable("Choose a configured HTTP(S) bookmark or a short Google or YouTube query.")


def browse(action):
    open_default(url(action))
    return f"Sent {action.target or action.value} to your default browser."
