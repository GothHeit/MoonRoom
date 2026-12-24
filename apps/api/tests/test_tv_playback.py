import logging

from tests.conftest import make_user

REPORT = {
    "anime_id": 2000000001,
    "position_s": 4260,
    "ahead_s": 3.5,
    "copy_mbps": 24.7,
    "bandwidth_mbps": 18,
    "stalls": 2,
    "stalled_s": 6.25,
    "dropped_frames": 0,
    "errors": {"bufferStalledError": 2},
}


async def test_tv_playback_is_logged_without_the_name(client, session, caplog):
    assert (await client.post("/tv/playback", json=REPORT)).status_code == 401
    _, headers = await make_user(session, "kafka")
    logger = logging.getLogger("app.tv_playback")
    # The test run's migrations switch off loggers made before them.
    logger.disabled = False
    logger.addHandler(caplog.handler)
    try:
        r = await client.post("/tv/playback", json=REPORT, headers=headers)
    finally:
        logger.removeHandler(caplog.handler)
    assert r.status_code == 204
    line = caplog.records[-1].getMessage()
    assert "ahead=3.5s copy=24.7Mbps bandwidth=18.0Mbps stalls=2" in line
    assert "errors=bufferStalledError=2" in line and "kafka" not in line


async def test_tv_playback_rejects_odd_error_names(client, session):
    _, headers = await make_user(session, "kafka")
    for name in ("x\nfake log line", "x\n", "a b"):
        body = REPORT | {"errors": {name: 1}}
        assert (await client.post("/tv/playback", json=body, headers=headers)).status_code == 422
