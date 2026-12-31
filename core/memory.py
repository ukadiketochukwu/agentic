import json
import os
import re
from pathlib import Path
from datetime import datetime, timezone


class Memory:

    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def path(self, project):
        # Block names such as "../x" that would leave the memory folder.
        if not re.fullmatch(r"[\w\- .]+", project) or project.startswith("."):
            raise ValueError(f"Invalid project name: {project!r}")

        return self.directory / f"{project}.json"

    def load(self, project):

        file = self.path(project)

        if not file.exists():
            return {"history": [], "decisions": []}

        try:
            return json.loads(file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            # Keep the damaged file so the next save does not erase it.
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
            backup = file.with_name(f"{file.stem}.corrupt-{stamp}.json")
            file.replace(backup)
            print(f"Warning: damaged memory file moved to {backup}")
            return {"history": [], "decisions": []}

    def save(self, project, category, content):

        data = self.load(project)

        data.setdefault(category, []).append({
            "content": content,
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat()
        })

        # Write a temporary file first, so stopping mid-save is safe.
        file = self.path(project)
        temporary = file.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(temporary, file)

    def get_context(self, project, limit=12000):

        data = self.load(project)
        text = json.dumps(data, indent=2)

        # Drop the oldest entries, history first, and keep the JSON valid.
        while len(text) > limit:
            category = next(
                (k for k in ["history", *data] if data.get(k)), None
            )
            if category is None:
                break
            data[category].pop(0)
            text = json.dumps(data, indent=2)

        return text
