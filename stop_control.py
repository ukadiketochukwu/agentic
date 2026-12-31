"""Lets the user, and only the user, stop a run.

Two ways to stop:
  * Press Ctrl+C once to stop after the current step.
    Press it twice to stop immediately.
  * Create a file called STOP next to config.py.
"""
import signal
import threading
import time

from config import STOP_FILE


class StoppedByUser(KeyboardInterrupt):
    """Not an Exception subclass, so `except Exception` cannot swallow it."""


_requested = threading.Event()


def _on_ctrl_c(signum, frame):
    if _requested.is_set():
        raise StoppedByUser("Stopped immediately by user.")
    _requested.set()
    print("\nStop requested. Finishing the current step. "
          "Press Ctrl+C again to stop now.", flush=True)


def install():
    # Signal handlers can only be set from the main thread.
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, _on_ctrl_c)


def check():
    if _requested.is_set():
        raise StoppedByUser("Stopped by user (Ctrl+C).")
    if STOP_FILE.exists():
        raise StoppedByUser(
            f"Stopped by user. Delete {STOP_FILE} before the next run."
        )


def sleep(seconds):
    """Wait, but react to a stop request within half a second."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        check()
        time.sleep(min(0.5, max(0, end - time.monotonic())))
    check()
