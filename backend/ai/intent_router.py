"""Only original user text reaches this router. Model output never does."""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Intent:
    category: str
    command: str = ""
    argument: str = ""


def route(text: str) -> Intent:
    raw = " ".join(text.split()).rstrip("?.!।")
    raw = re.sub(r"^(?:(?:hey|hello|hi|namaste)\s+)?(?:jarvis|जार्विस)(?=$|[, :])[, :]*", "", raw, flags=re.I)
    cmd = re.sub(r"^(?:please |can you |could you |would you )+", "", raw.casefold())
    if not cmd:
        return Intent("system", "hello" if text.strip() else "empty")
    if cmd in {"stop generating", "cancel generation", "stop generation", "stop", "cancel", "रुको"}:
        return Intent("voice", "cancel")
    if re.fullmatch(r"(?:stop (?:speaking|talking)|mute|be quiet|chup ho jao|(?:bolna )?band karo|चुप हो जाओ)", cmd):
        return Intent("voice", "stop_speaking")
    if cmd in {"clear", "clear chat", "new chat"}:
        return Intent("system", "clear")
    match = re.match(r"(?:add (?:a )?task(?: to)?|(?:ek )?task add karo|टास्क जोड़ो)(?:\s*:\s*|\s+|$)(.*)", cmd)
    if match:
        name = raw[-len(match[1]):].strip() if match[1] else ""
        return Intent("task", "add_task", name)
    if re.fullmatch(r"(?:(?:show|list|tell)(?: me)? |what (?:are )?)?(?:(?:my|the|mere|pending|are|current) )*(?:tasks?|टास्क)(?: are pending| pending| batao| दिखाओ)?", cmd) or cmd == "pending":
        return Intent("task", "tasks")
    if cmd in {"help", "system", "system status", "status", "system usage", "सिस्टम"}:
        return Intent("system", "help" if cmd == "help" else "system")
    if re.fullmatch(r"(?:(?:what(?:'s| is)?|tell me|show|current|the|aaj ki|kitna|today's|आज की|अभी का) )*(time|date|समय|तारीख)(?: is it| hua hai| kya hai| today| क्या है)?", cmd):
        return Intent("system", "date" if re.search("date|तारीख", cmd) else "time")
    if re.match(r"(?:open|launch|install|download|send|delete|remove|update|complete|mark|rename|move|save|execute|shutdown|shut down|restart|reboot|run|start|close|kill|play|turn (?:on|off)|sudo|bash|rm|pip|npm)\b", cmd) or re.search(r"(?:khol[o]?|open karo|delete karo|chalao|खोलो|चलाओ)$", cmd):
        return Intent("unsupported")
    if re.search(r"\b(?:battery level|cpu temperature|disk space|running processes|my ip|my password)\b", cmd):
        return Intent("unsupported")
    if re.match(r"(?:explain|teach|define|write|describe|compare|why|how (?:do|does|to|can)|difference|समझाओ)\b", cmd) or re.search(r"\b(?:samjhao|example|program|decorators?|concept|code|difference|algorithm)\b", cmd):
        return Intent("education")
    for key, pattern in (("cpu", r"\b(?:cpu|processor)\b|सीपीयू"), ("ram", r"\b(?:ram|memory)\b|रैम"),
                         ("disk", r"\b(?:storage|disk)\b|स्टोरेज")):
        if re.search(pattern, cmd) and (re.fullmatch(pattern, cmd) or re.search(
                r"\b(?:my|usage|available|free|used|using|kitni|kitna|current|utilization|status|use ho)\b|कितनी|उपयोग", cmd)):
            return Intent("system", key)
    if re.search(r"\b(?:my|this|mere) (?:current )?(?:system|computer|laptop|files?|folders?|processes|battery|ip|os|gpu|network|screen|tasks?|temperature|linux)\b", cmd):
        return Intent("unsupported")
    return Intent("conversation")
