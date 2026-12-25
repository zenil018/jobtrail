"""Tests for sign-in, sign-out and the separation between accounts."""
from app.auth import COOKIE_NAME, hash_password, verify_password
from app.models import User
from tests.conftest import OWNER

OTHER = {"email": "someone.else@example.com", "password": "a-different-password"}


def _add_user(make_client, email: str, password: str) -> None:
    """Insert a second account directly; the sign-up form only serves the first."""
    with make_client.new_session() as session:
        session.add(User(email=email, password_hash=hash_password(password)))
        session.commit()


# --- password hashing -----------------------------------------------------


def test_hash_is_salted_and_verifies():
    first = hash_password("correct-horse-battery")
    second = hash_password("correct-horse-battery")
    assert first != second, "same password must not produce the same hash twice"
    assert verify_password("correct-horse-battery", first)
    assert verify_password("correct-horse-battery", second)


def test_wrong_password_is_rejected():
    stored = hash_password("correct-horse-battery")
    assert not verify_password("correct-horse-batterz", stored)
    assert not verify_password("", stored)


def test_unreadable_hash_is_rejected_not_crashed():
    assert not verify_password("anything", "")
    assert not verify_password("anything", "not-a-hash")
    assert not verify_password("anything", "md5$aa$bb")


# --- the gate -------------------------------------------------------------


def test_every_data_page_sends_a_stranger_to_the_login(client, sample_payload, make_client):
    client.post("/applications", data=sample_payload)
    stranger = make_client()

    for path in ("/", "/applications/new", "/applications/1/edit", "/match"):
        response = stranger.get(path, follow_redirects=False)
        assert response.status_code == 303, path
        assert response.headers["location"] == "/login", path


def test_a_stranger_cannot_write_anything(client, sample_payload, make_client):
    client.post("/applications", data=sample_payload)
    stranger = make_client()

    created = stranger.post("/applications", data=sample_payload, follow_redirects=False)
    deleted = stranger.post("/applications/1/delete", follow_redirects=False)
    assert created.status_code == 303
    assert deleted.status_code == 303

    # The signed-in owner still has exactly the one row, untouched.
    page = client.get("/").text
    assert page.count("Acme Corp") == 1


def test_health_stays_public(anon_client):
    assert anon_client.get("/health").json() == {"status": "ok"}


# --- first-run account ----------------------------------------------------


def test_login_page_redirects_to_setup_until_an_account_exists(anon_client):
    response = anon_client.get("/login", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/setup"


def test_setup_creates_the_account_and_signs_in(anon_client):
    response = anon_client.post("/setup", data=OWNER, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert COOKIE_NAME in anon_client.cookies
    assert "Applications" in anon_client.get("/").text


def test_setup_closes_after_the_first_account(client, make_client):
    second = make_client()
    response = second.get("/setup", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"

    posted = second.post(
        "/setup",
        data={
            "email": "intruder@example.com",
            "password": "letmeinplease",
            "confirm_password": "letmeinplease",
        },
        follow_redirects=False,
    )
    assert posted.status_code == 303
    assert COOKIE_NAME not in second.cookies

    with make_client.new_session() as session:
        assert len(session.query(User).all()) == 1


def test_setup_rejects_a_mismatched_or_short_password(anon_client, make_client):
    mismatch = anon_client.post(
        "/setup",
        data={
            "email": "a@example.com",
            "password": "longenoughpw",
            "confirm_password": "longenoughpx",
        },
    )
    assert mismatch.status_code == 400
    assert "do not match" in mismatch.text

    short = anon_client.post(
        "/setup", data={"email": "a@example.com", "password": "short", "confirm_password": "short"}
    )
    assert short.status_code == 400
    assert "at least 10 characters" in short.text

    with make_client.new_session() as session:
        assert session.query(User).all() == []


# --- signing in and out ---------------------------------------------------


def test_wrong_credentials_do_not_sign_anyone_in(client, make_client):
    stranger = make_client()
    response = stranger.post("/login", data={"email": OWNER["email"], "password": "wrong-password"})
    assert response.status_code == 401
    assert "Wrong email or password" in response.text
    assert COOKIE_NAME not in stranger.cookies

    # An unknown address gets the same answer, so the form reveals no accounts.
    unknown = stranger.post("/login", data={"email": "nobody@example.com", "password": "whatever"})
    assert unknown.status_code == 401
    assert "Wrong email or password" in unknown.text


def test_login_restores_access_and_the_cookie_is_http_only(client, make_client):
    returning = make_client()
    response = returning.post(
        "/login",
        data={"email": OWNER["email"], "password": OWNER["password"]},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=lax" in response.headers["set-cookie"].lower()
    assert returning.get("/").status_code == 200


def test_email_is_matched_without_case_or_padding(client, make_client):
    returning = make_client()
    response = returning.post(
        "/login",
        data={"email": "  OWNER@Example.COM  ", "password": OWNER["password"]},
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_sign_out_kills_the_session_for_good(client):
    token = client.cookies[COOKIE_NAME]
    response = client.post("/logout", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert client.get("/", follow_redirects=False).status_code == 303

    # Replaying the old cookie must not work: the session row is gone.
    client.cookies.set(COOKIE_NAME, token)
    assert client.get("/", follow_redirects=False).status_code == 303


def test_a_made_up_cookie_is_ignored(anon_client):
    anon_client.cookies.set(COOKIE_NAME, "pretend-this-is-a-valid-token")
    assert anon_client.get("/", follow_redirects=False).status_code == 303


# --- one account cannot reach another's data ------------------------------


def test_applications_belong_to_one_account_only(client, sample_payload, make_client):
    client.post("/applications", data=sample_payload)
    _add_user(make_client, OTHER["email"], OTHER["password"])

    intruder = make_client()
    intruder.post("/login", data=OTHER)

    # Their own list is empty, and the other account's row is simply not there.
    own_page = intruder.get("/").text
    assert "Acme Corp" not in own_page
    assert "Add your first application" in own_page

    assert intruder.get("/applications/1/edit").status_code == 404
    assert intruder.post("/applications/1/delete").status_code == 404
    assert intruder.post("/applications/1", data=sample_payload).status_code == 404

    # And the owner's row survived all of that.
    assert "Acme Corp" in client.get("/").text
