"""Only an explicit same-socket UI decision can release the pending operation."""
import asyncio
import secrets
import time

from .common import Unavailable


class Approval:
    def __init__(self, seconds=35):
        self.seconds = seconds
        self.pending = None

    async def ask(self, send, lines):
        token = secrets.token_urlsafe(24)
        end = time.monotonic() + self.seconds
        decision = asyncio.get_running_loop().create_future()
        self.pending = (token, end, decision)
        try:
            await send("confirmation_required", token=token, seconds=self.seconds, actions=lines)
            if not await asyncio.wait_for(decision, max(0, end-time.monotonic())):
                raise Unavailable("Cancelled. No steps were started.")
        except TimeoutError:
            raise Unavailable("Confirmation expired. No steps were started.") from None
        finally:
            self.pending = None

    def decide(self, token, approve):
        if not self.pending:
            return False
        expected, expires, decision = self.pending
        if (decision.done() or time.monotonic() >= expires or type(approve) is not bool
                or not secrets.compare_digest(token, expected)):
            return False
        decision.set_result(approve)
        return True
