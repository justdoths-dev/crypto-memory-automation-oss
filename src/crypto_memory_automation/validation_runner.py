from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from typing import Mapping

from .contracts import ValidationContract
from .redaction import bounded_sanitized_excerpt, redact_text


_ALLOWED_ENVIRONMENT_KEYS = (
    "PATH",
    "HOME",
    "USERPROFILE",
    "SYSTEMROOT",
    "WINDIR",
    "PATHEXT",
    "TMPDIR",
    "TEMP",
    "TMP",
    "LANG",
    "LC_ALL",
)


@dataclass(frozen=True)
class ValidationResult:
    name: str
    argv: tuple[str, ...]
    timeout_seconds: float
    status: str
    exit_code: int | None
    reason_code: str
    stdout_excerpt: str
    stderr_excerpt: str
    redaction_count: int
    redaction_classifications: tuple[str, ...]


def minimal_environment(
    source: Mapping[str, str] | None = None,
) -> dict[str, str]:
    origin = os.environ if source is None else source
    result = {
        key: value
        for key in _ALLOWED_ENVIRONMENT_KEYS
        if (value := origin.get(key))
    }
    result.setdefault("PATH", os.defpath)
    result["PYTHONUTF8"] = "1"
    result["PYTHONUNBUFFERED"] = "1"
    return result


def _terminate_process_tree(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return

    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            shell=False,
            check=False,
            timeout=10,
        )
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
        return

    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=0.5)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()


def _sanitized_argv(argv: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(redact_text(part).text for part in argv)


def planned_validation(validation: ValidationContract) -> ValidationResult:
    return ValidationResult(
        name=validation.name,
        argv=_sanitized_argv(validation.argv),
        timeout_seconds=validation.timeout_seconds,
        status="planned",
        exit_code=None,
        reason_code="validation_not_executed_plan_mode",
        stdout_excerpt="",
        stderr_excerpt="",
        redaction_count=0,
        redaction_classifications=(),
    )


def run_validation(
    validation: ValidationContract,
    *,
    repository: Path,
    use_minimal_environment: bool,
) -> ValidationResult:
    environment = (
        minimal_environment()
        if use_minimal_environment
        else dict(os.environ)
    )

    popen_kwargs: dict[str, object] = {}
    if os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        popen_kwargs["start_new_session"] = True

    try:
        process = subprocess.Popen(
            list(validation.argv),
            cwd=repository,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            **popen_kwargs,
        )
    except OSError as exc:
        safe_error = bounded_sanitized_excerpt(str(exc))
        return ValidationResult(
            name=validation.name,
            argv=_sanitized_argv(validation.argv),
            timeout_seconds=validation.timeout_seconds,
            status="failed",
            exit_code=None,
            reason_code="validation_start_failed",
            stdout_excerpt="",
            stderr_excerpt=safe_error.text,
            redaction_count=safe_error.count,
            redaction_classifications=safe_error.classifications,
        )

    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=validation.timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        _terminate_process_tree(process)
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()

    stdout_safe = bounded_sanitized_excerpt(stdout or "")
    stderr_safe = bounded_sanitized_excerpt(stderr or "")
    classes = tuple(
        sorted(
            set(stdout_safe.classifications)
            | set(stderr_safe.classifications)
        )
    )
    redaction_count = stdout_safe.count + stderr_safe.count

    if timed_out:
        status = "timeout"
        reason_code = "validation_timeout"
        exit_code = None
    elif process.returncode == 0:
        status = "passed"
        reason_code = "validation_passed"
        exit_code = 0
    else:
        status = "failed"
        reason_code = "validation_nonzero_exit"
        exit_code = process.returncode

    return ValidationResult(
        name=validation.name,
        argv=_sanitized_argv(validation.argv),
        timeout_seconds=validation.timeout_seconds,
        status=status,
        exit_code=exit_code,
        reason_code=reason_code,
        stdout_excerpt=stdout_safe.text,
        stderr_excerpt=stderr_safe.text,
        redaction_count=redaction_count,
        redaction_classifications=classes,
    )
