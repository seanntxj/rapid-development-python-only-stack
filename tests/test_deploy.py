import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import deploy

LOCAL = {
    "APP_NAME": "Demo",
    "API_KEY": "a" * 32,
    "UI_USERNAME": "admin",
    "UI_PASSWORD": "b" * 24,
    "OPENAI_API_KEY": "sk-test",
    "OPENAI_MODEL": "gpt-test",
    "CF_APP_NAME": "my_demo",
    "CF_MEMORY": "256M",
}


class DeployTests(unittest.TestCase):
    def test_env_is_every_settings_field_and_no_cf_keys(self):
        env = deploy.deployment_env(LOCAL)
        self.assertEqual(set(env) - {"PYTHONUNBUFFERED"}, set(deploy.APP_FIELDS))
        self.assertEqual(env["API_KEY"], "a" * 32)
        self.assertIsNone(env["DATABASE_URL"])  # unset locally -> removed remotely
        self.assertFalse([k for k in env if k.startswith("CF_")])

    def test_placeholders_and_missing_required_values_are_rejected(self):
        for name in ("API_KEY", "UI_PASSWORD", "OPENAI_API_KEY"):
            with self.subTest(name), self.assertRaises(deploy.ConfigurationError) as caught:
                deploy.deployment_env({**LOCAL, name: "replace-with-a-real-value"})
            self.assertIn(name, str(caught.exception))
            self.assertNotIn("replace-with", str(caught.exception))
        with self.assertRaises(deploy.ConfigurationError):
            deploy.deployment_env({**LOCAL, "API_KEY": "short"})

    def test_deploy_config(self):
        config = deploy.deploy_config(LOCAL)
        summary = (config["app"], config["host"], config["memory"], config["disk"])
        self.assertEqual(summary, ("my_demo", "my-demo", "256M", "1G"))
        for bad in ("", "replace-me", "bad name", "-" * 64):
            with self.subTest(bad), self.assertRaises(deploy.ConfigurationError):
                deploy.deploy_config({**LOCAL, "CF_APP_NAME": bad})

    def test_package_excludes_local_artifacts(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(deploy, "run", return_value="fastapi==1\n"):
            manifest = deploy.package(Path(directory), deploy.deploy_config(LOCAL), "my-demo.example.invalid")
            app = json.loads(manifest.read_text())["applications"][0]
            bits = Path(app["path"])
            self.assertEqual(app["instances"], 1)
            self.assertIn("$PORT", app["command"])
            self.assertTrue((bits / "app" / "main.py").is_file())
            self.assertEqual((bits / "runtime.txt").read_text(), "python-3.14.x\n")
            self.assertFalse(list(bits.rglob("__pycache__")) + list(bits.rglob(".env*")) + list(bits.rglob("*.db")))
