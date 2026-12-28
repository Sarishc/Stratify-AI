"""Uploaded PDFs, opened in a separate process that can be stopped. See pdf_helper.py."""
import atexit
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

from PIL import Image

from app.core.config import get_settings
from app.core.logging import log
from app.extraction.types import UnreadableDocument

WORDS_SECONDS, PICTURE_SECONDS = 120, 20  # measured: 50 pages of 4,800 characters take 33 s
MEMORY_MB = 2000                          # address space, of which about half is ever used
CORRUPT = UnreadableDocument("corrupt_file", "This file is damaged or incomplete and could not be opened.")

_turn = threading.Lock()  # one question at a time
_helper: subprocess.Popen | None = None
_owner = 0


def _running() -> subprocess.Popen:
    global _helper, _owner
    if _helper is None or _helper.poll() is not None or _owner != os.getpid():  # after a fork the parent's helper is not ours
        keep = {k: os.environ[k] for k in ("PATH", "LANG", "LD_LIBRARY_PATH") if k in os.environ}  # no keys, no passwords
        _helper = subprocess.Popen([sys.executable, "-I", str(Path(__file__).with_name("pdf_helper.py")), str(MEMORY_MB)],  # noqa: S603 - fixed command
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=keep, cwd="/", start_new_session=True)
        _owner = os.getpid()
    return _helper


def _stop() -> None:
    if _helper is not None and _owner == os.getpid():
        _helper.kill()
        _helper.wait()


atexit.register(_stop)


def _ask(data: bytes, seconds: int, **ask) -> tuple[dict, bytes]:
    if not _turn.acquire(timeout=seconds):
        raise UnreadableDocument("busy", "Other pages are being drawn. Try again in a moment.")
    late = threading.Event()
    try:
        helper = _running()

        def stop() -> None:
            late.set()
            helper.kill()
        timer = threading.Timer(seconds, stop)
        timer.start()
        try:
            helper.stdin.write(json.dumps(ask | {"max_pages": get_settings().max_pages, "size": len(data)}).encode() + b"\n")
            helper.stdin.write(data)
            helper.stdin.flush()
            line = helper.stdout.readline()
            head = json.loads(line) if line else None
            body = helper.stdout.read(head["size"]) if head else b""
            if head is not None and len(body) != head["size"]:
                head = None
        except (OSError, ValueError):
            head, body = None, b""
        finally:
            timer.cancel()
        if head is None or late.is_set():  # it was stopped, or the file crashed it
            helper.kill()
            helper.wait()
            log.warning("pdf_helper_stopped", late=late.is_set(), do=ask["do"])
            if late.is_set():
                raise UnreadableDocument("too_complex", "This PDF took too long to open. Print it to a new PDF, or upload a scan of it.")
            raise CORRUPT
    finally:
        _turn.release()
    if "refused" in head:
        raise UnreadableDocument(*head["refused"])
    if "failed" in head:
        raise CORRUPT
    return head, body


def words(data: bytes) -> list[tuple[float, float, list | None]]:
    """For every page its width, height and words; None in place of the words where the page is a picture."""
    return json.loads(_ask(data, WORDS_SECONDS, do="words")[1])


def picture(data: bytes, index: int, dpi: int) -> Image.Image | None:
    head, body = _ask(data, PICTURE_SECONDS, do="picture", index=index, dpi=dpi)
    return None if "missing" in head else Image.frombytes("RGB", (head["width"], head["height"]), body)


def attachment(data: bytes, names: tuple[str, ...]) -> bytes:
    return _ask(data, PICTURE_SECONDS, do="attachment", names=list(names))[1]
