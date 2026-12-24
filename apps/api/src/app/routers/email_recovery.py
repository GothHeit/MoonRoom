"""Recovery by email: a friend adds an address, proves they can read it, and can then ask for a
reset link themselves. Nothing here reveals whether an address or account exists."""

import logging
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.db import new_session, utcnow
from app.deps import ClientIp, CurrentUser, Session
from app.emails import Email
from app.errors import ApiError
from app.mail import Mailer, render
from app.models import EmailConfirmation, PasswordReset, User
from app.ratelimit import hit
from app.routers.auth import _check_password
from app.security import new_opaque_token, sha256

router = APIRouter(tags=["email-recovery"])
audit = logging.getLogger("app.audit")

RESET_MINUTES = 30
CONFIRM_HOURS = 24


class FeaturesOut(BaseModel):
    email_recovery: bool


class ForgotIn(BaseModel):
    email: Email


class SetEmailIn(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)


class TokenIn(BaseModel):
    token: str = Field(min_length=1, max_length=128)


def mailer_of(request: Request) -> Mailer | None:
    return getattr(request.app.state, "mailer", None)


def _link(locale: str, path: str, token: str) -> str:
    return f"{get_settings().web_url.rstrip('/')}/{locale}/{path}#{token}"


async def start_confirmation(session: Session, user: User, mailer: Mailer | None):
    """Supersedes older links, stores a new one and returns the mail to send (or None)."""
    assert user.email is not None
    now = utcnow()
    await session.execute(
        update(EmailConfirmation)
        .where(EmailConfirmation.user_id == user.id, EmailConfirmation.used_at.is_(None))
        .values(used_at=now)
    )
    token = new_opaque_token()
    session.add(
        EmailConfirmation(
            user_id=user.id,
            email=user.email,
            token_hash=sha256(token),
            expires_at=now + timedelta(hours=CONFIRM_HOURS),
        )
    )
    await session.commit()
    if mailer is None:
        return None
    return render(
        "confirm",
        user.locale,
        to=user.email,
        user=user.username,
        link=_link(user.locale, "confirm-email", token),
        web_url=get_settings().web_url.rstrip("/"),
    )


async def _void_email_links(session, user_id) -> None:
    """Retires unused reset links made by the email flow. Links an admin made are left alone."""
    await session.execute(
        update(PasswordReset)
        .where(
            PasswordReset.user_id == user_id,
            PasswordReset.used_at.is_(None),
            PasswordReset.created_by.is_(None),
        )
        .values(used_at=utcnow())
    )


async def deliver(mailer: Mailer | None, mail) -> None:
    if mailer is not None and mail is not None:
        await mailer.send(mail)


@router.get("/auth/features", response_model=FeaturesOut)
async def features(request: Request):
    return FeaturesOut(email_recovery=mailer_of(request) is not None)


@router.post("/auth/forgot-password", status_code=204)
async def forgot_password(
    body: ForgotIn, request: Request, ip: ClientIp, background: BackgroundTasks
):
    mailer = mailer_of(request)
    if mailer is None:
        raise ApiError(404, "email_unavailable", "Email recovery is not set up")
    limits = request.app.state.auth_limits
    # Counted on what was typed, found or not, and the lookup runs after the answer is sent, so
    # neither the status nor the timing tells whether the address is on an account.
    await hit((limits.forgot_ip, ip), (limits.forgot_email, sha256(body.email)))
    background.add_task(_send_reset, mailer, body.email)


async def _send_reset(mailer: Mailer, email: str) -> None:
    try:
        async with new_session() as session:
            user = await session.scalar(
                select(User).where(User.email == email, User.email_confirmed_at.is_not(None))
            )
            if user is None:
                return
            now = utcnow()
            await _void_email_links(session, user.id)
            token = new_opaque_token()
            session.add(
                PasswordReset(
                    user_id=user.id,
                    token_hash=sha256(token),
                    expires_at=now + timedelta(minutes=RESET_MINUTES),
                )
            )
            await session.commit()
            mail = render(
                "reset",
                user.locale,
                to=email,
                user=user.username,
                link=_link(user.locale, "reset-password", token),
                web_url=get_settings().web_url.rstrip("/"),
            )
            audit.info("password reset email user=%s", user.id)
        await mailer.send(mail)
    except Exception as exc:
        # The type only: a database error text can carry the address.
        logging.getLogger("app.mail").error("reset email failed: %s", type(exc).__name__)


@router.put("/me/email", status_code=204)
async def set_email(
    body: SetEmailIn,
    user: CurrentUser,
    session: Session,
    request: Request,
    background: BackgroundTasks,
):
    mailer = mailer_of(request)
    if mailer is None:
        raise ApiError(404, "email_unavailable", "Email recovery is not set up")
    await _check_password(user, body.password, request)
    await hit((request.app.state.auth_limits.email_user, str(user.id)))
    if user.email == body.email and user.email_confirmed_at is not None:
        return
    user.email = body.email
    user.email_confirmed_at = None
    await _void_email_links(session, user.id)
    mail = await start_confirmation(session, user, mailer)
    audit.info("email added user=%s", user.id)
    background.add_task(deliver, mailer, mail)


@router.post("/me/email/resend", status_code=204)
async def resend_confirmation(
    user: CurrentUser, session: Session, request: Request, background: BackgroundTasks
):
    mailer = mailer_of(request)
    if mailer is None:
        raise ApiError(404, "email_unavailable", "Email recovery is not set up")
    if user.email is None or user.email_confirmed_at is not None:
        raise ApiError(409, "nothing_to_confirm", "There is no address waiting for confirmation")
    await hit((request.app.state.auth_limits.email_user, str(user.id)))
    mail = await start_confirmation(session, user, mailer)
    background.add_task(deliver, mailer, mail)


@router.delete("/me/email", status_code=204)
async def remove_email(user: CurrentUser, session: Session):
    user.email = None
    user.email_confirmed_at = None
    await _void_email_links(session, user.id)
    await session.execute(
        update(EmailConfirmation)
        .where(EmailConfirmation.user_id == user.id, EmailConfirmation.used_at.is_(None))
        .values(used_at=utcnow())
    )
    await session.commit()
    audit.info("email removed user=%s", user.id)


@router.post("/auth/email/confirm", status_code=204)
async def confirm_email(body: TokenIn, session: Session, request: Request, ip: ClientIp):
    limiter = request.app.state.auth_limits.reset_ip
    await hit((limiter, ip))
    row = await session.scalar(
        update(EmailConfirmation)
        .where(
            EmailConfirmation.token_hash == sha256(body.token),
            EmailConfirmation.used_at.is_(None),
            EmailConfirmation.expires_at > utcnow(),
        )
        .values(used_at=utcnow())
        .returning(EmailConfirmation)
    )
    user = await session.get(User, row.user_id) if row else None
    # A link for an address the user has since replaced or removed no longer counts.
    if row is None or user is None or user.email != row.email:
        await session.rollback()
        raise ApiError(400, "invalid_confirm_link", "This link is invalid, expired or used")
    user.email_confirmed_at = utcnow()
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            409, "email_taken", "That address already belongs to another account"
        ) from None
    await limiter.forgive(ip)
    audit.info("email confirmed user=%s", user.id)
