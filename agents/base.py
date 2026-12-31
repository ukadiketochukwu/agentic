import json

from openai import BadRequestError, OpenAI

import stop_control
from config import (
    API_KEY,
    BASE_URL,
    MODEL,
    MAX_RETRIES,
    MAX_CONTEXT_CHARS,
    MAX_TOOL_RESULT_CHARS
)

from tools.filesystem import FileSystem
from tools.powershell import PowerShell


class BaseAgent:

    def __init__(
        self,
        name,
        role,
        instructions,
        workspace,
        tools=None
    ):

        self.name = name
        self.role = role
        self.instructions = instructions
        self.workspace = workspace

        self.client = OpenAI(
            base_url=BASE_URL,
            api_key=API_KEY,
            max_retries=MAX_RETRIES,
            timeout=300
        )

        self.fs = FileSystem(workspace)
        self.terminal = PowerShell(workspace)

        self.allowed_tools = tools or [
            "list_files",
            "read_file",
            "write_file",
            "run_command"
        ]

        self.functions = {
            "list_files": self.fs.list_files,
            "read_file": self.fs.read_file,
            "write_file": self.fs.write_file,
            "run_command": self.terminal.run
        }

        self.schemas = [
            {
                "type": "function",
                "function": {
                    "name": "list_files",
                    "description": "List project files.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"}
                        }
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "read_file",
                    "description": "Read a project file.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "offset": {"type": "integer"}
                        },
                        "required": ["path"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "write_file",
                    "description": "Write a project file.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "content": {"type": "string"}
                        },
                        "required": ["path", "content"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "run_command",
                    "description": "Run an approved development command.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "command": {"type": "string"}
                        },
                        "required": ["command"]
                    }
                }
            }
        ]

    def run(self, task):

        messages = [
            {
                "role": "system",
                "content": (
                    f"You are {self.name}, acting as {self.role}.\n\n"
                    f"{self.instructions}\n\n"
                    f"Workspace: {self.workspace}\n\n"
                    "Read existing files before changing them. "
                    "Do not overwrite unrelated work. "
                    "Use your tools to perform the task. "
                    "Verify your work before reporting completion. "
                    "Never claim a test passed unless you actually ran it "
                    "and received a successful result. "
                    "Do not access files outside your workspace. "
                    "Finish with a concise handoff report."
                )
            },
            {
                "role": "user",
                "content": task
            }
        ]

        schemas = [
            schema
            for schema in self.schemas
            if schema["function"]["name"] in self.allowed_tools
        ]

        stop_control.install()

        budget = MAX_CONTEXT_CHARS
        written = set()
        last_calls = None
        repeats = 0
        step = 0

        # No step limit. The loop ends only when the agent finishes
        # its task or the user stops it.
        while True:

            stop_control.check()
            step += 1
            print(f"[{self.name}] step {step}", flush=True)

            messages = self._compact(messages, budget, written)

            response, budget = self._request(messages, schemas, budget, written)

            choice = response.choices[0]
            message = choice.message
            calls = message.tool_calls or []
            truncated = choice.finish_reason == "length"

            reply = {
                "role": "assistant",
                "content": message.content or ""
            }

            # A cut-off reply can hold half-written tool arguments,
            # so those calls are discarded, not run or sent back.
            if calls and not truncated:
                reply["tool_calls"] = [
                    call.model_dump()
                    for call in calls
                ]

            messages.append(reply)

            if truncated:
                messages.append({
                    "role": "user",
                    "content": (
                        "Your last reply was cut off and no tool call in it "
                        "was run. Continue in smaller pieces."
                    )
                })
                continue

            if not calls:
                if message.content:
                    return message.content

                messages.append({
                    "role": "user",
                    "content": (
                        "Your reply was empty. Continue the task, or give "
                        "your handoff report if it is complete."
                    )
                })
                stop_control.sleep(2)
                continue

            for call in calls:

                stop_control.check()
                result = self._execute(call, written)

                messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": result
                })

            # Without a step limit, point out when the agent is going in
            # circles. This only advises the model; it never stops it.
            current = [
                (call.function.name, call.function.arguments)
                for call in calls
            ]
            repeats = repeats + 1 if current == last_calls else 0
            last_calls = current

            if repeats >= 3:
                print(f"[{self.name}] warning: repeating the same action",
                      flush=True)
                messages.append({
                    "role": "user",
                    "content": (
                        "You have repeated the same tool call several times. "
                        "Try a different approach."
                    )
                })
                repeats = 0

    def _request(self, messages, schemas, budget, written):
        """Call the model, retrying for as long as the user allows."""

        delay = 2

        while True:

            stop_control.check()

            arguments = {
                "model": MODEL,
                "messages": messages,
                "max_tokens": 8192
            }

            if schemas:
                arguments["tools"] = schemas

            try:
                response = self.client.chat.completions.create(**arguments)

                if response.choices:
                    return response, budget

                error = "empty response from the API"

            except BadRequestError as exception:
                error = exception
                text = str(exception).lower()

                if "context" in text or "too long" in text:
                    budget = max(budget // 2, 20_000)
                    messages[:] = self._compact(messages, budget, written)

            except Exception as exception:
                error = exception

            print(f"[{self.name}] request failed: {error}. "
                  f"Retrying in {delay}s. Ctrl+C to stop.", flush=True)
            stop_control.sleep(delay)
            delay = min(delay * 2, 60)

    def _compact(self, messages, budget, written):
        """Drop the oldest steps once the history is too big."""

        def size(items):
            return sum(len(json.dumps(item, default=str)) for item in items)

        if size(messages) <= budget:
            return messages

        # Keep the system prompt and the task. Group the rest so a tool
        # result is never separated from the call that produced it.
        head = messages[:2]
        groups = []

        for message in messages[2:]:
            if message["role"] == "assistant":
                groups.append([message])
            elif groups:
                groups[-1].append(message)
            # Anything else here is an earlier compaction note.

        note = {
            "role": "user",
            "content": (
                "Earlier steps were removed to save space. Files you have "
                f"written so far: {sorted(written)}. Re-read files as needed "
                "and do not redo finished work."
            )
        }

        # Trim to 70% so that this does not happen on every step.
        while len(groups) > 1 and size(
            head + [note] + [m for g in groups for m in g]
        ) > budget * 0.7:
            groups.pop(0)

        return head + [note] + [m for g in groups for m in g]

    def _execute(self, call, written):

        name = call.function.name

        try:
            if name not in self.allowed_tools:
                raise PermissionError(f"Tool not allowed: {name}")

            arguments = json.loads(call.function.arguments or "{}")

            result = str(self.functions[name](**arguments))

            if name == "write_file":
                written.add(arguments.get("path"))

        except Exception as error:
            result = f"Tool error: {error}"

        if len(result) > MAX_TOOL_RESULT_CHARS:
            half = MAX_TOOL_RESULT_CHARS // 2
            result = (
                result[:half]
                + "\n... [middle of output removed] ...\n"
                + result[-half:]
            )

        return result
