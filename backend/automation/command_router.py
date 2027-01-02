"""Deterministic desktop grammar. Keep user data separate from normalized keywords."""
import re

from . import applications, browser, files
from .common import Action, Unavailable

POWER = {
    "lock": r"lock(?: (?:my |the )?(?:laptop|screen|computer))?|laptop lock (?:karo|kar do)|स्क्रीन लॉक करो",
    "suspend": r"(?:suspend|sleep)(?: (?:my |the )?laptop)?|put (?:my |the )?laptop to sleep|laptop sleep (?:karo|kar do)",
    "reboot": r"(?:restart|reboot)(?: (?:my |the )?(?:laptop|computer|pc))?|laptop restart karo|लैपटॉप रीस्टार्ट करो",
    "poweroff": r"(?:shutdown|shut down|power off)(?: (?:my |the )?(?:laptop|computer|pc))?|laptop (?:shutdown|band) karo|लैपटॉप बंद करो",
}
MEDIA = {"Play": r"(?:play|resume)(?: music| playback| song)?|music (?:chalao|resume karo)|संगीत चलाओ",
         "Pause": r"pause(?: music| playback| song)?|music pause karo",
         "Next": r"next (?:song|track)|agla gana", "Previous": r"previous (?:song|track)|pichla gana",
         "Stop": r"stop (?:playback|music)|music band karo|संगीत बंद करो", "status": r"(?:what is|what's) (?:currently )?playing|now playing"}
REPORT = {
    "system": r"(?:show |check )?(?:my )?system (?:status|usage)",
    "apps": r"(?:which |what |show |list )?(?:apps|applications|programs) (?:are )?(?:currently )?running|(?:show |list )?running (?:apps|applications|programs)",
    "top_ram": r"(?:which (?:application|app) is (?:consuming|using) the most (?:memory|ram)|top (?:memory|ram)(?: consuming apps)?|sabse zyada (?:ram|memory) kaun use kar raha hai)",
    "top_cpu": r"which (?:application|app) is (?:consuming|using) the most cpu|top cpu(?: consuming apps)?",
    "memory": r"(?:how much )?(?:free |available )?(?:ram|memory)(?: is (?:being used|available|free))?|show available memory",
    "storage": r"(?:how much |show )?(?:free|available) (?:storage|disk space)(?: do i have)?|(?:how much )?(?:storage|disk space) is available|disk space",
    "battery": r"(?:how much |check |show |mere laptop ki |my |what is my )?battery(?: percentage| level| status| is remaining| kitni hai)?|is my laptop charging|charging status|बैटरी कितनी है",
    "temperature": r"(?:check |show |what is my )?cpu temp(?:erature)?",
    "uptime": r"(?:show |system )?uptime|how long has my laptop been running",
    "wifi": r"which wi-?fi am i connected to|(?:show |current |my )?wi-?fi(?: name| status)?",
    "network": r"(?:check |show )?(?:local )?(?:network|internet)(?: availability| information| connectivity| status)?|am i connected to the internet|is my internet working|internet chal raha hai kya|इंटरनेट चल रहा है क्या|my ip",
    "slow": r"(?:mera )?laptop slow kyu (?:ho raha )?hai|why is my laptop (?:so )?slow",
    "jarvis": r"(?:show )?(?:jarvis )?(?:resource consumption|resource usage|backend memory)",
}
MODES = ("study", "coding", "development", "focus", "eco", "normal")
PREFIX = re.compile(r"^(?:(?:(?:hey|hello|hi|namaste) )?(?:jarvis|जार्विस)[ ,:]+|(?:please|can you|could you|would you|zara|ज़रा|कृपया) +)+", re.I)
JOIN = re.compile(r"\s+(?:and then|and|then|aur|और)\s+", re.I)
OPEN = r"(?:open|launch|start)\s+(.+)|(.+?)\s+(?:kholo|khol do|open karo|open kar do|chalu karo|खोलो|खोल दो|चालू करो)"
MAX_ACTIONS = 5


def open_item(label):
    label = re.sub(r"^(?:my|the)\s+", "", label.strip(), flags=re.I)
    key = re.sub(r"\s+", " ", label.casefold())
    if key in applications.ALIASES:
        return Action("open_app", applications.ALIASES[key])
    site = browser.ALIASES.get(key, key)
    if site in browser.BOOKMARKS:
        return Action("bookmark", site)
    if key in {"jarvis", "jarvis project", "jarvis folder"}:
        return Action("open_path", "Jarvis")
    if key in {"latest screenshot", "last screenshot"}:
        return Action("latest")
    path = re.sub(r"^(?:folder|file|directory) ", "", label, flags=re.I)
    path = re.sub(r" (?:folder|directory)$", "", path, flags=re.I)
    if path.casefold().split("/")[0] in files.ROOTS or "." in path or path != label:
        return Action("open_path", path)
    raise Unavailable("Choose an installed app in the launcher, an approved folder or a saved bookmark.")


