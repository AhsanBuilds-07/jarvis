"""Command routing shared by typed and voice interactions."""

import re
from dataclasses import dataclass
from datetime import datetime

from backend.system_metrics import metrics


@dataclass(frozen=True)
class CommandResult:
    response: str
    action: str | None = None
    task: str | None = None


class CommandHandler:
    def handle(self, raw: str, tasks: list[dict] | None = None) -> CommandResult:
        command = " ".join(raw.strip().split())
        normalized = command.casefold().rstrip("?.!")
        tasks = tasks or []
        pending = [task.get("name", "") for task in tasks if not task.get("done")]
        if not normalized:
            return CommandResult("I did not hear a command.")
        if re.search(r"\b(hello|hi|namaste)\b.*\bjarvis\b|^hey jarvis$", normalized):
            return CommandResult("Hello Ahsan. How can I help?")
        if normalized in {"help", "jarvis help"}:
            return CommandResult("Try time, date, system status, tasks, add task, or stop speaking.")
        if re.search(r"(stop|chup|band).*(speak|bol|jao)|stop speaking", normalized):
            return CommandResult("Okay, I stopped speaking.", action="stop_speaking")
        if "time" in normalized or "kitna time" in normalized:
            return CommandResult(f"The time is {datetime.now().astimezone().strftime('%H:%M:%S')}.")
        if "date" in normalized or "aaj ki date" in normalized:
            return CommandResult(datetime.now().astimezone().strftime("Today is %A, %d %B %Y."))
        if any(term in normalized for term in ("cpu", "processor")):
            return CommandResult(f"CPU usage is {metrics()['cpu']} percent.")
        if "ram" in normalized or "memory" in normalized:
            return CommandResult(f"RAM usage is {metrics()['ram']} percent.")
        if "storage" in normalized or "disk" in normalized:
            return CommandResult(f"Storage usage is {metrics()['disk']} percent.")
        if "pending" in normalized or normalized in {"tasks", "my tasks", "mere tasks"}:
            return CommandResult(
                "Your pending tasks are: " + "; ".join(pending) if pending else "You have no pending tasks."
            )
        add_match = re.search(r"(?:add task|task add karo|ek task add karo)\s*:?(.*)$", normalized)
        if add_match and add_match.group(1).strip():
            task = add_match.group(1).strip()
            return CommandResult(f"Task added. {task}", action="add_task", task=task)
        return CommandResult("I can handle time, date, system usage, tasks, and basic voice controls. Full AI answers arrive in Phase 5.")
