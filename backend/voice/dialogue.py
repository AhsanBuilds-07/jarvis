"""Normalize only user utterances. Context lives for one awake conversation."""
import json
import re

from backend.ai import ollama_client
from backend.automation import applications
from backend.automation.common import Unavailable

WAKE = re.compile(r"^(?:(?:hey|hi|hello|हे)[ ,]+)?(?:jarvis|jarvis's|जार्विस|जारविस)(?:[ ,.!?।:]+|$)", re.I)
STOP = {"stop", "stop speaking", "stop generating", "bas", "ruk jao", "chup ho jao", "wait",
        "बस", "रुक जाओ", "चुप हो जाओ", "स्टॉप", "रुको"}
SLEEP = {"thank you jarvis", "thank you", "that's all", "that’s all", "bas jarvis",
         "abhi ke liye itna hi", "go to sleep", "बस जार्विस", "धन्यवाद जार्विस"}
OFF = {"disable hands free mode", "disable hands-free mode", "turn off hands free", "microphone off"}
NAMES = {
    r"वी\s*एस\s*कोड|वीएसकोड|v\.?\s*s\.?\s*code": "VS Code",
    "क्रोम": "Chrome", "फायरफॉक्स": "Firefox", "टर्मिनल": "Terminal", "कैलकुलेटर": "Calculator",
    "यूट्यूब|you tube": "YouTube", "गूगल": "Google", "गिटहब|git hub": "GitHub",
    "डाउनलोड्स": "Downloads", "लीटकोड": "LeetCode", "स्पॉटिफाई": "Spotify",
    "वॉल्यूम|वाल्यूम": "Volume", "ब्राइटनेस": "Brightness",
}
NUMBERS = dict(zip("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(20)))
NUMBERS.update(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
NUMBERS.update({"one hundred":100, "hundred":100, "बीस":20, "तीस":30, "चालीस":40, "पचास":50, "साठ":60})


def normalize(text):
    raw = WAKE.sub("", text.strip()).strip(" ,.!?।")
    raw = re.sub(r"^(?:(?:yaar|zara|please|can you|could you|would you|ज़रा)[ ,]+)+", "", raw, flags=re.I)
    raw = re.sub(r"^mujhe (.+?) (?:chahiye|chahie)$", r"open \1", raw, flags=re.I)
    if re.match(r"^(?:create|find|delete|move|rename|copy|add|search|write|explain)\b", raw, re.I):
        return raw
    raw = re.sub(r" (?:bhi|भी) (kholo|open karo|खोलो)$", r" \1", raw, flags=re.I)
    raw = re.sub(r" (?:chalu kar do|start karo)$", " chalu karo", raw, flags=re.I)
    raw = re.sub(r"\bthodi\b", "thoda", raw, flags=re.I)
    if re.fullmatch(r"(?:open )?(?:my )?(?:web )?browser(?: chalu karo| kholo)?", raw, re.I):
        from backend.automation.controls import capabilities
        browser = (capabilities()["default_browser"] or "").casefold()
        for name in ("Chrome", "Chromium", "Firefox"):
            if name.lower() in browser:
                return "Open " + name
        raise Unavailable("Which browser should I open? Say Open Chrome or Open Firefox.")
    if raw.lower() in {"mute my laptop", "unmute", "unmute my laptop"}:
        return ("unmute" if raw.lower().startswith("un") else "mute") + " volume"
    if raw.lower() == "which application uses the most memory":
        return "Top memory"
    if re.fullmatch(r"(?:बेटरी|बैटरी|बैट्री|बट्री|बैटी) कितनी है", raw):
        return "battery status"
    if re.fullmatch(r"(?:chrome|chromium|क्रोम) (?:or|ya|या) (?:chromium|chrome)(?: kholo)?", raw, re.I):
        raise Unavailable("Did you mean Chrome or Chromium? Say the full app name.")
    for pattern, replacement in NAMES.items():
        match = re.match(r"^((?:open |launch |set )?)(?:" + pattern + r")(?=[, ]|$)", raw, re.I)
        if match:
            raw = match[1] + replacement + raw[match.end():].lstrip(",")
            break
    if re.match(r"^(?:set )?(?:volume|brightness|timer)|^(?:set a )?timer", raw, re.I):
        raw = raw.translate(str.maketrans("०१२३४५६७८९", "0123456789"))
        raw = raw.replace("प्रतिशत", "percent").replace("परसेंट", "percent").replace("कर दो", "kar do")
        raw = re.sub(r" (?:थोड़ी |थोड़ा )?कम करो$", " kam karo", raw)
        raw = re.sub(r" (?:थोड़ी |थोड़ा )?बढ़ा(?:ओ| दो)$", " badhao", raw)
        for name in sorted(NUMBERS, key=len, reverse=True):
            raw = re.sub(r"(?<!\S)" + name + r"(?=\s|%|$)", str(NUMBERS[name]), raw, flags=re.I)
        raw = re.sub(r"\b([2-9])0[ -]([1-9])\b", r"\1\2", raw)
    return raw


class Context:
    app = site = level = last = topic = pending = None
    previous = None

    def record(self, action, result):
        if action.kind == "open_app":
            self.app = self.last = action.value
        elif action.kind in {"bookmark", "search"}:
            self.site = self.last = action.target or action.value
        elif action.kind in {"brightness", "volume"}:
            self.level = action.kind
            match = re.search(r"(\d+)%", result)
            if match:
                self.previous = (self.previous[1] if self.previous and self.previous[1][0] == self.level else None,
                                 (self.level, match[1]))
        self.action = action.kind

    def resolve(self, raw):
        text = normalize(raw)
        cmd = text.casefold()
        pending, self.pending = self.pending, None
        if pending == "app" and cmd in applications.ALIASES:
            return "Open " + text
        if pending == "search" and self.site in {"youtube", "google"}:
            return f"Search {text} on {self.site}"
        if cmd in {"usko band karo", "close it", "उसे बंद करो"}:
            if not self.app or self.last != self.app:
                raise Unavailable("Which application should I close?")
            return "Close " + self.app
        if cmd in {"open that again", "open it again", "phir se kholo"}:
            if self.last:
                return "Open " + self.last
            raise Unavailable("What should I reopen?")
        if cmd in {"aur thoda badhao", "aur badhao", "a little more", "aur thoda kam karo"}:
            if not self.level:
                raise Unavailable("Volume or brightness?")
            return ("Decrease " if "kam" in cmd else "Increase ") + self.level
        if cmd in {"wapas pehle wala karo", "restore the previous value"}:
            if self.previous and self.previous[0]:
                return "Set %s to %s" % self.previous[0]
            raise Unavailable("Please say which setting and value to restore.")
        query = re.fullmatch(r"(?:usme|usmein) (?:(.+?) )?search karo|search (.+) there", text, re.I)
        if query:
            if self.site not in {"youtube", "google"}:
                raise Unavailable("Where should I search, Google or YouTube?")
            value = query[1] or query[2]
            if not value:
                self.pending = "search"
                raise Unavailable("What should I search for?")
            return f"Search {value} on {self.site}"
        if re.match(r"^(?:isko|yeh|ise) .*?(?:explain|samjhao)", cmd) and not self.topic:
            raise Unavailable("Which topic should I explain?")
        if re.fullmatch(r"VS Code[, ]+(?:कोला|कोलो|खुला)", text, re.I):
            self.pending = "app"
            raise Unavailable("Did you mean VS Code? Please say Open VS Code.")
        if cmd in applications.ALIASES or re.fullmatch(r"(?:chrome|chromium|vs code)[ -]?(?:color|khula|kola)", cmd):
            self.pending = "app"
            raise Unavailable("Which application should I open? Please say its name clearly.")
        return text


async def suggest_app(text, brain, options):
    """An ambiguous request can earn a question, never authority to run a tool."""
    if brain.busy.locked():
        return None
    names = list(applications.BINARIES)
    async with brain.busy:
        state = await ollama_client.status(options.model)
        if not state["ready"]:
            return None
        schema = {"type":"object", "additionalProperties":False, "required":["intent", "application"],
                  "properties":{"intent":{"const":"open_application"}, "application":{"enum":names}}}
        payload = dict(model=state.get("direct_model") or options.model, stream=True, format=schema,
                       keep_alive=options.keep_alive, options={"num_ctx":2048, "num_predict":60, "temperature":0},
                       messages=[{"role":"system","content":"Suggest one installed application. JSON only."},
                                 {"role":"user","content":text}])
        if state.get("thinking"):
            payload["think"] = False
        raw = ""
        async for chunk in ollama_client.stream(payload):
            raw += chunk.get("message", {}).get("content", "")
            if len(raw) > 256:
                return None
        data = json.loads(raw)
        if (isinstance(data, dict) and data.get("application") in names and
                data == {"intent":"open_application", "application":data["application"]}):
            return data["application"]
