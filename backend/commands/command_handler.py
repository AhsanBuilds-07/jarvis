"""Trusted local answers and explicit task proposals for the browser."""
from dataclasses import dataclass
from datetime import datetime

from backend.ai.intent_router import Intent, route
from backend.system_metrics import metrics


@dataclass(frozen=True)
class CommandResult:
    response: str
    action: str | None = None
    task: str | None = None


class CommandHandler:
    def handle(self, raw: str, tasks: list[dict] | None = None) -> CommandResult:
        return self.execute(route(raw), tasks or [])

    def execute(self, intent: Intent, tasks: list[dict]) -> CommandResult:
        cmd = intent.command
        if cmd == "time":
            return CommandResult(f"The time is {datetime.now().astimezone().strftime('%H:%M:%S')}.")
        if cmd == "date":
            return CommandResult(datetime.now().astimezone().strftime("Today is %A, %d %B %Y."))
        if cmd in {"system", "cpu", "ram", "disk"}:
            stats = metrics()
            if cmd == "system":
                return CommandResult(f"CPU {stats['cpu']}%, memory {stats['ram']}%, disk {stats['disk']} used.")
            label = {"ram": "RAM", "cpu": "CPU", "disk": "Storage"}[cmd]
            free = f" {stats['available_mib']} MiB available." if cmd == "ram" else ""
            return CommandResult(f"{label} usage is {stats[cmd]} percent." + free)
        if cmd == "tasks":
            pending = [t["name"] for t in tasks if not t.get("done")]
            return CommandResult("Your pending tasks are: " + "; ".join(pending) if pending else "You have no pending tasks.")
        if cmd == "add_task":
            if not 1 <= len(intent.argument) <= 180:
                return CommandResult("Please give the task a name of 1 to 180 characters.")
            # Only the browser can confirm successful localStorage persistence.
            return CommandResult("Add task: " + intent.argument, "add_task", intent.argument)
        if cmd in {"stop_speaking", "cancel", "clear"}:
            return CommandResult("", cmd)
        if cmd == "hello":
            return CommandResult("Hello Ahsan. How can I help?")
        if cmd == "empty":
            return CommandResult("I did not hear a command.")
        if cmd == "help":
            return CommandResult("Try time, tasks, add task, battery status, open Firefox, volume kitna hai, start focus mode, or ask me to explain a concept. See Laptop controls for shortcuts.")
        return CommandResult("I can't perform or verify that action. I can check time, date, CPU, RAM, storage and your task list.")
