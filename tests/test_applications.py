"""Tests for the application CRUD routes."""


def test_empty_list_invites_first_entry(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Add your first application" in response.text


def test_create_then_see_it_listed(client, sample_payload):
    response = client.post("/applications", data=sample_payload, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"

    page = client.get("/").text
    assert "Acme Corp" in page
    assert "Junior Developer" in page
    assert "Toronto, ON" in page


def test_status_filter_excludes_other_rows(client, sample_payload):
    client.post("/applications", data=sample_payload)
    client.post("/applications", data={**sample_payload, "company": "Globex", "status": "offer"})

    offers = client.get("/?status=offer").text
    assert "Globex" in offers
    assert "Acme Corp" not in offers


def test_counts_reflect_the_rows(client, sample_payload):
    client.post("/applications", data=sample_payload)
    client.post("/applications", data={**sample_payload, "status": "interview"})
    page = client.get("/").text
    # Two rows total, so the dashboard total tile must read 2.
    assert ">2<" in page


def test_edit_changes_the_record(client, sample_payload):
    client.post("/applications", data=sample_payload)
    updated = {**sample_payload, "status": "interview", "company": "Acme International"}
    response = client.post("/applications/1", data=updated, follow_redirects=False)
    assert response.status_code == 303

    page = client.get("/").text
    assert "Acme International" in page
    assert "interview" in page


def test_delete_removes_the_record(client, sample_payload):
    client.post("/applications", data=sample_payload)
    client.post("/applications/1/delete", follow_redirects=False)
    assert "Acme Corp" not in client.get("/").text


def test_unknown_id_returns_404(client):
    assert client.get("/applications/999/edit").status_code == 404
    assert client.post("/applications/999/delete").status_code == 404


def test_invalid_status_falls_back_to_applied(client, sample_payload):
    # A hand-crafted POST must not be able to write an arbitrary status.
    client.post("/applications", data={**sample_payload, "status": "president"})
    page = client.get("/").text
    assert "president" not in page
    assert "applied" in page


def test_match_page_reports_missing_terms(client):
    response = client.post(
        "/match",
        data={"job_description": "Python Docker Kubernetes", "resume_text": "Python Docker"},
    )
    assert response.status_code == 200
    assert "kubernetes" in response.text
    assert "67%" in response.text


def test_health_check(client):
    assert client.get("/health").json() == {"status": "ok"}
