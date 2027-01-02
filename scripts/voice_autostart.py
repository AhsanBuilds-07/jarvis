"""Explicit user-level XDG login option. Does not grant microphone permission."""
import argparse
import os
from pathlib import Path


def configure(path, launcher, remove):
    if any(ch in str(launcher) for ch in '"$\x60\\%\n\r'):
        raise ValueError("Choose an installation path without desktop entry special characters.")
    entry = ('[Desktop Entry]\nType=Application\nName=JARVIS (Eco)\n'
             f'Exec="{launcher}" --eco\nTerminal=false\nX-GNOME-Autostart-enabled=true\n')
    if path.is_symlink() or path.exists() and path.read_text() != entry:
        raise ValueError("A different autostart entry already exists. Nothing changed.")
    if remove:
        path.unlink(missing_ok=True)
    elif not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x") as handle:
            handle.write(entry)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("choice", choices=["enable", "disable"])
    args = parser.parse_args()
    config = Path(os.getenv("XDG_CONFIG_HOME") or Path.home()/".config")
    configure(config/"autostart"/"jarvis-eco.desktop", Path(__file__).resolve().parents[1]/"start.sh",
              args.choice == "disable")
    print("Login startup", args.choice + "d. Microphone permission unchanged.")
