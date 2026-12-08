"""Keeps access tokens out of server logs.

The live WebSocket receives its token as ``?token=`` (browsers cannot set headers on
WebSockets), and uvicorn logs the full path of every request. This filter masks the value.
"""

import logging
import re

_TOKEN = re.compile(r"(token=)[^&\s\"]+")


def redact(value: object) -> object:
    return _TOKEN.sub(r"\1***", value) if isinstance(value, str) else value


class RedactTokens(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(redact(arg) for arg in record.args)
        record.msg = redact(record.msg)
        return True


def install() -> None:
    for name in ("uvicorn.access", "uvicorn.error"):
        logging.getLogger(name).addFilter(RedactTokens())
