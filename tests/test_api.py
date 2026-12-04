from tests.helpers import API_KEY, AppCase


class ApiTests(AppCase):
    def setUp(self):
        super().setUp()
        self.client.headers["X-API-Key"] = API_KEY

    def test_health_and_docs_are_public(self):
        self.client.headers.pop("X-API-Key")
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/openapi.json").json()["info"]["title"], "Test App")

    def test_every_api_route_requires_the_key(self):
        paths = self.client.get("/openapi.json").json()["paths"]
        self.assertEqual({p for p in paths if not p.startswith("/api/")}, {"/health"})
        for path, operations in paths.items():
            if path == "/health":
                continue
            for method in operations:
                url = path.replace("{item_id}", "1")
                response = self.client.request(method, url, headers={"X-API-Key": "wrong-key-123456789"})
                self.assertEqual(response.status_code, 401, f"{method} {url}")

    def test_crud(self):
        created = self.client.post("/api/items", json={"title": "First", "body": "Hello world"})
        self.assertEqual(created.status_code, 201)
        item_id = created.json()["id"]
        self.assertEqual([i["id"] for i in self.client.get("/api/items").json()], [item_id])
        self.assertEqual(self.client.get(f"/api/items/{item_id}").json()["title"], "First")
        self.assertEqual(self.client.delete(f"/api/items/{item_id}").status_code, 204)
        self.assertEqual(self.client.get(f"/api/items/{item_id}").status_code, 404)

    def test_validation_errors_do_not_echo_input(self):
        response = self.client.post("/api/items", json={"title": "", "body": "secret text"})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("secret text", response.text)

    def test_summarize_calls_the_llm(self):
        item_id = self.client.post("/api/items", json={"title": "T", "body": "Long text"}).json()["id"]
        response = self.client.post(f"/api/items/{item_id}/summarize")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["summary"], "A short summary.")
        self.assertEqual(self.llm_requests[0]["model"], "test-model")
        self.assertEqual(self.llm_requests[0]["messages"][-1]["content"], "Long text")

    def test_llm_failure_is_502_without_upstream_details(self):
        item_id = self.client.post("/api/items", json={"title": "T", "body": "Text"}).json()["id"]
        self.llm_status = 500
        response = self.client.post(f"/api/items/{item_id}/summarize")
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("private upstream text", response.text)

    def test_body_limit(self):
        response = self.client.post("/api/items", content=b"x" * (1024 * 1024 + 1))
        self.assertEqual(response.status_code, 413)
