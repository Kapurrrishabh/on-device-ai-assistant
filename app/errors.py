"""Errors that carry a message a non-technical user can act on."""


class AssistantError(Exception):
    """Base class. `str(error)` is always safe to show in the interface."""

    code = "error"


class DocumentError(AssistantError):
    code = "document"


class ModelUnavailable(AssistantError):
    code = "model_unavailable"


class ModelNotAllowed(AssistantError):
    code = "model_not_allowed"


class ModelTimeout(AssistantError):
    code = "model_timeout"


class EmbeddingError(AssistantError):
    code = "embedding"


class NotReady(AssistantError):
    code = "not_ready"
