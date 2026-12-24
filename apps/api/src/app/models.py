import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    String,
    column,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.crypto import EncryptedString
from app.db import Base, TimestampMixin, utcnow

LOCALES = ("pt", "en")


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Stored lower-cased so "Kafka" and "kafka" can't both register.
    username: Mapped[str] = mapped_column(String(32), unique=True)
    password_hash: Mapped[str]
    locale: Mapped[str] = mapped_column(String(5), default="pt")
    show_nsfw: Mapped[bool] = mapped_column(default=True)
    # None means automatic (pt-BR, then English); "off" hides subtitles.
    subtitle_lang: Mapped[str | None] = mapped_column(String(8), default=None)
    # Language manga chapters are listed in by default; None follows the site language.
    manga_lang: Mapped[str | None] = mapped_column(String(8), default=None)
    is_admin: Mapped[bool] = mapped_column(default=False)
    # A preset artwork key, or None. An uploaded picture wins over it when avatar_uploaded.
    avatar_preset: Mapped[str | None] = mapped_column(String(16), default=None)
    avatar_uploaded: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Counts uploads and never goes down, so a new picture always gets a new URL and a cache
    # can't serve an old one.
    avatar_version: Mapped[int] = mapped_column(default=0, server_default="0")
    # False hides what the user is watching from their friends' view of their profile and feed.
    share_activity: Mapped[bool] = mapped_column(default=True, server_default="true")
    # Two-factor login. The secret is stored (encrypted) from the moment enrolment starts;
    # two_factor_at is set once the user proved the app works, and that is what turns it on.
    totp_secret: Mapped[str | None] = mapped_column(EncryptedString, default=None)
    two_factor_at: Mapped[datetime | None] = mapped_column(default=None)
    # The last accepted 30 s step, so a code can't be used twice.
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger, default=None)
    # Optional PIN that TV sessions must enter before they show anything (hashed like a
    # password). Kept on the user for now; a later per-profile PIN would move it.
    pin_hash: Mapped[str | None] = mapped_column(String(255), default=None)
    pin_set_at: Mapped[datetime | None] = mapped_column(default=None)
    # Recovery address, lower-cased. It only receives reset links once email_confirmed_at is set;
    # a confirmed address belongs to one account (partial unique index).
    email: Mapped[str | None] = mapped_column(String(254), default=None)
    email_confirmed_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (
        Index("ix_users_email", "email"),
        Index(
            "uq_users_confirmed_email",
            "email",
            unique=True,
            postgresql_where=text("email_confirmed_at IS NOT NULL"),
        ),
    )


class Invite(TimestampMixin, Base):
    __tablename__ = "invites"

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    used_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    used_at: Mapped[datetime | None]
    expires_at: Mapped[datetime]


