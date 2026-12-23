"""Log format and levels."""

import logging
import logging.config


def setup_logging(level: str = "info") -> None:
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "default": {
                    "format": "%(asctime)s %(levelname)s [%(name)s] %(message)s",
                }
            },
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "default",
                }
            },
            "loggers": {
                # Jobs log their own results; without this every run adds two lines.
                "apscheduler.executors": {"level": "WARNING"},
                # Logs every address it opens, including the API keys in them.
                "httpx": {"level": "WARNING"},
            },
            "root": {"level": level.upper(), "handlers": ["console"]},
        }
    )
