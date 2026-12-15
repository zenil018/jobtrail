# JobTrail

A job application tracker with a resume keyword checker, built to run my own job search.

Applying for jobs produces a mess: thirty postings in a spreadsheet, no idea which
ones you have followed up on, and no sense of whether your resume actually matches
what a posting asks for. JobTrail handles both halves of that problem.

## What it does

**Track applications.** Company, role, location, posting link, date applied, status
and notes. Filter by status, and see counts at a glance: how many applied, how many
reached interview, how many went quiet.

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
| Tests | pytest | 22 tests covering routes and matching logic |
| Lint | Ruff | Enforced in CI |
| Container | Docker | Pinned base image, non-root user, health check |

## Running it

```bash
python -m venv .venv
.venv/Scripts/activate          # macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open http://localhost:8000.

With Docker:

```bash
docker build -t jobtrail .
docker run -p 8000:8000 jobtrail
```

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

**Status is validated server-side.** A hand-crafted POST cannot write an arbitrary
status into the database; anything outside the known list falls back to `applied`.
There is a test for this.

**Tables are created at start-up through the lifespan hook,** not on import, so
importing the app in a test does not touch any database.

## What I would add next

- Sign-in, so the deployed copy is private rather than open to anyone with the URL
- Reading the resume straight from a PDF instead of pasted text
- A reminder when an application has sat in one status for more than two weeks

## Licence

MIT
