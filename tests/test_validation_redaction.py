from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest import mock

from crypto_memory_automation.contracts import ValidationContract
from crypto_memory_automation.redaction import redact_text
from crypto_memory_automation.validation_runner import (
    minimal_environment,
    run_validation,
)


class RedactionTests(unittest.TestCase):
    def test_redacts_api_key_and_authorization(self) -> None:
        raw = "api_key=abcdef123 Authorization: Bearer secret-value"
        result = redact_text(raw)
        self.assertNotIn("abcdef123", result.text)
        self.assertNotIn("secret-value", result.text)
        self.assertIn("secret_assignment", result.classifications)
        self.assertIn("authorization", result.classifications)

    def test_redacts_token_literals(self) -> None:
        raw = "ghp_abcdefghijklmnopqrstuvwxyz123456"
        result = redact_text(raw)
        self.assertNotIn(raw, result.text)
        self.assertEqual(result.text, "<redacted-token>")

    def test_redacts_private_key_material(self) -> None:
        raw = (
            "-----BEGIN PRIVATE KEY-----\n"
            "not-real-material\n"
            "-----END PRIVATE KEY-----"
        )
        result = redact_text(raw)
        self.assertNotIn("not-real-material", result.text)
        self.assertIn("private_key_material", result.classifications)

    def test_redacts_posix_and_windows_user_paths(self) -> None:
        raw = "/home/alice/private/file.txt C:\\Users\\alice\\private\\file.txt"
        result = redact_text(raw)
        self.assertNotIn("alice", result.text)
        self.assertIn("private_path", result.classifications)


class ValidationRunnerTests(unittest.TestCase):
    def validation(
        self,
        argv: tuple[str, ...],
        timeout: float = 5,
    ) -> ValidationContract:
        return ValidationContract(
            name="test",
            argv=argv,
            timeout_seconds=timeout,
        )

    def test_success(self) -> None:
        with TemporaryDirectory() as tmp:
            result = run_validation(
                self.validation(
                    (sys.executable, "-c", "print('ok')")
                ),
                repository=Path(tmp),
                use_minimal_environment=True,
            )
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.exit_code, 0)
        self.assertIn("ok", result.stdout_excerpt)

    def test_nonzero_exit(self) -> None:
        with TemporaryDirectory() as tmp:
            result = run_validation(
                self.validation(
                    (sys.executable, "-c", "raise SystemExit(7)")
                ),
                repository=Path(tmp),
                use_minimal_environment=True,
            )
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.exit_code, 7)
        self.assertEqual(result.reason_code, "validation_nonzero_exit")

    def test_timeout_invokes_process_tree_cleanup(self) -> None:
        with TemporaryDirectory() as tmp:
            with mock.patch(
                "crypto_memory_automation.validation_runner._terminate_process_tree",
                wraps=__import__(
                    "crypto_memory_automation.validation_runner",
                    fromlist=["_terminate_process_tree"],
                )._terminate_process_tree,
            ) as terminate:
                result = run_validation(
                    self.validation(
                        (sys.executable, "-c", "import time; time.sleep(30)"),
                        timeout=0.1,
                    ),
                    repository=Path(tmp),
                    use_minimal_environment=True,
                )
        self.assertEqual(result.status, "timeout")
        terminate.assert_called_once()

    @unittest.skipIf(os.name == "nt", "POSIX process-group proof")
    def test_timeout_kills_child_process_group(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            marker = root / "child-finished"
            child_code = (
                "import pathlib,time;"
                "time.sleep(0.8);"
                f"pathlib.Path({str(marker)!r}).write_text('bad')"
            )
            parent_code = (
                "import subprocess,sys,time;"
                f"subprocess.Popen([sys.executable,'-c',{child_code!r}]);"
                "time.sleep(30)"
            )
            result = run_validation(
                self.validation(
                    (sys.executable, "-c", parent_code),
                    timeout=0.1,
                ),
                repository=root,
                use_minimal_environment=True,
            )
            time.sleep(1.0)
            self.assertEqual(result.status, "timeout")
            self.assertFalse(marker.exists())

    def test_output_is_redacted_and_bounded(self) -> None:
        code = (
            "import sys;"
            "print('api_key=not-real-secret');"
            "print('Authorization: Bearer hidden-value', file=sys.stderr)"
        )
        with TemporaryDirectory() as tmp:
            result = run_validation(
                self.validation((sys.executable, "-c", code)),
                repository=Path(tmp),
                use_minimal_environment=True,
            )
        combined = result.stdout_excerpt + result.stderr_excerpt
        self.assertNotIn("not-real-secret", combined)
        self.assertNotIn("hidden-value", combined)
        self.assertGreaterEqual(result.redaction_count, 2)


    def test_validation_argv_is_redacted_in_result(self) -> None:
        secret_argument = "api_key=not-real-argv-secret"
        with TemporaryDirectory() as tmp:
            result = run_validation(
                self.validation(
                    (
                        sys.executable,
                        "-c",
                        "import sys; raise SystemExit(0)",
                        secret_argument,
                    )
                ),
                repository=Path(tmp),
                use_minimal_environment=True,
            )
        rendered = " ".join(result.argv)
        self.assertNotIn("not-real-argv-secret", rendered)
        self.assertIn("<redacted-secret>", rendered)

    def test_minimal_environment_excludes_secret_names(self) -> None:
        env = minimal_environment(
            {
                "PATH": "/bin",
                "HOME": "/tmp/home",
                "API_KEY": "not-real",
                "GITHUB_TOKEN": "not-real",
            }
        )
        self.assertEqual(env["PATH"], "/bin")
        self.assertNotIn("API_KEY", env)
        self.assertNotIn("GITHUB_TOKEN", env)
