"""Runs a stage's tests or script in an isolated temp copy of the workspace."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from core.evaluators.base import BaseEvaluator, EvaluationResult
from core.schemas.campaign import StageSpec


class CodeRunnerEvaluator(BaseEvaluator):
    def evaluate(
        self,
        stage_dir: Path,
        spec: StageSpec,
        workspace_dir: Path | None = None,
        submission_text: str | None = None,
    ) -> EvaluationResult:
        stage_dir = Path(stage_dir)
        workspace = Path(workspace_dir) if workspace_dir else stage_dir / "starter"
        entrypoint = spec.evaluator.entrypoint
        if not entrypoint:
            return EvaluationResult(
                passed=False,
                score=0.0,
                feedback="No evaluator entrypoint configured for this stage.",
            )

        with tempfile.TemporaryDirectory(prefix="levelup_run_") as tmp:
            temp_dir = Path(tmp)
            if workspace.is_dir():
                shutil.copytree(workspace, temp_dir, dirs_exist_ok=True)
            tests_dir = stage_dir / "tests"
            if tests_dir.is_dir():
                shutil.copytree(tests_dir, temp_dir / "tests", dirs_exist_ok=True)

            command = self._build_command(entrypoint, spec)
            env = dict(os.environ)
            env["PYTHONPATH"] = str(temp_dir)
            env["LEVEL_UP_WORKSPACE"] = str(temp_dir)

            try:
                proc = subprocess.run(
                    command,
                    cwd=temp_dir,
                    capture_output=True,
                    text=True,
                    timeout=spec.evaluator.timeout_seconds,
                    env=env,
                )
            except subprocess.TimeoutExpired:
                return EvaluationResult(
                    passed=False,
                    score=0.0,
                    feedback=(
                        f"Timed out after {spec.evaluator.timeout_seconds}s "
                        f"running: {' '.join(command)}"
                    ),
                    details={"timeout": True, "command": command},
                )
            except OSError as exc:
                return EvaluationResult(
                    passed=False,
                    score=0.0,
                    feedback=f"Could not run evaluator command: {exc}",
                    details={"command": command},
                )

            combined = (proc.stdout or "") + (proc.stderr or "")
            return EvaluationResult(
                passed=proc.returncode == 0,
                score=1.0 if proc.returncode == 0 else 0.0,
                feedback=combined,
                details={
                    "returncode": proc.returncode,
                    "stdout": proc.stdout or "",
                    "stderr": proc.stderr or "",
                },
            )

    def _build_command(self, entrypoint: str, spec: StageSpec) -> list[str]:
        name = Path(entrypoint).name
        if name.startswith("test_") or spec.evaluator.extra.get("runner") == "pytest":
            return [sys.executable, "-m", "pytest", "-q", entrypoint]
        if entrypoint.endswith(".py"):
            return [sys.executable, entrypoint]
        if entrypoint.endswith(".sh"):
            return ["bash", entrypoint]
        return [sys.executable, entrypoint]