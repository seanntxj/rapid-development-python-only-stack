"""The shared OpenAI-compatible client. Created once per app in `main.lifespan`."""

from typing import Annotated

from fastapi import Depends, Request
from openai import AsyncOpenAI


def get_llm(request: Request) -> AsyncOpenAI:
    return request.app.state.llm


LLM = Annotated[AsyncOpenAI, Depends(get_llm)]
