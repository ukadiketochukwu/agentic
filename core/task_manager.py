import json
import os
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone


class TaskManager:

    def __init__(self, path=None):
        # Pass a path to keep tasks after you stop the program.
        self.path = Path(path) if path else None
        self.tasks = {}

        if self.path and self.path.exists():
            self.tasks = json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self):

        if not self.path:
            return

        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(self.tasks, indent=2, default=str),
            encoding="utf-8"
        )
        os.replace(temporary, self.path)

    def create(self, agent, description):

        task_id = str(uuid4())

        self.tasks[task_id] = {
            "id": task_id,
            "agent": agent,
            "description": description,
            "status": "pending",
            "created": datetime.now(
                timezone.utc
            ).isoformat(),
            "result": None
        }

        self._save()

        return task_id

    def update(self, task_id, status, result=None):

        if task_id not in self.tasks:
            raise KeyError(task_id)

        self.tasks[task_id]["status"] = status
        self.tasks[task_id]["result"] = result
        self._save()

    def get(self, task_id):
        return self.tasks.get(task_id)

    def all(self):
        return list(self.tasks.values())