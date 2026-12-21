"""Test configuration: use a temporary database and force deterministic fallback."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP_DIR = Path(tempfile.mkdtemp(prefix="smartcumaps-test-"))
os.environ["DATABASE_PATH"] = str(_TMP_DIR / "test.db")
os.environ["CAMPUS_AGENT_FORCE_FALLBACK"] = "1"
os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:1"
os.environ["OLLAMA_TIMEOUT"] = "2"
os.environ["OLLAMA_MODEL"] = "qwen2.5:3b"
