
import logging
import sys
import time


def setup_logging(level: str = "INFO") -> None:
    """
    Configure application logging to stdout.

    Safe to call multiple times without adding duplicate handlers.
    """
    root_logger = logging.getLogger()

    log_level = getattr(logging, level.upper(), None)

    if not isinstance(log_level, int):
        raise ValueError(f"Invalid logging level: {level}")

    root_logger.setLevel(log_level)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    formatter.converter = time.gmtime

    handler = next(
        (
            handler
            for handler in root_logger.handlers
            if getattr(handler, "_aqi_stdout_handler", False)
        ),
        None,
    )

    if handler is None:
        handler = logging.StreamHandler(sys.stdout)
        handler._aqi_stdout_handler = True
        root_logger.addHandler(handler)

    handler.setFormatter(formatter)
    handler.setLevel(log_level)