class RefreshToken(TimestampMixin, Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # Only a SHA-256 of the token is stored, so a database leak can't be replayed.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    # One login = one family: rotation keeps the family, so a family is a "session" the user can
    # see and revoke. The device details are refreshed on every rotation.
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    started_at: Mapped[datetime]
    user_agent: Mapped[str | None] = mapped_column(String(255))
    ip: Mapped[str | None] = mapped_column(String(64))
    # Signed in through the TV code flow. Such a session needs the owner's PIN (when set).
    is_tv: Mapped[bool] = mapped_column(default=False, server_default="false")


class PasswordReset(TimestampMixin, Base):
    """A one-time link an admin made for a friend who forgot their password. Only a hash of the
    token is stored, like refresh tokens, so a database leak can't be used to take accounts."""

    __tablename__ = "password_resets"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class EmailConfirmation(TimestampMixin, Base):
    """A link sent to an address a user added, to prove they can read it. Only a hash of the
    token is stored. The address is kept here so a later change invalidates older links."""

    __tablename__ = "email_confirmations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(254))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class SessionUnlock(Base):
    """A TV session that entered the PIN, until `unlocked_until`. No row means locked."""

    __tablename__ = "session_unlocks"

    family_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    unlocked_until: Mapped[datetime]


class MalLink(TimestampMixin, Base):
    __tablename__ = "mal_links"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Encrypted at rest with TOKEN_ENCRYPTION_KEY.
    access_token: Mapped[str] = mapped_column(EncryptedString)
    refresh_token: Mapped[str] = mapped_column(EncryptedString)
    expires_at: Mapped[datetime]
    mal_username: Mapped[str | None]
    mal_picture: Mapped[str | None]


class MalOAuthState(TimestampMixin, Base):
    __tablename__ = "mal_oauth_states"

    state: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    verifier: Mapped[str] = mapped_column(String(128))
    # The user's language when linking started, so the callback can send them back to it.
    locale: Mapped[str | None] = mapped_column(String(5))


class WatchProgress(Base):
    """Where a user stopped in one episode. Keyed by MAL anime id, so it is source-agnostic."""

    __tablename__ = "watch_progress"
    __table_args__ = (Index("ix_watch_progress_user_updated", "user_id", "updated_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    anime_id: Mapped[int] = mapped_column(primary_key=True)
    episode: Mapped[int] = mapped_column(primary_key=True)
    position_seconds: Mapped[float] = mapped_column(Float)
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    completed: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class MangaProgress(Base):
    """Where a user stopped in one chapter. Keyed by MAL manga id and the chapter's number as
    the source writes it ("12", "12.5"), so it survives a change of source."""

    __tablename__ = "manga_progress"
    __table_args__ = (Index("ix_manga_progress_user_updated", "user_id", "updated_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    manga_id: Mapped[int] = mapped_column(primary_key=True)
    chapter: Mapped[str] = mapped_column(String(16), primary_key=True)
    # Zero-based page the reader was on, and how many the chapter has.
    page: Mapped[int]
    pages: Mapped[int]
    completed: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class ContinueHidden(Base):
    """A title the user removed from Continue watching. Their watch history is left alone.

    The title comes back once they watch something of it after `hidden_at`."""

    __tablename__ = "continue_hidden"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    anime_id: Mapped[int] = mapped_column(primary_key=True)
    hidden_at: Mapped[datetime] = mapped_column(default=utcnow)


class MangaContinueHidden(Base):
    """A manga the user removed from Continue reading. Their reading history is left alone.

    The title comes back once they read something of it after `hidden_at`."""

    __tablename__ = "manga_continue_hidden"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    manga_id: Mapped[int] = mapped_column(primary_key=True)
    hidden_at: Mapped[datetime] = mapped_column(default=utcnow)


class PlayerPreferences(Base):
    """How a user likes the player. One row per user, created on first save."""

    __tablename__ = "player_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    subtitle_size: Mapped[str] = mapped_column(String(16), default="medium")
    subtitle_color: Mapped[str] = mapped_column(String(16), default="white")
    subtitle_background: Mapped[str] = mapped_column(String(16), default="outline")
    subtitle_position: Mapped[str] = mapped_column(String(16), default="bottom")
    # What the automatic source choice looks for (see app.ranking): "original" audio or the
    # language of a dub, soft subtitles over burned-in ones, and an optional height limit.
    audio_lang: Mapped[str] = mapped_column(
        String(8), default="original", server_default="original"
    )
    prefer_soft_subs: Mapped[bool] = mapped_column(default=True, server_default="true")
    show_skip_buttons: Mapped[bool] = mapped_column(default=True, server_default="true")
    max_resolution: Mapped[int | None] = mapped_column(default=None)


class Friendship(Base):
    """A friend request, which becomes a friendship once the addressee accepts it.

    One row per pair: the unique index below treats (a, b) and (b, a) as the same pair."""

    __tablename__ = "friendships"
    __table_args__ = (
        Index(
            "ix_friendships_pair",
            func.least(column("requester_id"), column("addressee_id")),
            func.greatest(column("requester_id"), column("addressee_id")),
            unique=True,
        ),
    )

    requester_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    addressee_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    accepted: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    accepted_at: Mapped[datetime | None]


class Notification(Base):
    """One entry in a user's bell. Only the facts needed to show it are kept, so it still reads
    right after the thing it was about is gone."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index(
            "ix_notifications_unpushed", "created_at", postgresql_where=text("pushed_at IS NULL")
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # friend_request, friend_accepted, room_invite, new_episode, new_chapter or comment_reply.
    kind: Mapped[str] = mapped_column(String(24))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    anime_id: Mapped[int | None]
    manga_id: Mapped[int | None]
    # The episode, or for a new_chapter the whole chapter number.
    episode: Mapped[int | None]
    title: Mapped[str | None] = mapped_column(String(300))
    room_code: Mapped[str | None] = mapped_column(String(16))
    # For a comment_reply: the chapter (manga), the comment replied to and the reply's start.
    chapter: Mapped[str | None] = mapped_column(String(16))
    comment_id: Mapped[uuid.UUID | None]
    # The reply itself: deleting it (or its comment) takes the notice with it.
    reply_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("title_comments.id", ondelete="CASCADE"), index=True
    )
    excerpt: Mapped[str | None] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    read_at: Mapped[datetime | None]
    # When it was handed to the phone-push sender (or skipped); None means not looked at yet.
    pushed_at: Mapped[datetime | None]


class PushSubscription(Base):
    """One browser or installed app that agreed to receive phone notifications. The endpoint is
    the push service's address for it; the two keys let only that device read the message."""

    __tablename__ = "push_subscriptions"
    __table_args__ = (Index("ix_push_subscriptions_user", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    endpoint: Mapped[str] = mapped_column(String(1024), unique=True)
    p256dh: Mapped[str] = mapped_column(String(128))
    auth: Mapped[str] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    # Pushes in a row the push service did not take; the subscription is dropped after a few.
    failures: Mapped[int] = mapped_column(default=0, server_default="0")


class NotificationMute(Base):
    """A kind of notification the user turned off."""

    __tablename__ = "notification_mutes"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(24), primary_key=True)


class EpisodeSeen(Base):
    """The newest episode a video source had for an airing title when it was last checked."""

    __tablename__ = "episode_seen"

    anime_id: Mapped[int] = mapped_column(primary_key=True)
    latest_episode: Mapped[int]
    checked_at: Mapped[datetime] = mapped_column(default=utcnow)


class MangaChapterSeen(Base):
    """The newest chapter a manga source had for a publishing title when it was last checked."""

    __tablename__ = "manga_chapter_seen"

    manga_id: Mapped[int] = mapped_column(primary_key=True)
    latest_chapter: Mapped[int]
    checked_at: Mapped[datetime] = mapped_column(default=utcnow)


class SourceChoice(Base):
    """The source and sub/dub a user picked in the player for one title, so it plays from
    there next time. Only explicit picks are kept, never a fallback that happened to answer."""

    __tablename__ = "source_choices"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    anime_id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40))
    lang: Mapped[str] = mapped_column(String(3))
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class BackupCode(TimestampMixin, Base):
    """A one-time code that replaces an authenticator code. Only a hash is stored."""

    __tablename__ = "backup_codes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    code_hash: Mapped[str] = mapped_column(String(64))
    used_at: Mapped[datetime | None]


class TrustedDevice(TimestampMixin, Base):
    """A browser that skips the second step until `expires_at`. Only a hash of its token is
    stored, like refresh tokens."""

    __tablename__ = "trusted_devices"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]


class DeviceLogin(TimestampMixin, Base):
    """A TV asking to be signed in: it shows `user_code` and polls with its own secret until a
    signed-in phone approves. Only hashes of both are stored; each row signs in once."""

    __tablename__ = "device_logins"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # The secret only the TV holds, and the short code the person types or scans.
    device_hash: Mapped[str] = mapped_column(String(64), unique=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(index=True)
    # What is asking: "tv", or "kindle" (an e-reader running the MoonRoom add-on for KOReader).
    # The phone names it, and only a TV's session starts locked behind the TV PIN.
    kind: Mapped[str] = mapped_column(String(16), default="tv", server_default="tv")
    # The TV's browser and address, shown on the phone and stored with the session.
    user_agent: Mapped[str | None] = mapped_column(String(255), default=None)
    ip: Mapped[str | None] = mapped_column(String(64), default=None)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), default=None
    )
    approved_at: Mapped[datetime | None] = mapped_column(default=None)
    denied_at: Mapped[datetime | None] = mapped_column(default=None)
    used_at: Mapped[datetime | None] = mapped_column(default=None)


class TitleComment(Base):
    """A comment on an anime or a manga. Only its author and the author's friends see it."""

    __tablename__ = "title_comments"
    __table_args__ = (
        CheckConstraint(
            "(anime_id IS NULL) <> (manga_id IS NULL)", name="ck_title_comments_one_title"
        ),
        CheckConstraint(
            "episode IS NULL OR anime_id IS NOT NULL", name="ck_title_comments_episode_anime"
        ),
        CheckConstraint(
            "chapter IS NULL OR manga_id IS NOT NULL", name="ck_title_comments_chapter_manga"
        ),
        Index("ix_title_comments_anime_created", "anime_id", "created_at"),
        Index("ix_title_comments_manga_created", "manga_id", "created_at"),
        Index("ix_title_comments_parent", "parent_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    anime_id: Mapped[int | None]
    manga_id: Mapped[int | None]
    # Set for a comment on one episode or chapter; both None for one on the whole title.
    episode: Mapped[int | None]
    chapter: Mapped[str | None] = mapped_column(String(16))
    # A reply points at the comment it answers and copies its title, episode and chapter.
    # Replies go one level deep.
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("title_comments.id", ondelete="CASCADE")
    )
    body: Mapped[str] = mapped_column(String(1000))
    spoiler: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    edited_at: Mapped[datetime | None]


class CommentReaction(Base):
    """One person's reaction to a comment. Someone can leave several different ones."""

    __tablename__ = "comment_reactions"

    comment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("title_comments.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # heart, laugh, wow, cry, fire or clap.
    kind: Mapped[str] = mapped_column(String(8), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Chat(Base):
    """A conversation in Messages: one between two friends (`direct`) or a small group."""

    __tablename__ = "chats"
    __table_args__ = (
        CheckConstraint("kind IN ('direct', 'group')", name="ck_chats_kind"),
        CheckConstraint("(kind = 'direct') = (direct_key IS NOT NULL)", name="ck_chats_direct_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(8))
    # The two member ids, smaller first, so a pair of friends has one direct chat at most.
    direct_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    # Groups only; None until someone names it (the members' names are shown instead).
    name: Mapped[str | None] = mapped_column(String(60))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    # When its newest message was sent (or when it was made), for ordering the list.
    last_message_at: Mapped[datetime] = mapped_column(default=utcnow)


class ChatMember(Base):
    """Someone in a chat, how far they have read and whether they muted it."""

    __tablename__ = "chat_members"

    chat_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chats.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    joined_at: Mapped[datetime] = mapped_column(default=utcnow)
    # Messages sent after this are unread for them.
    last_read_at: Mapped[datetime] = mapped_column(default=utcnow)
    # A muted chat sends no phone notification and doesn't count on the Messages icon.
    muted: Mapped[bool] = mapped_column(default=False, server_default="false")


class ChatMessage(Base):
    """A message: text, a shared title (or one of its episodes or chapters), or both.

    A share keeps the title's name and art as they were when sent, so the card still reads
    right when MyAnimeList can't answer."""

    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("ix_chat_messages_chat_created", "chat_id", "created_at"),
        CheckConstraint(
            "body IS NOT NULL OR anime_id IS NOT NULL OR manga_id IS NOT NULL",
            name="ck_chat_messages_not_empty",
        ),
        CheckConstraint("anime_id IS NULL OR manga_id IS NULL", name="ck_chat_messages_one_title"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    chat_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    body: Mapped[str | None] = mapped_column(String(2000))
    anime_id: Mapped[int | None]
    manga_id: Mapped[int | None]
    episode: Mapped[int | None]
    chapter: Mapped[str | None] = mapped_column(String(16))
    share_title: Mapped[str | None] = mapped_column(String(300))
    # A wide picture (episode still or title fanart) and the poster; either may be missing.
    share_image: Mapped[str | None] = mapped_column(String(500))
    share_poster: Mapped[str | None] = mapped_column(String(500))
    # Adult titles show without art to people who hide adult titles.
    share_adult: Mapped[bool] = mapped_column(default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
