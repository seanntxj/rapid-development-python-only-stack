"""Shared fixture: a TestClient over a temp SQLite database, with the LLM answered by a mock transport."""

import json
import os
import tempfile
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from openai import AsyncOpenAI

from app.config import Settings, get_settings
from app.main import app

API_KEY = "test-api-key-123456"
UI_AUTH = ("tester", "test-ui-password")
ENV = {
    "APP_NAME": "Test App",
    "API_KEY": API_KEY,
    "UI_USERNAME": UI_AUTH[0],
    "UI_PASSWORD": UI_AUTH[1],
    "OPENAI_API_KEY": "test-llm-key",
    "OPENAI_BASE_URL": "http://llm.test/v1",
    "OPENAI_MODEL": "test-model",
    "MAX_REQUEST_MB": "1",
}


class AppCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {**ENV, "DATABASE_URL": f"sqlite:///{directory}/test.db"}))
        self.enterContext(patch.dict(Settings.model_config, {"env_file": None}))
        get_settings.cache_clear()
        self.addCleanup(get_settings.cache_clear)
        self.client = self.enterContext(TestClient(app))
        self.llm_reply = "A short summary."
        self.llm_status = 200
        self.llm_requests = []
        llm = AsyncOpenAI(
            base_url="http://llm.test/v1",
            api_key="test-llm-key",
            max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(self.handle_llm)),
        )
        self.addCleanup(lambda: self.client.portal.call(llm.close))
        app.state.llm = llm

    def handle_llm(self, request):
        self.llm_requests.append(json.loads(request.content))
        if self.llm_status != 200:
            return httpx.Response(self.llm_status, json={"error": {"message": "private upstream text"}})
        return httpx.Response(
            200,
            json={
                "id": "test",
                "object": "chat.completion",
                "created": 0,
                "model": "test-model",
                "choices": [
                    {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": self.llm_reply}}
                ],
            },
        )
