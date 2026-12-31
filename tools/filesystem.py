from pathlib import Path
import difflib


class FileSystem:

    def __init__(self, workspace):
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)

    def safe_path(self, path):
        target = (self.workspace / path).resolve()

        if not target.is_relative_to(self.workspace):
            raise PermissionError("Path outside workspace")

        return target

    def list_files(self, path="."):
        folder = self.safe_path(path)

        return sorted(
            str(item.relative_to(self.workspace))
            + ("/" if item.is_dir() else "")
            for item in folder.iterdir()
            if not item.name.startswith(".")
        )

    def read_file(self, path, offset=0):
        target = self.safe_path(path)

        if not target.is_file():
            raise FileNotFoundError(path)

        text = target.read_text(encoding="utf-8", errors="replace")
        end = offset + 18000
        part = text[offset:end]

        # Say when there is more, so a partial file is never rewritten
        # as if it were the whole one.
        if end < len(text):
            part += (
                f"\n\n[FILE CONTINUES: {len(text) - end} characters left. "
                f"Call read_file with offset={end} before changing this file.]"
            )

        return part

    def write_file(self, path, content):
        target = self.safe_path(path)

        target.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        old = ""

        if target.exists():
            old = target.read_text(
                encoding="utf-8",
                errors="replace"
            )

        diff = difflib.unified_diff(
            old.splitlines(),
            content.splitlines(),
            fromfile="before",
            tofile="after"
        )

        target.write_text(
            content,
            encoding="utf-8"
        )

        return "\n".join(diff) or "File created or unchanged."

    def delete_file(self, path):
        target = self.safe_path(path)

        if target.is_file():
            target.unlink()
            return "Deleted."

        raise FileNotFoundError(path)