def file_request(raw):
    match = re.fullmatch(r"(?:create|make)(?: a)? (folder|directory|(?:text )?file)(?: (?:named|called))? (.+?)(?: (?:on|in) (?:my )?([^/]+))?", raw, re.I)
    if match:
        kind, name, folder = match.groups()
        kind = "text_file" if "file" in kind.lower() else "folder"
        if kind == "text_file" and "." not in name:
            name += ".txt"
        if folder and folder.casefold() not in files.ROOTS:
            raise Unavailable("Choose an approved location.")
        return Action(kind, f"{folder or 'Desktop'}/{name}")
    match = re.fullmatch(r"(\S+) (?:pe|par|पर) (.+?) (?:naam ka |नाम का )?(?:folder banao|फोल्डर बनाओ)", raw, re.I)
    if match:
        return Action("folder", f"{match[1]}/{match[2]}")
    match = re.fullmatch(r"(copy|rename|move) (?:file )?(.+?) to (.+)", raw, re.I)
    if match:
        if match[1].lower() == "move" and match[3].lower() == "trash":
            return Action("trash", match[2])
        return Action(match[1].lower(), match[2], match[3])
    match = re.fullmatch(r"(?:trash|delete|remove) (?:file )?(.+)", raw, re.I)
    if match:
        return Action("trash", match[1])
    match = re.fullmatch(r"(organize|list|show contents of)(?: files in| contents of)? (?:my )?(.+?)(?: folder)?", raw, re.I)
    if match and match[2].casefold().split("/")[0] in files.ROOTS:
        return Action("organize" if match[1].lower() == "organize" else "list", match[2])
    match = re.fullmatch(r"(?:show|find|list)(?: my)? (recent|large) files(?: on my laptop| in (.+))?", raw, re.I)
    if match:
        return Action(match[1].lower(), "", match[2] or "")
    match = re.fullmatch(r"(?:show|list|find) (?:all )?([a-z0-9]{1,8}) files(?: in (.+))?", raw, re.I)
    if match:
        return Action("find", "." + match[1], match[2] or "")
    match = re.fullmatch(r"find (?:my |files? (?:named )?)?(.+?)(?: in (.+))?", raw, re.I)
    if match:
        name = re.sub(r" (pdf|txt|png|jpg|docx|csv)$", r".\1", match[1], flags=re.I)
        return Action("find", name, match[2] or "")


