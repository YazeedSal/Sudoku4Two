import logging
import traceback

log = logging.getLogger(__name__)


def log_failure(what: str, error: BaseException) -> None:
    """Without the exception's message, which could quote what a client sent."""
    trace = "".join(traceback.format_tb(error.__traceback__))
    log.error("%s: %s\n%s", what, type(error).__name__, trace)
