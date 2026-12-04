"""Base class of the gate request and response models."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    """Attribute docstrings become field descriptions in the OpenAPI schema (and in the
    generated reference, docs/api-reference.md)."""

    model_config = ConfigDict(use_attribute_docstrings=True)
