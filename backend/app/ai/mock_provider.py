import asyncio
from typing import Any, AsyncGenerator

from app.ai.providers import LLMMessage, LLMProvider, LLMResponse


class MockProvider(LLMProvider):
    def __init__(self):
        pass

    async def chat(
        self,
        messages: list[LLMMessage],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        stream: bool = False,
    ) -> LLMResponse | AsyncGenerator[str, None]:
        last_msg = messages[-1].content if messages else ""
        
        responses = {
            "hello": "Hello! I'm DevMind AI, your software engineering assistant. How can I help you with your project today?",
            "hii": "Hi there! What would you like me to help you with?",
            "hi": "Hi! I'm ready to assist with coding, debugging, reviews, or testing.",
        }
        
        response_text = responses.get(
            last_msg.lower().strip(),
            f"I understand you said: '{last_msg}'. This is a mock response. Configure OPENAI_API_KEY or ANTHROPIC_API_KEY in .env for real AI responses."
        )

        if stream:
            return self._stream_response(response_text)
        
        return LLMResponse(
            content=response_text,
            model="mock",
            usage={"prompt_tokens": 10, "completion_tokens": 20},
        )

    async def _stream_response(self, text: str) -> AsyncGenerator[str, None]:
        for word in text.split():
            yield word + " "
            await asyncio.sleep(0.05)

    def get_model_name(self) -> str:
        return "mock"