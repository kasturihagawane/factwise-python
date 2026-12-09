"""Browsable API (DRF) behaviour: homepage, HTML rendering, browser-friendly inputs."""

from tests.test_api import ApiTestCase

HTML = {"HTTP_ACCEPT": "text/html"}


class HomepageTests(ApiTestCase):
    def test_homepage_json_and_links(self):
        for url in ("/", "/api/"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r["Content-Type"], "application/json")
            sections = r.json()["sections"]
            self.assertEqual(set(sections), {"users", "teams", "boards"})
            self.assertTrue(sections["users"].endswith("/api/users/"))

    def test_homepage_html_in_browser(self):
        r = self.client.get("/", **HTML)
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/html", r["Content-Type"])
        body = r.content.decode()
        self.assertIn("Team Project Planner API", body)
        self.assertIn("/api/users/", body)
        self.assertIn("/api/teams/", body)


class BrowsableHtmlTests(ApiTestCase):
    """Every GET-able endpoint renders as an HTML page for a browser."""

    def test_all_get_endpoints_render_html(self):
        a = self.new_user("alice")
        team = self.new_team(a)
        board = self.new_board(team)
        urls = [
            "/api/users/", f"/api/users/{a}/", f"/api/users/{a}/teams/",
            "/api/teams/", f"/api/teams/{team}/", f"/api/teams/{team}/users/",
            f"/api/teams/{team}/boards/", f"/api/boards/{board}/export/",
        ]
        for url in urls:
            r = self.client.get(url, **HTML)
            self.assertEqual(r.status_code, 200, url)
            self.assertIn("text/html", r["Content-Type"], url)

    def test_post_only_endpoints_show_form_page_on_get(self):
        # GET on a POST-only endpoint -> 405 JSON for API clients, HTML page with a POST form in a browser
        a = self.new_user("alice")
        team = self.new_team(a)
        board = self.new_board(team)
        for url in ("/api/boards/", f"/api/boards/{board}/close/", f"/api/boards/{board}/tasks/"):
            self.assertEqual(self.client.get(url).status_code, 405)
            r = self.client.get(url, **HTML)
            self.assertEqual(r.status_code, 405)
            self.assertIn("text/html", r["Content-Type"])
            self.assertIn("POST", r.content.decode())

    def test_error_responses_keep_error_shape(self):
        r = self.client.get("/api/users/ghost/")
        self.assertEqual(r.json()["error"], "User 'ghost' not found.")


class BrowserInputTests(ApiTestCase):
    def test_form_encoded_post_works(self):
        r = self.client.post("/api/users/", {"name": "formuser", "display_name": "Form User"})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.client.get("/api/users/").json()[0]["name"], "formuser")

    def test_empty_post_body_is_accepted_where_none_is_needed(self):
        a = self.new_user("alice")
        team = self.new_team(a)
        board = self.new_board(team)
        self.assertEqual(self.client.post(f"/api/boards/{board}/close/").status_code, 200)

    def test_delete_team_users_via_query_string(self):
        a, b, c = self.new_user("a"), self.new_user("b"), self.new_user("c")
        team = self.new_team(a)
        self.post(f"/api/teams/{team}/users/", {"users": [b, c]})
        r = self.client.delete(f"/api/teams/{team}/users/?users={b},{c}")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["users_removed"], 2)
        self.assertEqual([m["id"] for m in self.client.get(f"/api/teams/{team}/users/").json()], [a])

    def test_delete_body_still_works_and_missing_users_is_400(self):
        a, b = self.new_user("a"), self.new_user("b")
        team = self.new_team(a)
        self.post(f"/api/teams/{team}/users/", {"users": [b]})
        self.assertEqual(self.call("delete", f"/api/teams/{team}/users/", {"users": [b]}).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/teams/{team}/users/").status_code, 400)

    def test_options_lists_methods(self):
        r = self.client.options("/api/teams/x/users/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(r["Allow"].replace(" ", "").split(",")), {"GET", "HEAD", "POST", "DELETE", "OPTIONS"})


class BrowserMethodButtonTests(ApiTestCase):
    def test_pages_offer_put_patch_delete(self):
        a = self.new_user("alice")
        team = self.new_team(a)
        for url, method in ((f"/api/users/{a}/", "PUT"), (f"/api/teams/{team}/", "PUT"),
                            (f"/api/teams/{team}/users/", "DELETE"), ("/api/tasks/x/status/", "PATCH")):
            body = self.client.get(url, **HTML).content.decode()
            self.assertIn(f'>{method}<', body.replace(" ", "").replace("\n", ""), f"{method} on {url}")
