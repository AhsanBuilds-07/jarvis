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
            return end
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


def same_user(client):
    """Check the connecting socket's Linux owner once, at the WebSocket handshake."""
    import os
    from pathlib import Path

    if not client or client[0] != "127.0.0.1":
        return False
    # Chrome can use an IPv4-mapped IPv6 socket even for an IPv4 listener.
    for table, address in (("tcp", "0100007F"), ("tcp6", "0000000000000000FFFF00000100007F")):
        try:
            with Path("/proc/net", table).open() as rows:
                local = f"{address}:{client[1]:04X}"
                remote = f"{address}:{8765:04X}"
                for line in rows:
                    fields = line.split()
                    if len(fields) > 7 and fields[1:4] == [local, remote, "01"]:
                        return int(fields[7]) == os.getuid()
        except (OSError, ValueError):
            continue
    return False