def single(raw):
    cmd = " ".join(raw.casefold().split())
    if cmd in {"cancel shutdown", "cancel restart", "cancel suspend"}:
        return Action("cancel_power")
    if cmd in {"unload model", "unload ai", "release model"}:
        return Action("unload")
    if cmd in {"end mode", "stop mode", "end focus mode", "stop focus mode", "cancel mode"}:
        return Action("end_mode")
    if cmd in {"open my jarvis development environment", "open my development environment"}:
        return Action("mode", "development")
    match = re.fullmatch(r"(?:start |enable |return to |switch to )?(study|coding|development|focus|eco|normal) mode(?: chalu karo| start karo| on karo)?", cmd)
    if match:
        return Action("mode", match[1])
    if cmd in {"इको मोड चालू करो", "नॉर्मल मोड चालू करो"}:
        return Action("mode", "eco" if cmd.startswith("इको") else "normal")
    if cmd in {"take a screenshot", "take screenshot", "screenshot", "capture my screen", "screenshot le lo", "स्क्रीनशॉट लो"}:
        return Action("screenshot")
    if re.fullmatch(r"(?:switch to |enable )?(dark|light) mode", cmd):
        return Action("theme", "dark" if "dark" in cmd else "light")
    for category, patterns in (("power", POWER), ("media", MEDIA), ("report", REPORT)):
        # "Batao" is a request for information. Never strip it for a change.
        phrase = cmd.removeprefix("batao ").removesuffix(" batao") if category == "report" else cmd
        for value, pattern in patterns.items():
            if re.fullmatch(pattern, phrase):
                return Action(category, value)
    if cmd in {"aaj ke pending tasks dikhao", "आज के टास्क दिखाओ", "show my pending tasks"}:
        return Action("tasks")
    level = cmd.replace("वॉल्यूम", "volume").replace("ब्राइटनेस", "brightness")
    match = re.fullmatch(r"(?:set |change )?(volume|brightness)(?: to)? ([-+]?\d+)(?: ?(?:%|percent|प्रतिशत))?(?: kar do| karo| कर दो)?", level)
    if match:
        return Action(match[1], match[2])
    for name in ("volume", "brightness"):
        for option, pattern in (
            ("get", rf"(?:what is (?:my )?|show |check )?(?:current )?{name}(?: level| kitna hai| kitni hai| batao| कितना है)?"),
            ("up", rf"increase {name}|{name} (?:thoda )?(?:up|badha do|badhao|badha kar do|बढ़ाओ)"),
            ("down", rf"decrease {name}|{name} (?:thoda )?(?:down|kam karo|kam kar do|कम करो)"),
        ):
            if re.fullmatch(pattern, level):
                return Action(name, option)
    if re.match(r"^(?:change |set )?(?:volume|brightness) (?:to |[-+.0-9])", level):
        raise Unavailable("Use a whole percentage from 0 to 100, or 10 to 100 for brightness.")
    if cmd in {"mute volume", "unmute volume", "mute audio", "unmute audio"}:
        return Action("volume", cmd.split()[0])
    match = re.fullmatch(r"search (?:for )?(.+?)(?: on (google|youtube))?", raw, re.I)
    if match:
        return Action("search", match[1], (match[2] or "google").lower())
    match = re.fullmatch(r"(youtube|google) (?:pe|par) (.+?) search (?:karo|kar do)", raw, re.I)
    if match:
        return Action("search", match[2], match[1].lower())
    match = re.fullmatch(r"(.+?) (youtube|google) (?:pe|par) search (?:karo|kar do)", raw, re.I)
    if match:
        return Action("search", match[1], match[2].lower())
    match = re.fullmatch(r"close (.+)|(.+?) (?:band karo|बंद करो)", cmd)
    if match:
        app = applications.ALIASES.get(match[1] or match[2])
        if app:
            return Action("close_app", app)
        raise Unavailable("Choose a registered application to close.")
    match = re.fullmatch(OPEN, raw, re.I)
    if match:
        return open_item(match[1] or match[2])
    return file_request(raw)


def parse(text):
    """A blank plan delegates to the existing Phase 1–5 router. No AI interpretation."""
    raw = PREFIX.sub("", text.strip().rstrip("?.!।")).strip()
    if not raw or len(raw) > 1000 or "\n" in raw:
        return ()
    if raw.casefold() in {"bolna band karo", "band karo", "चुप हो जाओ"}:
        return ()
    if re.match(r"^(?:add (?:a )?task|ek task|task add|टास्क जोड़ो|explain|why does|how (?:do|to|can)|write|describe|teach|what is the difference)\b", raw, re.I):
        return ()
    # Never reinterpret structured data or embedded instructions as desktop input.
    if raw.startswith(("{", "[", "<", chr(96), '"', "'")):
        return ()
    # Queries and names can contain 'and'. Split those only before a clear new verb.
    if (re.match(r"^(?:search|find|create|make|copy|rename|move|delete|trash|(?:google|youtube) (?:pe|par))\b", raw, re.I)
            or re.match(r"^open (?:file (?!manager\b)|folder |[^/ ]+/)", raw, re.I)):
        parts = re.split(r"\s+(?:and then|and|then|aur)\s+(?=(?:open|launch|set|create) )", raw, flags=re.I)
    elif re.fullmatch(r"(?:open|launch) (?:google|youtube) and search .+", raw, re.I):
        parts = JOIN.split(raw, maxsplit=1)
    else:
        parts = JOIN.split(raw)
    if len(parts) > MAX_ACTIONS:
        if re.match(r"^(?:open|launch|create|set|start|search|move|copy|close)\b", raw, re.I):
            raise Unavailable("Limit requests to five actions.")
        return ()
    plan = []
    for part in parts:
        part = PREFIX.sub("", part.strip())
        last = plan[-1] if plan else None
        if last and last.kind == "folder" and part.casefold() == "open it":
            item = Action("open_path", last.value)
        else:
            item = single(part)
        if not item and not plan:
            if re.match(r"^(?:set (?:volume|brightness)|organize|rename|move|copy|delete|trash|shutdown|suspend|reboot|lock|(?:start|enable) .+ mode)\b", part, re.I):
                raise Unavailable("Unsupported desktop command. Try Laptop controls for available actions.")
            return ()
        if not item and last.kind == "open_app":
            item = open_item(part)
        if not item:
            raise Unavailable("I couldn't validate the entire sequence. Nothing started.")
        if item.kind == "search" and last and last.kind == "bookmark" and last.value in {"google","youtube"}:
            item = Action("search", item.value, plan.pop().value)
        if item not in plan:
            plan.append(item)
    return tuple(plan)
