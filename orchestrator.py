import json
import re
from pathlib import Path

import stop_control
from agent_factory import AgentFactory
from config import LOGS_DIR

from core.memory import Memory
from core.task_manager import TaskManager
from core.quality_gates import QualityGates
from core.workflow_engine import WorkflowEngine
from tools.powershell import PowerShell


class Orchestrator:

    def __init__(self, project_name, workspace, memory_dir):

        self.project_name = project_name
        self.workspace = Path(workspace)

        self.workspace.mkdir(
            parents=True,
            exist_ok=True
        )

        self.factory = AgentFactory(self.workspace)

        self.memory = Memory(memory_dir)
        self.tasks = TaskManager(
            LOGS_DIR / f"{project_name}_tasks.json"
        )
        self.quality = QualityGates()
        self.workflow = WorkflowEngine()

        self.reports = {}

    def execute_agent(self, name, task):

        stop_control.check()

        print(f"\n{'=' * 60}")
        print(f"AGENT: {name.upper()}")
        print(f"{'=' * 60}")

        task_id = self.tasks.create(name, task)

        try:

            agent = self.factory.create(name)

            context = self.memory.get_context(
                self.project_name
            )

            full_task = (
                f"PROJECT: {self.project_name}\n\n"
                f"PROJECT MEMORY:\n{context}\n\n"
                f"TASK:\n{task}"
            )

            result = agent.run(full_task)

            self.tasks.update(
                task_id,
                "completed",
                result
            )

            self.memory.save(
                self.project_name,
                "history",
                {
                    "agent": name,
                    "task": task[:500],
                    "result": result[-3000:]
                }
            )

            self.reports[name] = result

            print(result)

            return result

        except stop_control.StoppedByUser:

            self.tasks.update(task_id, "stopped")
            raise

        except Exception as error:

            self.tasks.update(
                task_id,
                "failed",
                str(error)
            )

            raise

    def run_development(self, idea):

        stop_control.install()

        print("\nSTARTING AUTONOMOUS DEVELOPMENT")

        stages = [
            (
                "product",
                "Create the product specification."
            ),
            (
                "architect",
                "Create the technical architecture."
            ),
            (
                "design",
                "Create the UI/UX specification."
            ),
            (
                "database",
                "Design and implement the database layer."
            ),
            (
                "frontend",
                "Implement the frontend."
            ),
            (
                "backend",
                "Implement the backend."
            ),
            (
                "mobile",
                "Implement the mobile application if required."
            ),
            (
                "integration",
                "Connect the parts and check that they work together."
            )
        ]

        for name, task in stages:

            self.execute_agent(
                name,
                f"PROJECT IDEA: {idea}\n\n{task}"
            )

            self.workflow.complete(name)

        self.verification_loop()

        for name in ("qa", "security", "reviewer"):
            self.workflow.complete(name)

        self.execute_agent(
            "devops",
            """
            Prepare the completed application for deployment.

            Verify the production build and document
            the deployment procedure.

            Do not publish to production.
            """
        )

        self.workflow.complete("devops")

        print("\nPROJECT DEVELOPMENT FINISHED.")

        return {
            "project": self.project_name,
            "workflow": self.workflow.status(),
            "tasks": self.tasks.all(),
            "reports": self.reports
        }

    def verification_loop(self):

        attempt = 0

        # No round limit: repeat until every gate passes or you stop it.
        while True:

            attempt += 1

            print(
                f"\nVERIFICATION ROUND {attempt}"
            )

            qa = self.execute_agent(
                "qa",
                """
                Independently test the application.

                Run appropriate checks.

                Report all failures with evidence.

                End with exactly one line:
                VERDICT: PASS
                or
                VERDICT: FAIL
                """
            )

            security = self.execute_agent(
                "security",
                """
                Perform an independent defensive security review.

                Report confirmed problems.

                End with exactly one line:
                VERDICT: PASS
                or
                VERDICT: FAIL
                """
            )

            review = self.execute_agent(
                "reviewer",
                """
                Independently review the application.

                Identify important code quality and
                architectural problems.

                End with exactly one line:
                VERDICT: PASS
                or
                VERDICT: FAIL
                """
            )

            results = {
                "tests": self.verdict(qa),
                "security": self.verdict(security),
                "review": self.verdict(review)
            }

            # Build is checked independently.
            # The actual build result is obtained from the
            # development commands, not from an agent claim.
            build_result, build_output = self.run_build_check()

            results["build"] = build_result

            # All four gates must pass.
            required = {
                "build",
                "tests",
                "security",
                "review"
            }

            missing = required - set(results)

            failed = [
                name
                for name, status in results.items()
                if status != "passed"
            ]

            if not missing and not failed:

                print("\nALL QUALITY GATES PASSED.")
                return True

            findings = (
                f"Verification attempt {attempt}\n\n"
                f"QA:\n{qa}\n\n"
                f"SECURITY:\n{security}\n\n"
                f"CODE REVIEW:\n{review}\n\n"
                f"FAILED CHECKS: {failed}\n\n"
                f"BUILD: {build_result}\n{build_output[-6000:]}"
            )

            print(f"\nCORRECTIONS REQUIRED. Failed: {failed}. "
                  "Press Ctrl+C to stop.")

            for name in ("frontend", "backend", "database", "mobile",
                         "integration"):

                self.execute_agent(
                    name,
                    f"""
                    Correct the problems relevant to your
                    area of responsibility.

                    Do not blindly rewrite working code.

                    Review the findings:

                    {findings}

                    Run relevant checks after your changes.
                    """
                )

    @staticmethod
    def verdict(report):

        # Accept formatting such as **VERDICT: PASS** or a trailing period.
        for line in reversed(report.strip().splitlines()):

            match = re.fullmatch(
                r"\W*VERDICT\W+(PASS|FAIL)\W*", line.strip(), re.IGNORECASE
            )

            if match:
                passed = match.group(1).upper() == "PASS"
                return "passed" if passed else "failed"

        return "failed"

    def run_build_check(self):
        """Return ("passed" or "failed", output) from real commands."""

        skip = {"node_modules", ".git", ".venv", "venv", "dist", "build"}

        def find(pattern):
            return [
                p for p in self.workspace.rglob(pattern)
                if not skip & set(p.relative_to(self.workspace).parts[:-1])
            ]

        terminal = PowerShell(self.workspace)
        outputs = []
        checked = False
        passed = True

        for package in find("package.json"):
            try:
                scripts = json.loads(
                    package.read_text(encoding="utf-8")
                ).get("scripts", {})
            except (ValueError, AttributeError):
                outputs.append(f"{package}: invalid JSON")
                passed = False
                continue

            if "build" in scripts:
                checked = True
                output = terminal.run("npm run build", cwd=package.parent)
                outputs.append(f"{package.parent}:\n{output}")
                passed = passed and output.startswith("Exit code: 0")

        # Check Python syntax, ignoring third-party folders.
        for source in find("*.py"):
            checked = True
            try:
                compile(source.read_bytes(), str(source), "exec")
            except (SyntaxError, ValueError) as error:
                outputs.append(f"{source}: {error}")
                passed = False

        if not checked:
            return "failed", (
                "Nothing to build. Add a package.json with a \"build\" "
                "script, or Python source files."
            )

        return ("passed" if passed else "failed"), "\n".join(outputs)
