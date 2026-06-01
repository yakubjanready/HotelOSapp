"""Centralized logging configuration for HotelOS.

Every service and library obtains its logger through :func:`get_logger`, so the
whole system shares one format (module name, timestamp, level). Logging is
configured exactly once, the first time a logger is requested.

Example::

    from common.logging_config import get_logger

    LOGGER = get_logger(__name__)
    LOGGER.info("Service started")
"""

import logging

from common.constants import LOG_FORMAT

_configured = False


def configure_logging(level=logging.INFO):
    """Install the shared log format on the root logger, only once."""
    global _configured
    if not _configured:
        logging.basicConfig(level=level, format=LOG_FORMAT)
        _configured = True


def get_logger(name):
    """Return a named logger, ensuring logging has been configured first."""
    configure_logging()
    return logging.getLogger(name)
