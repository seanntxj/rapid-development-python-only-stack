from tests.helpers import API_KEY, UI_AUTH, AppCase

UI_HEADERS = {"X-UI-Request": "1"}


class UiTests(AppCase):
    def test_pages_require_login_from_env(self):
        for path in ("/ui/items", "/ui/assets/app.css", "/ui/api/items"):
            response = self.client.get(path, headers=UI_HEADERS)
            self.assertEqual(response.status_code, 401, path)
            self.assertIn("Basic", response.headers["WWW-Authenticate"])
        self.assertEqual(self.client.get("/ui/items", auth=("tester", "wrong")).status_code, 401)
        # The API key is not a UI login.
        self.assertEqual(self.client.get("/ui/items", headers={"X-API-Key": API_KEY}).status_code, 401)

    def test_page_renders_items_escaped_and_uncached(self):
        self.client.post("/ui/api/items", auth=UI_AUTH, headers=UI_HEADERS, json={"title": "<b>x</b>", "body": "b"})
        response = self.client.get("/ui/items", auth=UI_AUTH)
        self.assertEqual(response.status_code, 200)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", response.text)
        self.assertIn("Test App", response.text)
        self.assertEqual(response.headers["Cache-Control"], "private, no-store")

    def test_root_redirects_to_ui(self):
        response = self.client.get("/", follow_redirects=False)
        self.assertEqual(response.headers["location"], "/ui/items")

    def test_ui_api_reuses_handlers_with_csrf_checks(self):
        body = {"title": "T", "body": "B"}
        self.assertEqual(self.client.post("/ui/api/items", auth=UI_AUTH, json=body).status_code, 403)
        cross = {**UI_HEADERS, "Sec-Fetch-Site": "cross-site"}
        self.assertEqual(self.client.post("/ui/api/items", auth=UI_AUTH, headers=cross, json=body).status_code, 403)
        evil = {**UI_HEADERS, "Origin": "https://evil.example"}
        self.assertEqual(self.client.post("/ui/api/items", auth=UI_AUTH, headers=evil, json=body).status_code, 403)
        same = {**UI_HEADERS, "Origin": "http://testserver"}
        created = self.client.post("/ui/api/items", auth=UI_AUTH, headers=same, json=body)
        self.assertEqual(created.status_code, 201)
        summary = self.client.post(f"/ui/api/items/{created.json()['id']}/summarize", auth=UI_AUTH, headers=UI_HEADERS)
        self.assertEqual(summary.json()["summary"], "A short summary.")

    def test_ui_routes_are_hidden_from_openapi(self):
        paths = self.client.get("/openapi.json").json()["paths"]
        self.assertFalse([p for p in paths if p.startswith("/ui")])

    def test_assets(self):
        self.assertEqual(self.client.get("/ui/assets/items.js", auth=UI_AUTH).status_code, 200)
        self.assertEqual(self.client.get("/ui/assets/missing.js", auth=UI_AUTH).status_code, 404)
