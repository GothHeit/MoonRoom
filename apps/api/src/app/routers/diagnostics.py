"""Playback reports from the TV player for titles in the local library, written to the API log.
A TV has no console to look at, so this is how to see whether its connection keeps up with a
film: buffer, bandwidth, which copy is playing and how often it stopped. Nothing is stored."""

import logging
from typing import Annotated

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field, StringConstraints

from app.deps import CurrentUser, throttle

router = APIRouter(prefix="/tv", tags=["tv"])
logger = logging.getLogger("app.tv_playback")
# Uvicorn only sets up its own loggers, so INFO lines from the app would go nowhere: give these
# reports their own line on the API's output.
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    # Printed once, by its own handler, even where the root logger has one too.
    logger.propagate = False

ErrorName = Annotated[str, StringConstraints(max_length=40, pattern=r"^\w+$")]


class TvPlaybackIn(BaseModel):
    anime_id: int = Field(ge=0)
    # Seconds into the title, and buffered ahead of that.
    position_s: float = Field(ge=0, le=10**6)
    ahead_s: float = Field(ge=0, le=10**5)
    # The playing copy's average bitrate, and what the player thinks the connection can carry.
    copy_mbps: float = Field(ge=0, le=10**5)
    bandwidth_mbps: float = Field(ge=0, le=10**6)
    # Since the last report: times playback ran dry, and for how long.
    stalls: int = Field(ge=0, le=10**4)
    stalled_s: float = Field(ge=0, le=10**5)
    dropped_frames: int = Field(ge=0)
    # Player errors since the last report, by hls.js name.
    errors: dict[ErrorName, Annotated[int, Field(ge=0, le=10**6)]] = Field(
        default_factory=dict, max_length=12
    )


@router.post("/playback", status_code=204, dependencies=[throttle("tv_playback")])
async def tv_playback(body: TvPlaybackIn, user: CurrentUser) -> Response:
    logger.info(
        "tv playback title=%d at=%.0fs ahead=%.1fs copy=%.1fMbps bandwidth=%.1fMbps "
        "stalls=%d stalled=%.1fs dropped=%d errors=%s",
        body.anime_id,
        body.position_s,
        body.ahead_s,
        body.copy_mbps,
        body.bandwidth_mbps,
        body.stalls,
        body.stalled_s,
        body.dropped_frames,
        ",".join(f"{k}={v}" for k, v in sorted(body.errors.items())) or "-",
    )
    return Response(status_code=204)
