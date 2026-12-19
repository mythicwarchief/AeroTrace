"""Explicit loopback-only Strands provider. Construction does not run inference."""

from typing import Literal

from pydantic import ConfigDict, Field
from strands.models.ollama import OllamaModel

from .common import Contract


class LocalConfig(Contract):
    model_config = ConfigDict(frozen=True)
    provider: Literal["ollama"] = "ollama"
    model_id: Literal["llama3.2:3b"] = "llama3.2:3b"
    host: Literal["http://localhost:11434", "http://127.0.0.1:11434"] = "http://localhost:11434"
    temperature: float = Field(default=0.1, ge=0, le=1)
    max_tokens: int = Field(default=512, ge=1, le=1024)
    timeout_seconds: float = Field(default=90, gt=0, le=300)
    max_turns: int = Field(default=8, ge=1, le=8)
    max_tools: int = Field(default=6, ge=1, le=6)
    transport_max_tools: int = Field(default=8, ge=1, le=8)
    chief_max_tools: int = Field(default=4, ge=1, le=4)
    max_repairs: int = Field(default=1, ge=0, le=1)


def build_model(config: LocalConfig, schema: dict | None = None) -> OllamaModel:
    config = LocalConfig.model_validate(config.model_dump())
    return OllamaModel(
        host=config.host, model_id=config.model_id, max_tokens=config.max_tokens,
        temperature=config.temperature, options={"num_ctx": 8192},
        ollama_client_args={"timeout": config.timeout_seconds, "follow_redirects": False,
                            "trust_env": False, "headers": {"authorization": "local-only"}},
        additional_args={"format": schema} if schema else {},
    )
