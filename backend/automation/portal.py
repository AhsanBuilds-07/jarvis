"""One-shot interactive XDG request. Invoked via the system Python with PyGObject."""
import os
from pathlib import Path
import secrets
import shutil
import signal
import sys
from urllib.parse import unquote, urlsplit

from gi.repository import Gio, GLib

BUS = "org.freedesktop.portal.Desktop"
IFACE = "org.freedesktop.portal.Request"


def screenshot(dest):
    loop = GLib.MainLoop()
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    token = "jarvis" + secrets.token_hex(12)
    sender = bus.get_unique_name()[1:].replace(".", "_")
    handle = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"
    response = []

    def done(connection, sender, path, iface, name, params):
        if path == handle:
            response.append(params.unpack())
            loop.quit()

    sub = bus.signal_subscribe(BUS, IFACE, "Response", None, None, Gio.DBusSignalFlags.NONE, done)
    options = {"interactive": GLib.Variant("b", True), "handle_token": GLib.Variant("s", token)}
    request = GLib.Variant("(sa{sv})", ("", options))
    handle, = bus.call_sync(BUS, "/org/freedesktop/portal/desktop", "org.freedesktop.portal.Screenshot",
                            "Screenshot", request, None, Gio.DBusCallFlags.NONE, 4000, None).unpack()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, loop.quit)
    GLib.timeout_add_seconds(60, loop.quit)
    loop.run()
    bus.signal_unsubscribe(sub)
    if not response:
        bus.call_sync(BUS, handle, IFACE, "Close", None, None, Gio.DBusCallFlags.NONE, 2000, None)
        return False
    code, data = response[0]
    if code != 0:
        return False
    uri = urlsplit(data["uri"])
    source = Path(unquote(uri.path))
    if uri.scheme != "file" or uri.netloc or not source.is_absolute() or not source.is_file() or source.is_symlink():
        return False
    with source.open("rb") as inp:
        if inp.read(8) != b"\x89PNG\r\n\x1a\n":
            return False
        inp.seek(0)
        with dest.open("xb") as out:
            shutil.copyfileobj(inp, out, 128 * 1024)
    return True


if __name__ == "__main__":
    os.umask(0o077)
    sys.exit(0 if screenshot(Path(sys.argv[1])) else 1)
