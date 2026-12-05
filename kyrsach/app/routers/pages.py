from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.models.entities import User
from app.models.enums import UserRole

_APP_DIR = Path(__file__).resolve().parents[1]
templates = Jinja2Templates(directory=str(_APP_DIR / "templates"))
router = APIRouter(tags=["Страницы"])
STAFF_ROLES = (
    UserRole.SECRETARY,
    UserRole.REVIEWER,
    UserRole.MANAGER,
    UserRole.ADMIN,
)


@router.get("/")
def home(request: Request, db: Session = Depends(get_db)) -> RedirectResponse:
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if isinstance(user_id, int) else None
    if user is None or not user.is_active:
        request.session.clear()
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.role == UserRole.APPLICANT:
        return RedirectResponse(url="/cabinet", status_code=303)
    if user.role == UserRole.ADMIN:
        return RedirectResponse(url="/admin", status_code=303)
    return RedirectResponse(url="/staff", status_code=303)


@router.get("/auth/login")
def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="auth/login.html",
        context={"title": "Вход"},
    )


@router.get("/auth/register")
def register_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="auth/register.html",
        context={"title": "Регистрация"},
    )


@router.get("/cabinet")
def applicant_page(
    request: Request,
    user: User = Depends(require_roles(UserRole.APPLICANT)),
):
    return templates.TemplateResponse(
        request=request,
        name="applicant/dashboard.html",
        context={"title": "Личный кабинет", "user": user, "page": "applicant"},
    )


@router.get("/staff")
def staff_page(
    request: Request,
    user: User = Depends(require_roles(*STAFF_ROLES)),
):
    return templates.TemplateResponse(
        request=request,
        name="staff/dashboard.html",
        context={"title": "Рабочее место", "user": user, "page": "staff"},
    )


@router.get("/admin")
def admin_page(
    request: Request,
    user: User = Depends(require_roles(UserRole.ADMIN)),
):
    return templates.TemplateResponse(
        request=request,
        name="admin/dashboard.html",
        context={"title": "Администрирование", "user": user, "page": "admin"},
    )
