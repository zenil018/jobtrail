"""JobTrail: track job applications and check them against your resume."""
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_session, init_db
from app.keywords import compare
from app.models import STATUSES, Application

# One alias, used by every route that touches the database.
DbSession = Annotated[Session, Depends(get_session)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Create tables on start-up, before the first request is served."""
    init_db()
    yield


app = FastAPI(title="JobTrail", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe for the host platform."""
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def index(request: Request, session: DbSession, status: str = ""):
    """List applications, optionally filtered by status, with summary counts."""
    stmt = select(Application).order_by(Application.applied_on.desc(), Application.id.desc())
    if status:
        stmt = stmt.where(Application.status == status)
    applications = session.scalars(stmt).all()

    counts = dict(
        session.execute(
            select(Application.status, func.count(Application.id)).group_by(Application.status)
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
        },
    )


@app.get("/applications/new", response_class=HTMLResponse)
def new_application(request: Request):
    return templates.TemplateResponse(
        request,
        "form.html",
        {"application": None, "statuses": STATUSES, "today": date.today().isoformat()},
    )


@app.post("/applications")
def create_application(
    session: DbSession,
    company: str = Form(...),
    role: str = Form(...),
    location: str = Form(""),
    url: str = Form(""),
    status: str = Form("applied"),
    applied_on: str = Form(""),
    notes: str = Form(""),
):
    application = Application(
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
    application_id: int, request: Request, session: DbSession
):
    application = session.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return templates.TemplateResponse(
        request,
        "form.html",
        {"application": application, "statuses": STATUSES, "today": date.today().isoformat()},
    )


@app.post("/applications/{application_id}")
def update_application(
    application_id: int,
    session: DbSession,
    company: str = Form(...),
    role: str = Form(...),
    location: str = Form(""),
    url: str = Form(""),
    status: str = Form("applied"),
    applied_on: str = Form(""),
    notes: str = Form(""),
):
    application = session.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")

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
def delete_application(application_id: int, session: DbSession):
    application = session.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    session.delete(application)
    session.commit()
    return RedirectResponse("/", status_code=303)


@app.get("/match", response_class=HTMLResponse)
def match_form(request: Request):
    return templates.TemplateResponse(request, "match.html", {"result": None})


@app.post("/match", response_class=HTMLResponse)
def run_match(
    request: Request,
    job_description: str = Form(...),
    resume_text: str = Form(...),
):
    result = compare(job_description, resume_text)
    return templates.TemplateResponse(
        request,
        "match.html",
        {"result": result, "job_description": job_description, "resume_text": resume_text},
    )
