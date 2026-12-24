"""The shape of a recovery email address, shared by the routes that take one."""

import re
from typing import Annotated

from pydantic import AfterValidator, Field

# Plain ASCII only: no quotes, brackets, commas, spaces or angle brackets, so the text can never be
# read as a display name or a list of recipients by a mail provider.
_SHAPE = re.compile(
    r"^[a-z0-9!#$%&'*+/=?^_`{|}~-]+(\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$"
)


def _clean(value: str) -> str:
    value = value.strip().lower()
    if len(value.split("@")[0]) > 64 or not _SHAPE.match(value):
        raise ValueError("not an email address")
    return value


Email = Annotated[str, Field(min_length=3, max_length=254), AfterValidator(_clean)]
