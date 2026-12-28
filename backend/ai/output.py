"""Untrusted text only. Filter split reasoning tags before display, history and audio."""
import re


class VisibleText:
    def __init__(self):
        self.pending = ""
        self.depth = 0

    def feed(self, content: str) -> str:
        self.pending += content
        visible = []
        while self.pending:
            before, sep, after = self.pending.partition("<")
            if not self.depth:
                visible.append(before)
            self.pending = sep + after
            if not sep:
                break
            tag = re.match(r"<(/?)(?:think|thinking|analysis|reasoning)\s*>", self.pending, re.I)
            if tag:
                self.depth = max(0, self.depth + (-1 if tag[1] else 1))
                self.pending = self.pending[tag.end():]
            elif re.fullmatch(r"</?[a-zA-Z]*\s*", self.pending) and len(self.pending) < 24:
                break
            else:
                if not self.depth:
                    visible.append("<")
                self.pending = after
        return "".join(visible)


# A second line of defence for common hallucinated receipts and machine readings.
# Authoritative results are always local command events, never model text.
CLAIM = re.compile(
    r"\b(?:i(?:'ve| have)?|jarvis)\s+(?:(?:just|successfully|already)\s+)*(?:added|saved|created|"
    r"opened|deleted|ran|executed|installed|sent|checked|updated|restarted|scheduled|launched|removed)\b"
    r"|\b(?:task|file|command|email)\s+(?:(?:has been|was|successfully)\s+)*(?:added|executed|sent|deleted|saved|created)\b"
    r"|(?:cpu|ram|memory|storage|disk|battery|रैम).{0,55}\d+(?:\.\d+)?\s*(?:%|percent|gb|mb|प्रतिशत)"
    r"|(?:maine|मैंने).{0,60}(?:diya|liya|दिया|लिया)", re.I
)


class Answer:
    """Release sentence/line fragments so a false status claim can be refused before display."""
    def __init__(self):
        self.visible = VisibleText()
        self.buffer = ""

    def feed(self, text: str, done: bool):
        from .ollama_client import AIError

        self.buffer += self.visible.feed(text)
        while self.buffer:
            boundary = re.search(r"[.!?।](?=[ \t])|\n", self.buffer)
            if not boundary and not done and len(self.buffer) < 240:
                break
            end = boundary.end() if boundary else min(240, len(self.buffer))
            piece, self.buffer = self.buffer[:end], self.buffer[end:]
            if CLAIM.search(piece):
                raise AIError("I can't verify that. Use System status or My tasks for live information.")
            yield piece
