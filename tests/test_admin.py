"""Admin panel — auth, tenants, per-tenant CRUD, and isolation at the HTTP layer."""
import re


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_unauthed_redirects_to_login():
    # Fresh client without logging in.
    from starlette.testclient import TestClient

    from app.web import app

    c = TestClient(app)
    r = c.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_tenants_list(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Cafe Nord" in r.text or "cafe-nord" in r.text


def _first_tenant_id(client) -> str:
    r = client.get("/")
    m = re.search(r"/tenant/(\d+)", r.text)
    assert m, "no tenant link on index"
    return m.group(1)


def test_tenant_detail_and_faq_crud(client):
    tid = _first_tenant_id(client)
    assert client.get(f"/tenant/{tid}").status_code == 200

    r = client.post(
        f"/tenant/{tid}/faq",
        data={"question": "Q1?", "answer": "A1"},
        follow_redirects=False,
    )
    assert r.status_code == 303

    page = client.get(f"/tenant/{tid}").text
    assert "Q1?" in page

    # Delete the Q1? row specifically (match the question with its delete form).
    m = re.search(rf"<td>Q1\?</td>.*?/tenant/{tid}/faq/(\d+)/delete", page, re.DOTALL)
    assert m, "faq delete form not rendered for Q1?"
    fid = m.group(1)
    rd = client.post(
        f"/tenant/{tid}/faq/{fid}/delete", follow_redirects=False
    )
    assert rd.status_code == 303
    assert "Q1?" not in client.get(f"/tenant/{tid}").text


def test_cross_tenant_faq_delete_is_404(client):
    tid = _first_tenant_id(client)
    # A faq id that doesn't belong to this tenant must 404, not delete.
    r = client.post(f"/tenant/{tid}/faq/999999/delete", follow_redirects=False)
    assert r.status_code == 404


def test_unknown_tenant_is_404(client):
    assert client.get("/tenant/999999").status_code == 404


def test_lead_status_update(client):
    tid = _first_tenant_id(client)
    page = client.get(f"/tenant/{tid}").text
    m = re.search(r"/lead/(\d+)/status", page)
    assert m, "no lead on tenant page"
    lid = m.group(1)
    r = client.post(
        f"/lead/{lid}/status", data={"status": "contacted"}, follow_redirects=False
    )
    assert r.status_code == 303


def test_login_wrong_then_ok(client):
    client.get("/logout")
    assert client.post(
        "/login", data={"password": "wrong"}, follow_redirects=False
    ).status_code == 200  # re-renders login with error
    assert client.post(
        "/login", data={"password": "admin"}, follow_redirects=False
    ).status_code == 303
