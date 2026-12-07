"""Shared core data shapes used across layers.

``ProblemDetail`` is the RFC 9457 document the exception handlers return
for every failure, so a client parses one shape whether it met a
validation error, a 404, or an uncaught 500. ``errors`` is an RFC 9457
extension carrying per-field validation failures and is omitted on every
status but 422.

``ServicePrincipal`` is the resolved caller identity built from a
validated JWT. It is defined here rather than in ``app.core.security``
so services can accept ``caller: ServicePrincipal`` without importing
FastAPI auth dependencies; the security module re-exports it for routes.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ProblemDetail(BaseModel):
    """RFC 9457 Problem Details response body.

    Returned for all error responses with Content-Type
    application/problem+json.
    """

    type: str = Field(
        default="about:blank",
        description="URI identifying the problem type.",
    )
    title: str = Field(..., description="Short, human-readable summary.")
    status: int = Field(..., description="HTTP status code.")
    detail: str = Field(..., description="Human-readable explanation.")
    instance: str = Field(
        ..., description="URI of the specific occurrence (request path)."
    )
    errors: list[dict[str, Any]] | None = Field(
        default=None,
        description=(
            "Per-field validation errors (RFC 9457 extension). "
            "Only present on 422 responses."
        ),
    )


class ServicePrincipal(BaseModel):
    """Resolved identity of an authenticated calling service.

    Attributes:
        subject: The ``sub`` claim — stable service identifier.
        roles: Normalized app roles from the token.
        claims: Full decoded JWT payload for advanced use.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    subject: str
    roles: list[str] = Field(default_factory=list)
    claims: dict[str, Any] = Field(default_factory=dict)
