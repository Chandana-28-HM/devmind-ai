import os
from typing import Any

from app.ai.providers import (
    LLMMessage,
    LLMProvider,
    LLMProviderFactory,
    LLMResponse,
    OpenAIProvider,
    AnthropicProvider,
)
from app.ai.mock_provider import MockProvider


class AIBrain:
    def __init__(self):
        self._initialized = False

    def initialize(self) -> None:
        if self._initialized:
            return

        openai_key = os.getenv("OPENAI_API_KEY")
        anthropic_key = os.getenv("ANTHROPIC_API_KEY")

        has_real_provider = False

        if openai_key and openai_key != "your_openai_key_here":
            provider = OpenAIProvider(api_key=openai_key)
            LLMProviderFactory.register("openai", provider)
            LLMProviderFactory.register("default", provider)
            has_real_provider = True

        if anthropic_key and anthropic_key != "your_anthropic_key_here":
            provider = AnthropicProvider(api_key=anthropic_key)
            LLMProviderFactory.register("anthropic", provider)
            if "default" not in LLMProviderFactory._providers:
                LLMProviderFactory.register("default", provider)
            has_real_provider = True

        # Always register mock as fallback for testing
        LLMProviderFactory.register("mock", MockProvider())
        if not has_real_provider:
            LLMProviderFactory.register("default", MockProvider())

        self._initialized = True

    def get_provider(self, name: str | None = None) -> LLMProvider:
        if not self._initialized:
            self.initialize()

        if name:
            provider = LLMProviderFactory.get(name)
            if not provider:
                raise ValueError(f"Provider '{name}' not found")
            return provider

        provider = LLMProviderFactory.get_default()
        if not provider:
            raise RuntimeError(
                "No LLM provider configured. Set OPENAI_API_KEY or ANTHROPIC_API_KEY in .env"
            )
        return provider

    async def chat(
        self,
        messages: list[LLMMessage],
        provider: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        stream: bool = False,
    ) -> LLMResponse | Any:
        llm_provider = self.get_provider(provider)
        return await llm_provider.chat(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=stream,
        )

    def list_providers(self) -> list[str]:
        if not self._initialized:
            self.initialize()
        return list(LLMProviderFactory._providers.keys())


brain = AIBrain()