# tools/gemini_client.py
# LLMClient — supports Gemini (primary) and Groq (fallback)

import os
import asyncio
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

class LLMClient:
    def _setup_langsmith(self):
        """Configure LangSmith tracing"""
        import os
        if os.getenv("LANGCHAIN_TRACING_V2") == "true":
            try:
                from langsmith import Client
                self.langsmith_client = Client()
                print("[INFO] LangSmith tracing enabled")
            except ImportError:
                print("[WARN] langsmith not installed — pip install langsmith")
                self.langsmith_client = None
        else:
            self.langsmith_client = None

    def __init__(self):
        """Initialize with Groq as primary, Gemini as fallback"""
        self._setup_langsmith()
        self.gemini_key = os.getenv("GEMINI_API_KEY")

        self.groq_key = os.getenv("GROQ_API_KEY")
        self.openrouter_key = os.getenv("OPENROUTER_API_KEY")
        self.provider = None
        self.fallback_providers = []

        # Try Groq FIRST — reliable free tier, fast
        if self.groq_key:
            try:
                from groq import Groq
                self.groq_client = Groq(api_key=self.groq_key)
                self.provider = "groq"
                print("[INFO] LLMClient: Using Groq llama-3.3-70b (primary)")
            except ImportError:
                print("[WARN] groq not installed — run: pip install groq")

        # Gemini as fallback
        if self.gemini_key:
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.gemini_key)
                self.gemini_model = genai.GenerativeModel("gemini-2.0-flash")
                self.fallback_providers.append("gemini")
                print("[INFO] LLMClient: Gemini ready as fallback 1")
            except Exception as e:
                print(f"[WARN] Gemini init failed: {e}")

        # OpenRouter as final fallback
        if self.openrouter_key:
            self.fallback_providers.append("openrouter")
            print("[INFO] LLMClient: OpenRouter ready as fallback 2")

        if not self.provider and self.fallback_providers:
            self.provider = self.fallback_providers.pop(0)

        if not self.provider:
            print("[ERROR] No LLM providers available — add GROQ_API_KEY to .env")

    def _switch_provider(self):
        """Switch to the next available fallback provider"""
        if self.fallback_providers:
            old_provider = self.provider
            self.provider = self.fallback_providers.pop(0)
            print(f"[INFO] LLMClient: Switched from {old_provider} to {self.provider} (fallback)")
            return True
        return False

    async def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        """Generate text with automatic retry and provider switching on rate limits"""
        max_retries = 3
        retry_delays = [5, 10, 20]

        for attempt in range(max_retries):
            try:
                if self.provider == "groq":
                    return await self._groq_generate(system_prompt, user_prompt)
                elif self.provider == "gemini":
                    return await self._gemini_generate(system_prompt, user_prompt)
                elif self.provider == "openrouter":
                    return await self._openrouter_generate(system_prompt, user_prompt)
                else:
                    raise Exception("No LLM provider configured")

            except Exception as e:
                error_str = str(e)
                print(f"[WARN] LLM generation failed with {self.provider}: {e}")

                # If another provider is ready, switch immediately and retry
                if self._switch_provider():
                    print(f"[INFO] Retrying with fallback provider: {self.provider}...")
                    continue

                is_rate_limit = any(x in error_str for x in [
                    "503", "429", "UNAVAILABLE", "rate_limit",
                    "high demand", "quota", "Resource exhausted",
                    "RESOURCE_EXHAUSTED"
                ])

                if is_rate_limit and attempt < max_retries - 1:
                    wait = retry_delays[attempt]
                    print(f"[WARN] {self.provider} rate limited — waiting {wait}s (attempt {attempt+1}/{max_retries})")
                    try:
                        from pipeline_status import PIPELINE_STATUS
                        PIPELINE_STATUS["logs"].append(
                            f"⚠️ {self.provider} rate limited — retrying in {wait}s (attempt {attempt+1}/{max_retries})..."
                        )
                    except Exception:
                        pass
                    await asyncio.sleep(wait)
                else:
                    print(f"[ERROR] LLM generation failed permanently: {e}")
                    if is_rate_limit:
                        raise Exception(f"{self.provider} rate limit reached (daily token quota exceeded). Try again later or switch provider in Settings.")
                    raise

        return ""

    async def _groq_generate(self, system_prompt: str, user_prompt: str) -> str:
        """Call Groq API with LangSmith tracing and metrics tracking"""
        import time
        import asyncio
        from tools.observability import LLMMetricsTracker

        start = time.time()
        loop = asyncio.get_event_loop()

        def sync_call():
            # Use LangSmith run tree if available
            if hasattr(self, 'langsmith_client') and self.langsmith_client:
                from langsmith import traceable

                @traceable(name="groq_llm_call", run_type="llm",
                          metadata={"model": "llama-3.3-70b-versatile", "provider": "groq"})
                def traced_call():
                    return self.groq_client.chat.completions.create(
                        model="llama-3.3-70b-versatile",
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt}
                        ],
                        temperature=0.7,
                        max_tokens=4096
                    )

                return traced_call()
            else:
                return self.groq_client.chat.completions.create(
                    model="llama-3.3-70b-versatile",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=0.7,
                    max_tokens=4096
                )

        try:
            response = await loop.run_in_executor(None, sync_call)
            latency_ms = int((time.time() - start) * 1000)
            tokens = response.usage.total_tokens if hasattr(response, 'usage') else 0

            LLMMetricsTracker.record_call(
                provider="groq",
                model="llama-3.3-70b-versatile",
                success=True,
                latency_ms=latency_ms,
                tokens_used=tokens
            )

            return response.choices[0].message.content

        except Exception as e:
            latency_ms = int((time.time() - start) * 1000)
            LLMMetricsTracker.record_call(
                provider="groq",
                model="llama-3.3-70b-versatile",
                success=False,
                latency_ms=latency_ms,
                error_code="429" if "429" in str(e) else "500",
                error_message=str(e)[:200]
            )
            raise


    async def _gemini_generate(self, system_prompt: str, user_prompt: str) -> str:
        """Call Gemini API"""
        import asyncio
        loop = asyncio.get_event_loop()

        def sync_call():
            response = self.gemini_model.generate_content(
                contents=user_prompt,
                generation_config={"system_instruction": system_prompt}
            )
            return response.text

        return await loop.run_in_executor(None, sync_call)

    async def _openrouter_generate(self, system_prompt: str, user_prompt: str) -> str:
        """Call OpenRouter API"""
        import httpx
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.openrouter_key}",
            "Content-Type": "application/json"
        }
        data = {
            "model": "meta-llama/llama-3.3-70b-instruct",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
        }
        async with httpx.AsyncClient() as client:
            response = await client.post(url, headers=headers, json=data, timeout=30.0)
            response.raise_for_status()
            res_json = response.json()
            return res_json["choices"][0]["message"]["content"]

    def parse_json_response(self, response: str) -> dict:
        """Safely parse JSON from LLM response"""
        import json
        import re

        if not response:
            return {}

        # Remove markdown code blocks if present
        cleaned = re.sub(r'```json\s*', '', response)
        cleaned = re.sub(r'```\s*', '', cleaned)
        cleaned = cleaned.strip()

        # Find JSON object or array in response based on what the content starts with
        if cleaned.startswith('['):
            array_match = re.search(r'\[.*\]', cleaned, re.DOTALL)
            if array_match:
                cleaned = array_match.group()
        else:
            json_match = re.search(r'\{.*\}', cleaned, re.DOTALL)
            if json_match:
                cleaned = json_match.group()

        # Pre-process to escape raw newlines, carriage returns, and tabs inside JSON string literals
        in_string = False
        escaped = False
        result = []
        for char in cleaned:
            if char == '"' and not escaped:
                in_string = not in_string
                result.append(char)
            elif char == '\\' and in_string:
                escaped = not escaped
                result.append(char)
            else:
                if in_string and char == '\n':
                    result.append('\\n')
                elif in_string and char == '\r':
                    result.append('\\r')
                elif in_string and char == '\t':
                    result.append('\\t')
                else:
                    result.append(char)
                escaped = False
        cleaned = "".join(result)

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            print(f"[ERROR] JSON parse failed: {e}")
            print(f"[DEBUG] Raw response: {response[:400]}")
            return {}


# Keep backward compatibility
GeminiClient = LLMClient
