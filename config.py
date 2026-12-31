import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent

load_dotenv(ROOT / ".env")

# Never write the key in source code. Put it in the .env file.
API_KEY = os.getenv("NVIDIA_API_KEY")

if not API_KEY:
    raise RuntimeError(
        "NVIDIA_API_KEY is not set. Add it to the .env file."
    )

BASE_URL = "https://integrate.api.nvidia.com/v1"

MODEL = os.getenv(
    "NVIDIA_MODEL",
    "nvidia/nemotron-3.5-super-vl-120b-a12b"
)

# There is deliberately no step limit. See stop_control.py.
MAX_RETRIES = 3

# Size limits that keep very long runs inside the model's context window.
MAX_CONTEXT_CHARS = 300_000
MAX_TOOL_RESULT_CHARS = 20_000

# Create this file to stop all agents.
STOP_FILE = ROOT / "STOP"

PROJECTS_DIR = ROOT / "projects"
MEMORY_DIR = ROOT / "memory"
LOGS_DIR = ROOT / "logs"

for directory in (
    PROJECTS_DIR,
    MEMORY_DIR,
    LOGS_DIR
):
    directory.mkdir(parents=True, exist_ok=True)
