"""JobTrail: track job applications and check them against your resume."""
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import (
    COOKIE_NAME,
    SESSION_DAYS,
    CurrentUser,
    cookie_is_secure,
    end_session,
    hash_password,
    password_problem,
    start_session,
    user_count,
    verify_password,
)
from app.db import get_session, init_db
from app.keywords import compare
from app.models import STATUSES, Application, User

# One alias, used by every route that touches the database.
DbSession = Annotated[Session, Depends(get_session)]
SessionCookie = Annotated[str | None, Cookie(alias=COOKIE_NAME)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Create tables on start-up, before the first request is served."""
    init_db()
    yield


app = FastAPI(title="JobTrail", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    """Attach the login cookie: HTTP-only, same-site, HTTPS-only in production."""
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_DAYS * 24 * 60 * 60,
        httponly=True,
        samesite="lax",
        secure=cookie_is_secure(request),
        path="/",
    )


def _owned(session: Session, application_id: int, user: User) -> Application:
    """Fetch one application belonging to this user, or raise 404.

    Someone else's row is reported as missing rather than forbidden, so the app
    never confirms that an id exists in another account.
    """
    application = session.get(Application, application_id)
    if application is None or application.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe for the host platform. Deliberately public."""
    return {"status": "ok"}


# --------------------------------------------------------------------------
# Accounts
# --------------------------------------------------------------------------


@app.get("/setup", response_class=HTMLResponse)
def setup_form(request: Request, session: DbSession):
    """Create the first account. Only reachable while no account exists."""
    if user_count(session):
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(request, "setup.html", {"error": None, "user": None})


@app.post("/setup")
def create_first_user(
    request: Request,
    session: DbSession,
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
):
    """Register the owner of this copy, then sign them straight in."""
    if user_count(session):
        # Guards against a second account being created by a replayed form.
        return RedirectResponse("/login", status_code=303)

    problem = password_problem(password, confirm_password)
    if problem:
        return templates.TemplateResponse(
            request, "setup.html", {"error": problem, "email": email, "user": None}, status_code=400
        )

    user = User(email=email.strip().lower(), password_hash=hash_password(password))
    session.add(user)
    session.commit()

    token = start_session(session, user)
    response = RedirectResponse("/", status_code=303)
    _set_session_cookie(response, request, token)
    return response


@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request, session: DbSession):
    if not user_count(session):
        return RedirectResponse("/setup", status_code=303)
    return templates.TemplateResponse(request, "login.html", {"error": None, "user": None})


@app.post("/login")
def log_in(
    request: Request,
    session: DbSession,
    email: str = Form(...),
    password: str = Form(...),
):
    """Check the credentials and open a session.

    A wrong address and a wrong password give the same message, so the form
    cannot be used to find out which addresses are registered.
    """
    user = session.scalars(select(User).where(User.email == email.strip().lower())).first()
    if user is None or not verify_password(password, user.password_hash):
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": "Wrong email or password.", "email": email, "user": None},
            status_code=401,
        )

    token = start_session(session, user)
    response = RedirectResponse("/", status_code=303)
    _set_session_cookie(response, request, token)
    return response


@app.post("/logout")
def log_out(session: DbSession, jobtrail_session: SessionCookie = None):
    end_session(session, jobtrail_session)
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(COOKIE_NAME, path="/")
    return response


# --------------------------------------------------------------------------
# Applications
# --------------------------------------------------------------------------


@app.get("/", response_class=HTMLResponse)
def index(request: Request, session: DbSession, user: CurrentUser, status: str = ""):
    """List this user's applications, optionally filtered, with summary counts."""
    stmt = (
        select(Application)
        .where(Application.user_id == user.id)
        .order_by(Application.applied_on.desc(), Application.id.desc())
    )
    if status:
        stmt = stmt.where(Application.status == status)
    applications = session.scalars(stmt).all()

    counts = dict(
        session.execute(
            select(Application.status, func.count(Application.id))
            .where(Application.user_id == user.id)
            .group_by(Application.status)
        ).all()
    )
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "applications": applications,
            "counts": counts,
            "total": sum(counts.values()),
            "statuses": STATUSES,
            "active_status": status,
            "user": user,
        },
    )


@app.get("/applications/new", response_class=HTMLResponse)
def new_application(request: Request, user: CurrentUser):
    return templates.TemplateResponse(
        request,
        "form.html",
        {
            "application": None,
            "statuses": STATUSES,
            "today": date.today().isoformat(),
            "user": user,
        },
    )


@app.post("/applications")
def create_application(
    session: DbSession,
    user: CurrentUser,
    company: str = Form(...),
    role: str = Form(...),
    location: str = Form(""),
    url: str = Form(""),
    status: str = Form("applied"),
    applied_on: str = Form(""),
    notes: str = Form(""),
):
    application = Application(
        user_id=user.id,
        company=company.strip(),
        role=role.strip(),
        location=location.strip() or None,
        url=url.strip() or None,
        status=status if status in STATUSES else "applied",
        applied_on=date.fromisoformat(applied_on) if applied_on else date.today(),
        notes=notes.strip() or None,
    )
    session.add(application)
    session.commit()
    return RedirectResponse("/", status_code=303)


@app.get("/applications/{application_id}/edit", response_class=HTMLResponse)
def edit_application(
    application_id: int, request: Request, session: DbSession, user: CurrentUser
):
    application = _owned(session, application_id, user)
    return templates.TemplateResponse(
        request,
        "form.html",
        {
            "application": application,
            "statuses": STATUSES,
            "today": date.today().isoformat(),
            "user": user,
        },
    )


@app.post("/applications/{application_id}")
def update_application(
    application_id: int,
    session: DbSession,
    user: CurrentUser,
    company: str = Form(...),
    role: str = Form(...),
    location: str = Form(""),
    url: str = Form(""),
    status: str = Form("applied"),
    applied_on: str = Form(""),
    notes: str = Form(""),
):
    application = _owned(session, application_id, user)

    application.company = company.strip()
    application.role = role.strip()
    application.location = location.strip() or None
    application.url = url.strip() or None
    application.status = status if status in STATUSES else application.status
    if applied_on:
        application.applied_on = date.fromisoformat(applied_on)
    application.notes = notes.strip() or None
    session.commit()
    return RedirectResponse("/", status_code=303)


@app.post("/applications/{application_id}/delete")
def delete_application(application_id: int, session: DbSession, user: CurrentUser):
    application = _owned(session, application_id, user)
    session.delete(application)
    session.commit()
    return RedirectResponse("/", status_code=303)


# --------------------------------------------------------------------------
# Resume match
# --------------------------------------------------------------------------


@app.get("/match", response_class=HTMLResponse)
def match_form(request: Request, user: CurrentUser):
    return templates.TemplateResponse(request, "match.html", {"result": None, "user": user})


@app.post("/match", response_class=HTMLResponse)
def run_match(
    request: Request,
    user: CurrentUser,
    job_description: str = Form(...),
    resume_text: str = Form(...),
):
    result = compare(job_description, resume_text)
    return templates.TemplateResponse(
        request,
        "match.html",
        {
            "result": result,
            "job_description": job_description,
            "resume_text": resume_text,
            "user": user,
        },
    )
