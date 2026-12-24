import re
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db import utcnow
from app.main import app as fastapi_app
from app.models import EmailConfirmation, PasswordReset, User
from tests.conftest import make_user


class FakeMailer:
    def __init__(self):
        self.sent = []

    async def send(self, mail):
        self.sent.append(mail)
        return True

    def token(self, index=-1):
        match = re.search(r"#([\w-]+)", self.sent[index].text)
        assert match is not None
        return match.group(1)


@pytest.fixture
def mailer(client):
    fake = FakeMailer()
    fastapi_app.state.mailer = fake
    yield fake
    fastapi_app.state.mailer = None


async def add_email(client, headers, email="lara@example.com"):
    return await client.put(
        "/me/email", json={"email": email, "password": "password123"}, headers=headers
    )


async def confirmed_friend(client, session, mailer, email="lara@example.com", name="friend"):
    user, headers = await make_user(session, name)
    assert (await add_email(client, headers, email)).status_code == 204
    r = await client.post("/auth/email/confirm", json={"token": mailer.token()})
    assert r.status_code == 204
    return user, headers


async def test_the_feature_is_off_without_a_mailer(client, session):
    _, headers = await make_user(session)
    assert (await client.get("/auth/features")).json() == {"email_recovery": False}
    assert (await add_email(client, headers)).status_code == 404
    r = await client.post("/auth/forgot-password", json={"email": "a@b.co"})
    assert r.status_code == 404


async def test_features_turn_on_with_a_mailer(client, mailer):
    assert (await client.get("/auth/features")).json() == {"email_recovery": True}


async def test_adding_an_email_needs_the_password_and_a_confirmation(client, session, mailer):
    user, headers = await make_user(session)
    r = await client.put(
        "/me/email", json={"email": "Lara@Example.com ", "password": "wrong"}, headers=headers
    )
    assert r.status_code == 403
    assert (await add_email(client, headers, " Lara@Example.com ")).status_code == 204
    me = (await client.get("/me", headers=headers)).json()
    assert (me["email"], me["email_confirmed"]) == ("lara@example.com", False)
    assert [m.to for m in mailer.sent] == ["lara@example.com"]
    assert "Confirm" in mailer.sent[0].subject or "Confirme" in mailer.sent[0].subject
    await client.post("/auth/email/confirm", json={"token": mailer.token()})
    me = (await client.get("/me", headers=headers)).json()
    assert me["email_confirmed"] is True


async def test_a_bad_address_is_refused(client, session, mailer):
    _, headers = await make_user(session)
    bad_ones = (
        "nope", "a@b", "a b@c.de", "@x.com", "x<victim@x.com>", "a,b@c.com", 'a"b@c.com',
        "a;b@c.com", "(a)b@c.com", "a[b]@c.com", "a\\b@c.com", "a@-c.com",
        "a..b@c.com", "a@c_d.com", "a@c.com,d@e.com",
    )  # fmt: skip
    for bad in bad_ones:
        assert (await add_email(client, headers, bad)).status_code == 422


async def test_an_unconfirmed_address_gets_no_reset_link(client, session, mailer):
    _, headers = await make_user(session)
    await add_email(client, headers)
    mailer.sent.clear()
    r = await client.post("/auth/forgot-password", json={"email": "lara@example.com"})
    assert r.status_code == 204
    assert mailer.sent == []


async def test_forgot_password_answers_the_same_for_known_and_unknown(client, session, mailer):
    await confirmed_friend(client, session, mailer)
    mailer.sent.clear()
    known = await client.post("/auth/forgot-password", json={"email": "LARA@example.com"})
    unknown = await client.post("/auth/forgot-password", json={"email": "ghost@example.com"})
    assert (known.status_code, known.content) == (unknown.status_code, unknown.content)
    assert [m.to for m in mailer.sent] == ["lara@example.com"]


async def test_the_whole_recovery_works_and_the_link_is_single_use(client, session, mailer):
    user, headers = await confirmed_friend(client, session, mailer)
    mailer.sent.clear()
    await client.post("/auth/forgot-password", json={"email": "lara@example.com"})
    token = mailer.token()
    row = (await session.scalars(select(PasswordReset))).one()
    assert timedelta(minutes=29) < row.expires_at - utcnow() <= timedelta(minutes=30)
    body = {"token": token, "new_password": "brand-new-pass"}
    assert (await client.post("/auth/password-reset", json=body)).status_code == 204
    assert (await client.post("/auth/password-reset", json=body)).status_code == 400
    assert (await client.get("/me", headers=headers)).status_code == 401
    r = await client.post("/auth/login", json={"username": "friend", "password": "brand-new-pass"})
    assert r.status_code == 200


async def test_a_new_forgot_request_replaces_the_old_link(client, session, mailer):
    await confirmed_friend(client, session, mailer)
    mailer.sent.clear()
    await client.post("/auth/forgot-password", json={"email": "lara@example.com"})
    await client.post("/auth/forgot-password", json={"email": "lara@example.com"})
    old, new = mailer.token(0), mailer.token(1)
    body = {"new_password": "brand-new-pass"}
    assert (
        await client.post("/auth/password-reset", json={"token": old, **body})
    ).status_code == 400
    assert (
        await client.post("/auth/password-reset", json={"token": new, **body})
    ).status_code == 204


async def test_forgot_password_is_limited_per_email_and_per_address(client, session, mailer):
    for _ in range(3):
        assert (
            await client.post("/auth/forgot-password", json={"email": "a@b.co"})
        ).status_code == 204
    assert (await client.post("/auth/forgot-password", json={"email": "a@b.co"})).status_code == 429
    for i in range(4):
        r = await client.post("/auth/forgot-password", json={"email": f"x{i}@b.co"})
        assert r.status_code == 204


