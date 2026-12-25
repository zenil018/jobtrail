# JobTrail

A job application tracker with a resume keyword checker, built to run my own job search.

Applying for jobs produces a mess: thirty postings in a spreadsheet, no idea which
ones you have followed up on, and no sense of whether your resume actually matches
what a posting asks for. JobTrail handles both halves of that problem.

## What it does

**Track applications.** Company, role, location, posting link, date applied, status
and notes. Filter by status, and see counts at a glance: how many applied, how many
reached interview, how many went quiet.

**Keep it private.** The deployed copy sits behind a sign-in. The first visit to a new
deployment creates the owner's account, and the sign-up form then closes itself, so a public
URL is still a private job search.

**Check your resume against a posting.** Paste a job description and your resume.
JobTrail strips out filler words, folds obvious synonyms together (`JS` and
`JavaScript` are the same thing), and reports the share of the posting's meaningful
terms that your resume actually contains, plus exactly which terms are missing.

This is roughly what a keyword-matching applicant tracking system does, so it tells
you what to add before you apply rather than after you are rejected.

## Stack

| Layer | Choice | Why |
|---|---|---|
| Web framework | FastAPI | Type hints drive request parsing and validation |
| Templates | Jinja2 | Server-rendered HTML; no JavaScript build step needed |
| Database | SQLAlchemy 2.x + SQLite | Swaps to Postgres by setting `DATABASE_URL` |
| Accounts | `hashlib.scrypt` + server-side sessions | Standard library only; no auth dependency |
| Tests | pytest | 38 tests covering routes, accounts and matching logic |
| Lint | Ruff | Enforced in CI |
| Container | Docker | Pinned base image, non-root user, health check |

## Running it

```bash
python -m venv .venv
.venv/Scripts/activate          # macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open http://localhost:8000. The first visit sends you to `/setup` to create your
account; after that it is the sign-in page.

With Docker:

```bash
docker build -t jobtrail .
docker run -p 8000:8000 jobtrail
```

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./jobtrail.db` | Any SQLAlchemy URL, e.g. a Postgres one in production |
| `COOKIE_SECURE` | unset | `1` forces the HTTPS-only flag on the session cookie |

The session cookie is marked HTTPS-only whenever the request itself arrived over HTTPS, so a
deployment behind a TLS proxy needs no configuration; `COOKIE_SECURE=1` forces it regardless.

## Deploying it

`render.yaml` describes a free Docker web service, and the database sits at Neon, because
Render's free disk is wiped on restart.

1. At [neon.tech](https://neon.tech), create a free project and copy its connection string.
2. At [render.com](https://render.com), choose **New -> Blueprint** and pick this repository.
3. Render reads `render.yaml` and asks for `DATABASE_URL`. Paste the Neon string.
4. Wait for the first build, then open the service URL.
5. The first visit lands on `/setup`. Create the account; the form then closes itself.

Tables are created on start-up, so there is no migration step for a new deployment.

## Tests

```bash
pytest -q
ruff check .
```

Every test runs against a fresh in-memory SQLite database, created and thrown away
per test, so tests never share state and never touch the real database file.

## Design notes

**Matching on stems, displaying real words.** Comparison happens on a crude stem, so
"test" and "testing" count as one term. The stem itself is never shown. The interface
displays the spelling that appeared in the posting, because `kubernete` would be
confusing where `kubernetes` is clear.

**Passwords are hashed with scrypt, sessions are stored as hashes.** Each password gets a
random salt and about 16 MiB of scrypt work. The session table holds a SHA-256 of the cookie
token rather than the token, so a copy of the database hands nobody a working session. Signing
out deletes the row, which means a captured cookie stops working too; there is a test for that.

**Cross-site requests cannot act as you.** The session cookie is HTTP-only and `SameSite=Lax`,
so another site cannot read it and a form posted from another origin arrives without it. That
is what a CSRF token would buy here, without the token.

**A wrong address and a wrong password give the same answer,** so the sign-in form cannot be
used to find out which addresses have accounts.

**Every row has an owner.** Queries filter on the signed-in user, and another account's row
is reported as missing rather than forbidden, so no id can be probed from outside.

**Status is validated server-side.** A hand-crafted POST cannot write an arbitrary
status into the database; anything outside the known list falls back to `applied`.
There is a test for this.

**Tables are created at start-up through the lifespan hook,** not on import, so
importing the app in a test does not touch any database.

## What I would add next

- Reading the resume straight from a PDF instead of pasted text
- A reminder when an application has sat in one status for more than two weeks
- A password reset, which today means editing the database by hand

## Licence

MIT
