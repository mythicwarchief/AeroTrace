"""OpenAQ ingestion adapters."""

from .client import (
    OpenAQAuthenticationError,
    OpenAQClient,
    OpenAQConfigurationError,
    OpenAQError,
    OpenAQNotFoundError,
    OpenAQRateLimitError,
    OpenAQRequestError,
    OpenAQResponseError,
    OpenAQServerError,
    PageResult,
)
from .ingestion import IngestionError, OpenAQIngestion

__all__ = [
    "IngestionError",
    "OpenAQAuthenticationError",
    "OpenAQClient",
    "OpenAQConfigurationError",
    "OpenAQError",
    "OpenAQIngestion",
    "OpenAQNotFoundError",
    "OpenAQRateLimitError",
    "OpenAQRequestError",
    "OpenAQResponseError",
    "OpenAQServerError",
    "PageResult",
]
