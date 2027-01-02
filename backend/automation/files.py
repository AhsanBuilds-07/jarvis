"""On-demand, bounded searches and reviewed changes within named home folders."""
from contextlib import contextmanager
from dataclasses import dataclass
import heapq
import itertools
import os
from pathlib import Path
import re
import stat
import time

from backend.config.settings import ROOT
from .common import Action, Unavailable, executable, open_default, run


def approved():
    home = Path.home()
    roots = {name.lower(): home / name for name in ("Desktop", "Downloads", "Documents", "Pictures")}
    for item in os.getenv("JARVIS_PROJECT_DIRS", "").split(os.pathsep):
        path = Path(item).expanduser()
        if (path.is_absolute() and path != home and path.is_relative_to(home)
                and all(not s.startswith(".") for s in path.relative_to(home).parts)
                and path.resolve() == path and path.is_dir()):
            roots.setdefault(path.name.casefold(), path)
    return roots


ROOTS = approved()
# Config, credentials, installers and the running assistant are never automation targets.
DOCUMENTS = {"txt", "md", "pdf", "csv", "odt", "docx", "xlsx", "pptx", "ods", "png",
             "jpg", "jpeg", "webp", "gif", "mp3", "mp4", "mkv", "wav", "webm", "ogg"}
GROUPS = {"Images": {"png", "jpeg", "jpg", "gif", "webp"},
          "Documents": {"pdf", "docx", "odt", "txt", "xlsx", "csv", "md", "pptx"},
          "Media": {"mp3", "mp4", "mkv", "wav", "webm", "ogg"}}
READ = {"open_path", "list", "find", "recent", "large"}
WRITE = {"folder", "text_file", "rename", "copy", "move", "trash", "organize"}


def valid_name(name):
    return (0 < len(name.encode()) <= 200 and not name.startswith((".", "-"))
            and not re.search(r'[/\\\x00-\x1f\x7f]', name)
            and name.casefold() not in {"node_modules", "models", "__pycache__", "dist", "build", "venv", "target", "credentials.json"}
            and Path(name).suffix.lower() not in {".key", ".pem", ".env", ".desktop", ".p12"})


def checked(path):
    if (path.is_relative_to(ROOT) or path.is_symlink() or path.resolve() != path
            or path.is_mount() and path != Path.home()):
        raise Unavailable("Protected path, mount or symbolic link. Choose a regular user folder.")
    return path


def resolve(value, default="desktop"):
    parts = value.split("/")
    if not all(valid_name(s) for s in parts) or len(parts) > 10 or (len(parts) > 1 and parts[0].casefold() not in ROOTS):
        raise Unavailable("Use a relative name in an approved folder, without hidden paths or traversal.")
    root = ROOTS.get(parts[0].casefold())
    if root is not None:
        parts = parts[1:]
    else:
        root = ROOTS[default]
    path = checked(root)
    if not path.is_dir():
        raise Unavailable(f"{root.name} is unavailable.")
    for part in parts:
        path = checked(path / part)
    return path


