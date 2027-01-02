"""Visible Linux microphone control. Only the parent server owns the audio stream."""
import json
import os
import sys

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk


def emit(event, **fields):
    print(json.dumps(dict(event=event, **fields)), flush=True)


def main():
    window = Gtk.Window(title="JARVIS · Microphone")
    window.set_keep_above(True)
    window.set_resizable(False)
    window.set_border_width(8)
    window.set_accept_focus(False)
    box = Gtk.Box(spacing=7)
    window.add(box)
    label = Gtk.Label(label="Starting · Mic off")
    box.add(label)
    for title, action in (("Stop", "stop"), ("Mic off", "disable"), ("Dashboard", "dashboard")):
        button = Gtk.Button(label=title)
        button.connect("clicked", lambda _, a=action: emit(a))
        box.add(button)

    def closed(*_):
        emit("disable")
        Gtk.main_quit()
        return True

    window.connect("delete-event", closed)
    window.show_all()
    review = None
    pending = b""

    def update(fd, event):
        nonlocal pending, review
        chunk = os.read(fd, 16384)
        if not chunk or event & GLib.IO_HUP:
            Gtk.main_quit()
            return False
        pending += chunk
        while b"\n" in pending:
            line, pending = pending.split(b"\n", 1)
            msg = json.loads(line)
            label.set_text(msg["label"])
            if review:
                review.destroy()
                review = None
            if "token" in msg:
                review = Gtk.MessageDialog(transient_for=window, modal=False, text="Review JARVIS voice request")
                review.format_secondary_text("\n".join(msg["actions"]) + "\n\nExpires in 35 seconds.")
                review.add_button("Cancel", Gtk.ResponseType.CANCEL)
                review.add_button("Confirm action", Gtk.ResponseType.OK)
                review.set_default_response(Gtk.ResponseType.CANCEL)

                def respond(dialog, answer, token=msg["token"]):
                    nonlocal review
                    emit("decision", token=token, approve=answer == Gtk.ResponseType.OK)
                    dialog.destroy()
                    review = None

                review.connect("response", respond)
                review.show_all()
        return True

    # A lock signal suspends capture immediately. Periodic checks catch a missed
    # signal, a lost bus, or an indicator that has stopped responding.
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    endpoints = [("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver"),
                 ("org.freedesktop.ScreenSaver", "/ScreenSaver")]

    def check(*_):
        for service, path in endpoints:
            try:
                active, = bus.call_sync(service, path, service, "GetActive", None, None,
                                        Gio.DBusCallFlags.NO_AUTO_START, 750, None).unpack()
                emit("locked" if active else "ready")
                return True
            except GLib.Error:
                pass
        emit("unsupported")
        return True

    for service, path in endpoints:
        bus.signal_subscribe(service, service, "ActiveChanged", path, None,
                             Gio.DBusSignalFlags.NONE, lambda *_: check())
    GLib.io_add_watch(sys.stdin.fileno(), GLib.IO_IN | GLib.IO_HUP, update)
    GLib.timeout_add_seconds(2, check)
    GLib.idle_add(lambda: check() and False)
    Gtk.main()


if __name__ == "__main__":
    main()
