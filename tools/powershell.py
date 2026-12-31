import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

import stop_control


ALLOWED_COMMANDS = {
    "python",
    "pip",
    "pytest",
    "node",
    "npm",
    "npx",
    "git",
    "tsc",
    "ruff",
}


class PowerShell:

    def __init__(self, workspace):
        self.workspace = workspace

    TIMEOUT = 300

    def run(self, command, cwd=None):

        try:
            parts = shlex.split(command, posix=False)
        except ValueError as error:
            return f"Invalid command: {error}"

        if not parts:
            return "Empty command."

        # Remove the quotes around each argument, keeping Windows backslashes.
        parts = [
            p[1:-1] if len(p) > 1 and p[0] == p[-1] and p[0] in "\"'" else p
            for p in parts
        ]

        executable = parts[0].lower()

        if executable not in ALLOWED_COMMANDS:
            return f"Command not permitted: {executable}"

        if re.search(r"(\||&&|;|>|<|\$\(|`)", command):
            return "Command chaining and shell operators are disabled."

        # On Windows, npm, npx and tsc are .cmd files. They need the full path.
        program = shutil.which(executable)

        if not program and executable == "python":
            program = sys.executable

        if not program:
            return f"Command not installed: {executable}"

        # .cmd files go through cmd.exe, where these characters are unsafe.
        if program.lower().endswith((".cmd", ".bat")) and re.search(
            r"[&%^\r\n]", command
        ):
            return "The characters & % ^ are not allowed in this command."

        environment = dict(os.environ)
        environment.pop("NVIDIA_API_KEY", None)

        # A separate process group, so one Ctrl+C lets the command finish.
        options = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if os.name == "nt" else {"start_new_session": True}
        )

        process = subprocess.Popen(
            [program, *parts[1:]],
            cwd=cwd or self.workspace,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            **options
        )

        deadline = time.monotonic() + self.TIMEOUT

        try:
            while True:
                try:
                    stdout, stderr = process.communicate(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    if stop_control.STOP_FILE.exists():
                        stop_control.check()
                    if time.monotonic() > deadline:
                        self._kill(process)
                        return (
                            f"Command timed out after {self.TIMEOUT} seconds. "
                            "Do not start servers or watch modes."
                        )
        except BaseException:
            self._kill(process)
            raise

        return (
            f"Exit code: {process.returncode}\n"
            f"STDOUT:\n{stdout[-9000:]}\n"
            f"STDERR:\n{stderr[-9000:]}"
        )

    @staticmethod
    def _kill(process):
        """Stop the command and everything it started."""
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                capture_output=True
            )
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        process.wait()