def fingerprint(path):
    checked(path)
    if not path.exists():
        return None
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
            or info.st_mode & 0o111 or path.suffix.lower()[1:] not in DOCUMENTS):
        raise Unavailable("Only user-owned, non-executable documents and media are eligible.")
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@contextmanager
def parent(path):
    """Pin the validated parent directory while creating or renaming entries."""
    checked(path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if Path(f"/proc/self/fd/{fd}").resolve() != path.parent:
            raise Unavailable("The folder changed. Please retry.")
        yield fd
    finally:
        os.close(fd)


@dataclass(frozen=True)
class Change:
    source: Path
    dest: Path | None
    original: tuple
    existing: tuple | None

    def preview(self):
        note = " (replace existing via Trash)" if self.existing else ""
        return f"{self.source} → {self.dest or 'Trash'}{note}"


def change(source, dest=None):
    original = fingerprint(source)
    if not original:
        raise Unavailable("Source file not found in the approved folder.")
    if dest:
        if (dest == source or dest.suffix.lower()[1:] not in DOCUMENTS
                or dest.suffix.lower() != source.suffix.lower()):
            raise Unavailable("Keep the original document extension and choose a different destination.")
        if dest.parent.exists() and dest.parent.stat().st_dev != original[0]:
            raise Unavailable("Cross-device moves are unsupported.")
    return Change(source, dest, original, fingerprint(dest) if dest else None)


def preview(action):
    if action.kind not in WRITE | {"open_path", "list"}:
        return ()
    if action.kind == "open_path" and action.value.casefold() == "jarvis":
        return ()
    path = resolve(action.value)
    if action.kind in {"text_file", "folder"}:
        if path in ROOTS.values() or path.exists() or not path.parent.is_dir():
            raise Unavailable("Choose a new name in an existing approved folder.")
        if action.kind == "text_file" and path.suffix.lower() != ".txt":
            raise Unavailable("New text files must end in .txt.")
    if action.kind == "organize":
        changes = []
        with os.scandir(path) as items:
            for item in itertools.islice(items, 300):
                if not item.is_file(follow_symlinks=False) or not valid_name(item.name):
                    continue
                source = Path(item.path)
                group = next((k for k,v in GROUPS.items() if source.suffix.lower()[1:] in v), None)
                if group and not checked(path / group / item.name).exists():
                    changes.append(change(source, path / group / item.name))
                if len(changes) == 15:
                    break
        if not changes:
            raise Unavailable("No eligible loose files found in this batch.")
        return tuple(changes)
    if action.kind == "trash":
        return (change(path),)
    if action.kind in {"rename", "move", "copy"}:
        if action.kind == "rename":
            if not valid_name(action.target):
                raise Unavailable("Rename accepts a single filename.")
            dest = path.with_name(action.target)
        else:
            dest = resolve(action.target)
            if dest.is_dir():
                dest = checked(dest / path.name)
            if not dest.parent.is_dir():
                raise Unavailable("Destination folder not found.")
        return (change(path, dest),)
    return ()


def trash(path):
    if not executable("gio"):
        raise Unavailable("Trash requires gio. The original was left in place.")
    run("gio", "trash", str(path), timeout=10)
    if path.exists():
        raise Unavailable("Could not verify Trash.")


def copy_document(item, src, dst, stop):
    """Stage an anonymous file. Cancellation and disk errors leave the old file intact."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(item.source.name, flags, dir_fd=src), "rb") as inp:
        info = os.fstat(inp.fileno())
        if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns) != item.original:
            raise Unavailable("The source changed after preview.")
        try:
            fd = os.open(".", os.O_TMPFILE | os.O_WRONLY, 0o600, dir_fd=dst)
        except OSError:
            raise Unavailable("This filesystem does not support safe temporary copies.") from None
        with os.fdopen(fd, "wb") as out:
            remaining = info.st_size
            while remaining and not stop.is_set():
                block = inp.read(min(remaining, 128 * 1024))
                if not block:
                    raise Unavailable("Source file changed during copy.")
                remaining -= out.write(block)
            out.flush()
            if stop.is_set() or change(item.source, item.dest) != item:
                raise Unavailable("Copy stopped or a file changed. No copy published.")
            if item.existing:
                trash(item.dest)
            # linkat publishes the completed file exclusively, without an overwrite.
            os.link(f"/proc/self/fd/{fd}", item.dest.name, dst_dir_fd=dst, follow_symlinks=True)


def apply(kind, item, stop):
    source, dest = item.source, item.dest
    if change(source, dest) != item:
        raise Unavailable("A file changed after preview. Request a fresh review.")
    if kind == "trash":
        trash(source)
        return
    if kind == "organize" and not dest.parent.exists():
        with parent(dest.parent) as directory:
            os.mkdir(dest.parent.name, 0o700, dir_fd=directory)
    with parent(source) as src, parent(dest) as dst:
        if kind == "copy":
            copy_document(item, src, dst, stop)
        else:
            # Linux RENAME_NOREPLACE rejects even a last-moment collision.
            import ctypes
            rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
            if not rename:
                raise Unavailable("Safe rename is unavailable on this system.")
            if item.existing:
                trash(dest)
            if rename(src, os.fsencode(source.name), dst, os.fsencode(dest.name), 1):
                raise Unavailable("Safe rename unavailable or the destination changed.")
    if not fingerprint(dest) or dest.stat().st_size != item.original[2] or (kind != "copy" and source.exists()):
        raise Unavailable("Could not verify the destination file.")


def scan(action, stop):
    start = time.monotonic()
    seen = itertools.count()
    roots = [resolve(action.target)] if action.target else list(dict.fromkeys(ROOTS.values()))
    query = action.value.casefold().removeprefix("*")
    def matches_name(name):
        if query.startswith("."):
            return name.casefold().endswith(query)
        return query in name.casefold()

    def visit(directory, depth):
        try:
            with os.scandir(checked(directory)) as entries:
                for entry in entries:
                    if stop.is_set() or time.monotonic() - start > 1.5 or next(seen) >= 4000:
                        return
                    if not valid_name(entry.name) or entry.is_symlink():
                        continue
                    path = Path(entry.path)
                    if entry.is_dir(follow_symlinks=False):
                        if depth < 4:
                            yield from visit(path, depth+1)
                    elif entry.is_file(follow_symlinks=False) and matches_name(entry.name):
                        info = entry.stat(follow_symlinks=False)
                        if action.kind != "large" or info.st_size >= 100 * 1024**2:
                            yield (info.st_size if action.kind == "large" else info.st_mtime, str(path))
        except (OSError, Unavailable):
            return
    stream = (pair for root in roots if root.is_dir() for pair in visit(root, 0))
    matches = heapq.nlargest(20, stream) if action.kind != "find" else list(itertools.islice(stream, 20))
    lines = [f"{key/1024**2:.1f} MiB  {name}" if action.kind == "large" else name for key, name in matches]
    return "Approved folders · bounded search\n" + ("\n".join(lines) or "No matches in the scanned files.")


def execute(action, changes, stop):
    kind = action.kind
    if kind in {"recent", "find", "large"}:
        return scan(action, stop)
    if kind == "open_path" and action.value.casefold() == "jarvis":
        open_default(ROOT)
        return "Requested the JARVIS project directory."
    path = resolve(action.value)
    if kind == "list":
        with os.scandir(path) as entries:
            names = [e.name for e in itertools.islice(entries, 150)
                     if valid_name(e.name) and not e.is_symlink()]
        return "\n".join(sorted(names)[:30]) or "No visible items in this batch."
    if kind == "open_path":
        if not path.is_dir() and not fingerprint(path):
            raise Unavailable("File or folder not found.")
        open_default(path)
        return f"Requested {path.name} in its default application."
    if kind in {"folder", "text_file"}:
        preview(action)
        with parent(path) as fd:
            if kind == "folder":
                os.mkdir(path.name, 0o700, dir_fd=fd)
            else:
                os.close(os.open(path.name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd))
        if not (path.is_dir() if kind == "folder" else fingerprint(path)) or path.is_symlink():
            raise Unavailable("Creation could not be verified.")
        return f"Created {path}."
    if not changes:
        raise Unavailable("A file preview is required.")
    count = 0
    for item in changes:
        if stop.is_set():
            break
        try:
            apply(kind, item, stop)
            count += 1
        except (OSError, Unavailable) as exc:
            detail = str(exc) if isinstance(exc, Unavailable) else "Check access and free space."
            raise Unavailable(f"{count} of {len(changes)} completed. {detail}") from None
    return f"{kind.capitalize()} completed for {count} file(s)."
