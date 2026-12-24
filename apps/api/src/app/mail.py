# ruff: noqa: E501  (message texts read better on one line)
"""Sending email. A `Mailer` is anything with an async `send`; Resend is the first one. With no
API key there is no mailer and the recovery-by-email feature stays off."""

import html
import logging
import uuid
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.config import Settings

log = logging.getLogger("app.mail")


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    html: str
    text: str


class Mailer(Protocol):
    async def send(self, mail: Mail) -> bool:
        """True when the provider accepted the message. Never raises."""
        ...


class ResendMailer:
    URL = "https://api.resend.com/emails"

    def __init__(self, http: httpx.AsyncClient, api_key: str, sender: str) -> None:
        self._http = http
        self._key = api_key
        self._from = sender

    async def send(self, mail: Mail) -> bool:
        try:
            response = await self._http.post(
                self.URL,
                headers={
                    "Authorization": f"Bearer {self._key}",
                    "Idempotency-Key": str(uuid.uuid4()),
                },
                json={
                    "from": self._from,
                    "to": [mail.to],
                    "subject": mail.subject,
                    "html": mail.html,
                    "text": mail.text,
                },
                timeout=10,
            )
        except httpx.HTTPError as exc:
            log.warning("mail not sent, %s", type(exc).__name__)
            return False
        if response.status_code >= 400:
            # 429 is Resend's daily or monthly quota. The address is never logged.
            log.warning("mail refused status=%s", response.status_code)
            return False
        return True


def make_mailer(settings: Settings, http: httpx.AsyncClient) -> Mailer | None:
    if not settings.resend_api_key:
        return None
    return ResendMailer(http, settings.resend_api_key, settings.mail_from)


# --- the messages (pt-BR and English) ---------------------------------------------------------

_TEXT = {
    "reset": {
        "en": dict(
            subject="Reset your Moonroom password",
            heading="Reset your password",
            body="Someone asked to reset the password for the Moonroom account {user}. If that was you, use the button below. The link works once and expires in 30 minutes.",
            button="Choose a new password",
            after="Signing in again will be needed on all your devices after you change it.",
        ),
        "pt": dict(
            subject="Redefina sua senha do Moonroom",
            heading="Redefina sua senha",
            body="Alguém pediu para redefinir a senha da conta {user} no Moonroom. Se foi você, use o botão abaixo. O link funciona uma vez e expira em 30 minutos.",
            button="Escolher nova senha",
            after="Depois de trocar a senha, você precisará entrar de novo em todos os aparelhos.",
        ),
    },
    "confirm": {
        "en": dict(
            subject="Confirm your email for Moonroom",
            heading="Confirm your email",
            body="Confirm that this address belongs to the Moonroom account {user}. After that you can use it to reset your password yourself. The link works once and expires in 24 hours.",
            button="Confirm email",
            after="",
        ),
        "pt": dict(
            subject="Confirme seu email no Moonroom",
            heading="Confirme seu email",
            body="Confirme que este endereço é da conta {user} no Moonroom. Depois disso você poderá usá-lo para redefinir a senha sozinho. O link funciona uma vez e expira em 24 horas.",
            button="Confirmar email",
            after="",
        ),
    },
}
_COMMON = {
    "en": dict(
        fallback="If the button doesn't work, copy this link into your browser:",
        ignore="Didn't ask for this? Ignore this email. Nothing changes unless the link is opened.",
        footer="Moonroom · sent because this address was added to an account",
    ),
    "pt": dict(
        fallback="Se o botão não funcionar, copie este link para o navegador:",
        ignore="Não pediu isso? Ignore este email. Nada muda a menos que o link seja aberto.",
        footer="Moonroom · enviado porque este endereço foi adicionado a uma conta",
    ),
}
# Flat and dark like the site. Inline styles and tables only: mail apps ignore the rest.
_PAGE = (
    '<body style="margin:0;background:#0d0719;padding:24px 8px;font-family:Manrope,Arial,sans-serif;'
    'color:#bcaedb;line-height:1.5"><table role="presentation" align="center" width="100%" '
    'style="max-width:560px;background:#150d26;border:1px solid #2e2150;border-radius:12px">'
    '<tr><td style="padding:32px 28px"><img src="{logo}" alt="Moonroom" height="40" width="166" '
    'style="display:block;height:40px;width:166px;margin-bottom:28px">'
    "<h1 style=\"margin:0 0 16px;font-family:'Instrument Serif',Georgia,serif;font-weight:400;"
    'font-size:34px;line-height:1.1;color:#f0e8ff">{heading}</h1>'
    '<p style="margin:0 0 24px;font-size:16px">{body}</p>'
    '<p style="margin:0 0 24px"><a href="{link}" style="display:inline-block;background:#c9b3ff;'
    "color:#150d26;font-weight:700;font-size:15px;text-decoration:none;border-radius:999px;"
    'padding:13px 28px">{button}</a></p>'
    '<p style="margin:0 0 6px;font-size:14px;color:#a496c4">{fallback}</p>'
    '<p style="margin:0 0 24px;font-size:13px;word-break:break-all"><a href="{link}" '
    'style="color:#c9b3ff">{link}</a></p>'
    '<div style="border-top:1px solid #2e2150;padding-top:20px;font-size:14px;color:#a496c4">'
    '<p style="margin:0 0 8px">{ignore}</p>{after}</div></td></tr></table>'
    '<p style="text-align:center;margin:16px 0 0;font-size:12px;color:#a496c4">{footer}</p></body>'
)


def render(kind: str, locale: str, *, to: str, user: str, link: str, web_url: str) -> Mail:
    """`kind` is "reset" or "confirm". `link` is the full address the button opens."""
    loc = locale if locale in ("pt", "en") else "pt"
    t = {**_TEXT[kind][loc], **_COMMON[loc]}
    body = t["body"].format(user=user)
    esc = html.escape
    page = _PAGE.format(
        logo=esc(f"{web_url}/email/logo.png"),
        heading=esc(t["heading"]),
        body=esc(t["body"]).format(user=f"<b>{esc(user)}</b>"),
        button=esc(t["button"]),
        link=esc(link),
        fallback=esc(t["fallback"]),
        ignore=esc(t["ignore"]),
        after=f'<p style="margin:0">{esc(t["after"])}</p>' if t["after"] else "",
        footer=esc(t["footer"]),
    )
    text = "\n\n".join(
        part
        for part in (t["heading"], body, f"{t['button']}: {link}", t["after"], t["ignore"])
        if part
    )
    return Mail(to=to, subject=t["subject"], html=page, text=text)
