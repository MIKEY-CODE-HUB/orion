"""Request schemas shared by dashboard and Telegram assistant adapters."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from assistant_service import MAX_QUERY
from assistant_supervisor import MAX_STEPS
from research_worker import MAX_SOURCES


class AssistantInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ResearchInput(AssistantInput):
    question: str = Field(min_length=1, max_length=MAX_QUERY)
    public_query: str | None = Field(default=None, min_length=1, max_length=MAX_QUERY)
    source_urls: list[Annotated[str, Field(min_length=1, max_length=2048)]] = Field(
        default_factory=list, max_length=MAX_SOURCES,
    )
    document_ids: list[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]] = Field(
        default_factory=list, max_length=4,
    )


TaskNode = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,31}$")]


class AssistantTaskStep(ResearchInput):
    node: TaskNode
    kind: Literal["research", "documents", "engineering", "deployment", "write"]
    depends_on: list[TaskNode] = Field(default_factory=list, max_length=MAX_STEPS - 1)
    tool: str | None = Field(default=None, max_length=64)
    arguments: dict[str, str] | None = None


class AssistantTaskInput(AssistantInput):
    request_key: str = Field(pattern=r"^[0-9a-f]{32}$")
    steps: list[AssistantTaskStep] = Field(min_length=1, max_length=MAX_STEPS)
