"""Request-scoped correlation ID for sanitized, low-overhead API timings."""
from contextvars import ContextVar


request_id_context: ContextVar[str] = ContextVar("medtek_request_id", default="-")
