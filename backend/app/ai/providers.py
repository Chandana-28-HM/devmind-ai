from abc import ABC, abstractmethod
from typing import Any, AsyncGenerator

from openai import AsyncOpenAI
from anthropic import AsyncAnthropic
from pydantic import BaseModel, Field


class LLMMessage(BaseModel):
    role: str
    content: str


class LLMResponse(BaseModel):
    content: str
    model: str
    usage: dict[str, Any] | None = None


class LLMProvider(ABC):
    @abstractmethod
    async def chat(
        self,
        messages: list[LLMMessage],
        model: str,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        stream: bool = False,
    ) -> LLMResponse | AsyncGenerator[str, None]:
        pass

    @abstractmethod
    def get_model_name(self) -> str:
        pass


class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str, default_model: str = "gpt-4o-mini"):
        self.client = AsyncOpenAI(api_key=api_key)
        self.default_model = default_model

    async def chat(
        self,
        messages: list[LLMMessage],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        stream: bool = False,
    ) -> LLMResponse | AsyncGenerator[str, None]:
        model = model or self.default_model
        formatted_messages = [{"role": m.role, "content": m.content} for m in messages]

        if stream:
            return self._stream_chat(formatted_messages, model, temperature, max_tokens)

        response = await self.client.chat.completions.create(
            model=model,
            messages=formatted_messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return LLMResponse(
            content=response.choices[0].message.content or "",
            model=response.model,
            usage=response.usage.model_dump() if response.usage else None,
        )

    async def _stream_chat(
        self,
        messages: list[dict],
        model: str,
        temperature: float,
        max_tokens: int | None,
    ) -> AsyncGenerator[str, None]:
        stream = await self.client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        async for chunk in stream:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def get_model_name(self) -> str:
        return f"openai/{self.default_model}"


class AnthropicProvider(LLMProvider):
    def __init__(self, api_key: str, default_model: str = "claude-3-5-sonnet-20241022"):
        self.client = AsyncAnthropic(api_key=api_key)
        self.default_model = default_model

    async def chat(
        self,
        messages: list[LLMMessage],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        stream: bool = False,
    ) -> LLMResponse | AsyncGenerator[str, None]:
        model = model or self.default_model
        formatted_messages = [
            {"role": m.role, "content": m.content}
            for m in messages
            if m.role != "system"
        ]
        system_prompt = next(
            (m.content for m in messages if m.role == "system"),
            None,
        )

        if stream:
            return self._stream_chat(formatted_messages, model, temperature, max_tokens, system_prompt)

        response = await self.client.messages.create(
            model=model,
            messages=formatted_messages,
            system=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens or 4096,
        )
        return LLMResponse(
            content=response.content[0].text if response.content else "",
            model=response.model,
            usage={
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            },
        )

    async def _stream_chat(
        self,
        messages: list[dict],
        model: str,
        temperature: float,
        max_tokens: int | None,
        system_prompt: str | None,
    ) -> AsyncGenerator[str, None]:
        stream = await self.client.messages.create(
            model=model,
            messages=messages,
            system=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens or 4096,
            stream=True,
        )
        async for chunk in stream:
            if chunk.type == "content_block_delta" and chunk.delta.text:
                yield chunk.delta.text

    def get_model_name(self) -> str:
        return f"anthropic/{self.default_model}"


class LLMProviderFactory:
    _providers: dict[str, LLMProvider] = {}

    @classmethod
    def register(cls, name: str, provider: LLMProvider) -> None:
        cls._providers[name] = provider

    @classmethod
    def get(cls, name: str) -> LLMProvider | None:
        return cls._providers.get(name)

    @classmethod
    def get_default(cls) -> LLMProvider | None:
        if "default" in cls._providers:
            return cls._providers["default"]
        return next(iter(cls._providers.values())) if cls._providers else None