async def test_a_confirmed_address_belongs_to_one_account(client, session, mailer):
    await confirmed_friend(client, session, mailer, name="first")
    _, headers = await make_user(session, "second")
    await add_email(client, headers)
    r = await client.post("/auth/email/confirm", json={"token": mailer.token()})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "email_taken")
    me = (await client.get("/me", headers=headers)).json()
    assert me["email_confirmed"] is False


async def test_changing_the_address_voids_the_old_link_and_the_confirmation(
    client, session, mailer
):
    _, headers = await make_user(session)
    await add_email(client, headers, "old@example.com")
    old = mailer.token()
    await add_email(client, headers, "new@example.com")
    r = await client.post("/auth/email/confirm", json={"token": old})
    assert r.status_code == 400
    await client.post("/auth/email/confirm", json={"token": mailer.token()})
    me = (await client.get("/me", headers=headers)).json()
    assert (me["email"], me["email_confirmed"]) == ("new@example.com", True)
    # The old address no longer gets reset links.
    mailer.sent.clear()
    await client.post("/auth/forgot-password", json={"email": "old@example.com"})
    assert mailer.sent == []


async def test_an_expired_confirmation_is_refused(client, session, mailer):
    _, headers = await make_user(session)
    await add_email(client, headers)
    row = (await session.scalars(select(EmailConfirmation))).one()
    row.expires_at = utcnow() - timedelta(seconds=1)
    await session.commit()
    r = await client.post("/auth/email/confirm", json={"token": mailer.token()})
    assert r.status_code == 400


async def test_resend_and_remove(client, session, mailer):
    _, headers = await make_user(session)
    assert (await client.post("/me/email/resend", headers=headers)).status_code == 409
    await add_email(client, headers)
    assert (await client.post("/me/email/resend", headers=headers)).status_code == 204
    assert len(mailer.sent) == 2
    assert (await client.delete("/me/email", headers=headers)).status_code == 204
    me = (await client.get("/me", headers=headers)).json()
    assert (me["email"], me["email_confirmed"]) == (None, False)
    r = await client.post("/auth/email/confirm", json={"token": mailer.token()})
    assert r.status_code == 400


async def test_register_with_an_email_sends_a_confirmation(client, session, mailer, invite_code):
    r = await client.post(
        "/auth/register",
        json={
            "username": "newbie",
            "password": "password123",
            "invite_code": invite_code,
            "email": "New@Example.com",
        },
    )
    assert r.status_code == 201
    assert [m.to for m in mailer.sent] == ["new@example.com"]
    user = (await session.scalars(select(User).where(User.username == "newbie"))).one()
    assert user.email == "new@example.com" and user.email_confirmed_at is None


async def test_register_ignores_an_email_when_the_feature_is_off(client, session, invite_code):
    r = await client.post(
        "/auth/register",
        json={
            "username": "newbie",
            "password": "password123",
            "invite_code": invite_code,
            "email": "new@example.com",
        },
    )
    assert r.status_code == 201
    user = (await session.scalars(select(User).where(User.username == "newbie"))).one()
    assert user.email is None


def test_the_mail_escapes_names_and_has_a_text_part():
    from app.mail import render

    mail = render(
        "reset",
        "en",
        to="a@b.co",
        user="<script>",
        link="https://moonroom.stream/en/reset-password#abc",
        web_url="https://moonroom.stream",
    )
    assert "<script>" not in mail.html and "&lt;script&gt;" in mail.html
    assert "https://moonroom.stream/en/reset-password#abc" in mail.text
    assert "30 minutes" in mail.text
    pt = render("confirm", "pt", to="a@b.co", user="x", link="https://x/y#z", web_url="https://x")
    assert "Confirme" in pt.subject and "24 horas" in pt.text


async def test_resend_mailer_posts_to_resend_and_survives_failures():
    import httpx
    import respx

    from app.mail import Mail, ResendMailer

    mail = Mail(to="a@b.co", subject="s", html="<p>h</p>", text="t")
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post("https://api.resend.com/emails").respond(200, json={"id": "1"})
        sender = ResendMailer(http, "re_key", "Moonroom <no-reply@mail.moonroom.stream>")
        assert await sender.send(mail) is True
        request = route.calls.last.request
        assert request.headers["authorization"] == "Bearer re_key"
        assert request.headers["idempotency-key"]
        assert b"no-reply@mail.moonroom.stream" in request.content
        respx.post("https://api.resend.com/emails").respond(429, json={"name": "quota"})
        assert await sender.send(mail) is False
        respx.post("https://api.resend.com/emails").mock(side_effect=httpx.ConnectError("x"))
        assert await sender.send(mail) is False


async def test_forgot_password_leaves_an_admin_link_alone_and_changes_void_email_links(
    client, session, mailer
):
    user, headers = await confirmed_friend(client, session, mailer)
    _, admin = await make_user(session, "owner", admin=True)
    made = await client.post(f"/admin/users/{user.id}/password-reset", json={}, headers=admin)
    admin_token = made.json()["token"]
    mailer.sent.clear()
    await client.post("/auth/forgot-password", json={"email": "lara@example.com"})
    email_token = mailer.token()
    body = {"new_password": "brand-new-pass"}
    # Changing the address voids the email-made link but not the admin's.
    await add_email(client, headers, "other@example.com")
    assert (
        await client.post("/auth/password-reset/check", json={"token": email_token})
    ).status_code == 400
    assert (
        await client.post("/auth/password-reset", json={"token": admin_token, **body})
    ).status_code == 204
