import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from dotenv import dotenv_values

from app.config import Settings
from scripts import init

ROOT = Path(__file__).resolve().parent.parent


class InitTests(unittest.TestCase):
    def test_init_writes_a_valid_env_and_renames_the_project(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "my-proto"
            root.mkdir()
            for name in (".env.example", "pyproject.toml"):
                shutil.copy(ROOT / name, root / name)
            answers = iter(["my-proto", "", "", "", "", ""])  # name, then defaults
            # UI password: too short, then a mismatch, then a match; then the OpenAI key.
            secrets_typed = iter(["short", "ui-password-1", "typo", "ui-password-1", "ui-password-1", "sk-real-key"])
            with (
                patch("builtins.input", lambda _prompt: next(answers)),
                patch("getpass.getpass", lambda _prompt: next(secrets_typed)),
                patch("shutil.which", return_value=None),
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(init.main([], root), 0)
                self.assertEqual(init.main([], root), 1)  # never overwrites without --force

            self.assertIn('name = "my-proto"', (root / "pyproject.toml").read_text())
            self.assertEqual((root / ".env").stat().st_mode & 0o777, 0o600)
            values = dotenv_values(root / ".env")
            self.assertEqual(values["APP_NAME"], "My Proto")
            self.assertEqual(values["CF_APP_NAME"], "my-proto")
            self.assertEqual(values["OPENAI_API_KEY"], "sk-real-key")
            self.assertEqual(values["UI_PASSWORD"], "ui-password-1")
            self.assertFalse([k for k, v in values.items() if v and "replace-" in v])
            # Every required setting is filled: Settings loads from the generated file alone.
            with patch.dict(os.environ, {}, clear=True):
                settings = Settings(_env_file=root / ".env")  # pyright: ignore[reportCallIssue]
            self.assertGreaterEqual(len(settings.api_key.get_secret_value()), 32)
