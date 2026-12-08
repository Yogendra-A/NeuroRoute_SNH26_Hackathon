"""Provider-independent model management with lazy init, retries, and budget tracking."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import Callable

from neuroroute.config import DEFAULT_TIER_PRICING, MODEL_PRICING_PER_1M, Settings
from neuroroute.schemas import ComputationalBudget, ModelRequest, ModelResponse, ModelTier

logger = logging.getLogger(__name__)


def estimate_cost_usd(
    model_id: str,
    tier: ModelTier,
    input_tokens: int,
    output_tokens: int,
) -> float:
    """Estimate inference cost in USD from token counts and reference pricing."""
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(
        model_id,
        DEFAULT_TIER_PRICING[tier.value],
    )
    cost = (input_tokens / 1_000_000.0) * in_rate + (output_tokens / 1_000_000.0) * out_rate
    return round(cost, 8)


def _approx_tokens(text: str) -> int:
    """Approximate token count when a provider omits usage metadata."""
    if not text:
        return 0
    return max(1, len(text.split()) + len(text) // 16)


class BudgetTracker:
    """Mutable execution budget tracker shared across a single pipeline run."""

    def __init__(self, budget: ComputationalBudget) -> None:
        self.budget = budget
        self.model_calls: int = 0
        self.input_tokens: int = 0
        self.output_tokens: int = 0
        self.escalations: int = 0
        self.start_time = time.perf_counter()

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self.start_time) * 1000.0

    def can_call_model(self) -> tuple[bool, str | None]:
        if self.model_calls >= self.budget.max_model_calls:
            return False, f"Model call budget exhausted ({self.model_calls}/{self.budget.max_model_calls})."
        if self.total_tokens >= self.budget.max_tokens:
            return False, f"Token budget exhausted ({self.total_tokens}/{self.budget.max_tokens})."
        if self.elapsed_ms >= self.budget.max_latency_ms:
            return False, f"Latency budget exhausted ({self.elapsed_ms:.1f}ms >= {self.budget.max_latency_ms}ms)."
        return True, None

    def can_escalate(self) -> tuple[bool, str | None]:
        if self.escalations >= self.budget.max_escalations:
            return False, f"Escalation limit reached ({self.escalations}/{self.budget.max_escalations})."
        return self.can_call_model()

    def record_model_response(self, response: ModelResponse) -> None:
        self.model_calls += 1
        self.input_tokens += response.input_tokens
        self.output_tokens += response.output_tokens

    def record_escalation(self) -> None:
        self.escalations += 1


class ModelProvider(ABC):
    """Abstract provider interface independent of Groq/Gemini/Mock."""

    name: str = "base"

    @abstractmethod
    def generate(self, request: ModelRequest, model_id: str) -> ModelResponse:
        """Execute a completion request and return a structured ModelResponse."""


class MockModelProvider(ModelProvider):
    """Deterministic offline provider for unit tests and local demos."""

    name = "mock"

    def __init__(
        self,
        fail_tiers: set[ModelTier] | None = None,
        custom_responder: Callable[[ModelRequest, str], str] | None = None,
        simulated_latency_ms: dict[ModelTier, float] | None = None,
    ) -> None:
        self.fail_tiers: set[ModelTier] = fail_tiers or set()
        self.custom_responder = custom_responder
        self.simulated_latency_ms = simulated_latency_ms or {
            ModelTier.LIGHTWEIGHT: 12.0,
            ModelTier.ADVANCED: 45.0,
        }
        self.call_history: list[tuple[ModelTier, str, str]] = []

    def generate(self, request: ModelRequest, model_id: str) -> ModelResponse:
        start = time.perf_counter()
        self.call_history.append((request.tier, model_id, request.prompt))

        if request.tier in self.fail_tiers:
            return ModelResponse(
                text="",
                model_id=model_id,
                provider=self.name,
                tier=request.tier,
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
                success=False,
                error=f"Simulated provider failure for tier '{request.tier.value}'.",
            )

        if self.custom_responder is not None:
            text = self.custom_responder(request, model_id)
        elif request.image_bytes is not None:
            mime = request.image_mime_type or "image/png"
            text = (
                f"[mock vision response] Analyzed attached {mime} image "
                f"({len(request.image_bytes)} bytes) for query: {request.prompt.splitlines()[0][:100]}"
            )
        else:
            text = self._default_response(request)

        in_tokens = _approx_tokens(request.system_prompt) + _approx_tokens(request.prompt)
        out_tokens = _approx_tokens(text)
        # Keep mock execution fast in tests while tracking realistic relative latency
        latency = self.simulated_latency_ms.get(request.tier, 15.0)
        cost = estimate_cost_usd(model_id, request.tier, in_tokens, out_tokens)

        return ModelResponse(
            text=text,
            model_id=model_id,
            provider=self.name,
            tier=request.tier,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            latency_ms=latency,
            estimated_cost_usd=cost,
            success=True,
        )

    @staticmethod
    def _default_response(request: ModelRequest) -> str:
        prompt_lower = request.prompt.lower()

        if "verify the candidate answer" in prompt_lower or "verification task" in prompt_lower:
            if "insufficient" in prompt_lower or "unable to verify" in prompt_lower:
                return "STATUS: UNCERTAIN\nISSUES: Limited supporting evidence.\nEXPLANATION: Candidate answer lacks full grounding."
            return (
                "STATUS: VERIFIED\n"
                "ISSUES: None\n"
                "EXPLANATION: Candidate answer is consistent with available evidence and query constraints."
            )

        if "synthesize a clear final answer" in prompt_lower:
            # Extract evidence lines if present
            lines = [ln.strip() for ln in request.prompt.splitlines() if ln.strip()]
            evidence = [ln for ln in lines if ln.startswith("[") or ln.startswith("Calculator Result:")]
            summary = " ".join(evidence[:3]) if evidence else "Synthesized from available context."
            return f"Synthesized Response ({request.tier.value}): {summary}"

        if "calculator result:" in prompt_lower:
            for ln in request.prompt.splitlines():
                if ln.strip().startswith("Calculator Result:"):
                    val = ln.split(":", 1)[1].strip()
                    return f"The computed result is {val}."

        if "retrieved evidence:" in prompt_lower:
            for ln in request.prompt.splitlines():
                if ln.strip().startswith("["):
                    return f"Based on the retrieved documentation {ln.strip()}"

        if "capital of france" in prompt_lower:
            return "The capital of France is Paris."
        if "hello" in prompt_lower or "hi" == prompt_lower.strip():
            return "Hello! How can I help you today?"

        tier_label = "lightweight" if request.tier == ModelTier.LIGHTWEIGHT else "advanced"
        return (
            f"[{tier_label} response] Processed query: "
            f"{request.prompt.splitlines()[0][:120]}"
        )


class GroqProvider(ModelProvider):
    """Groq API provider with lazy client initialization and bounded retries."""

    name = "groq"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = None

    def _get_client(self):
        if self._client is None:
            api_key = self._settings.groq_api_key
            if not api_key:
                raise RuntimeError("GROQ_API_KEY is not set in environment.")
            from groq import Groq

            self._client = Groq(
                api_key=api_key,
                timeout=self._settings.request_timeout_s,
            )
        return self._client

    def generate(self, request: ModelRequest, model_id: str) -> ModelResponse:
        start = time.perf_counter()
        if request.image_bytes is not None:
            return ModelResponse(
                text="",
                model_id=model_id,
                provider=self.name,
                tier=request.tier,
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
                success=False,
                error="GroqProvider does not support image attachments directly; configure GEMINI_API_KEY for vision routing.",
            )
        last_error: str | None = None
        attempts = self._settings.max_retries + 1

        for attempt in range(attempts):
            try:
                client = self._get_client()
                completion = client.chat.completions.create(
                    model=model_id,
                    messages=[
                        {"role": "system", "content": request.system_prompt},
                        {"role": "user", "content": request.prompt},
                    ],
                    max_tokens=request.max_tokens,
                    temperature=request.temperature,
                )
                text = (completion.choices[0].message.content or "").strip()
                usage = getattr(completion, "usage", None)
                in_tok = int(getattr(usage, "prompt_tokens", 0) or _approx_tokens(request.prompt))
                out_tok = int(getattr(usage, "completion_tokens", 0) or _approx_tokens(text))
                latency = round((time.perf_counter() - start) * 1000.0, 3)
                return ModelResponse(
                    text=text,
                    model_id=model_id,
                    provider=self.name,
                    tier=request.tier,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    latency_ms=latency,
                    estimated_cost_usd=estimate_cost_usd(model_id, request.tier, in_tok, out_tok),
                    success=True,
                )
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                logger.warning("Groq call attempt %d/%d failed: %s", attempt + 1, attempts, last_error)
                if attempt + 1 < attempts:
                    time.sleep(min(0.5 * (2**attempt), 2.0))

        return ModelResponse(
            text="",
            model_id=model_id,
            provider=self.name,
            tier=request.tier,
            latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
            success=False,
            error=f"GroqProvider failed after {attempts} attempts: {last_error}",
        )


class GeminiProvider(ModelProvider):
    """Google Gemini API provider with lazy client initialization and bounded retries."""

    name = "gemini"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = None

    def _get_client(self):
        if self._client is None:
            api_key = self._settings.gemini_api_key
            if not api_key:
                raise RuntimeError("GEMINI_API_KEY is not set in environment.")
            from google import genai

            self._client = genai.Client(api_key=api_key)
        return self._client

    def generate(self, request: ModelRequest, model_id: str) -> ModelResponse:
        start = time.perf_counter()
        if request.image_bytes is not None:
            return ModelResponse(
                text="",
                model_id=model_id,
                provider=self.name,
                tier=request.tier,
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
                success=False,
                error="GroqProvider does not support image attachments directly; configure GEMINI_API_KEY for vision routing.",
            )
        last_error: str | None = None
        attempts = self._settings.max_retries + 1

        for attempt in range(attempts):
            try:
                from google.genai import types

                client = self._get_client()
                if request.image_bytes is not None:
                    mime = request.image_mime_type or "image/png"
                    contents: object = [
                        types.Part.from_bytes(data=request.image_bytes, mime_type=mime),
                        request.prompt,
                    ]
                else:
                    contents = request.prompt
                response = client.models.generate_content(
                    model=model_id,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=request.system_prompt,
                        max_output_tokens=request.max_tokens,
                        temperature=request.temperature,
                    ),
                )
                text = (getattr(response, "text", None) or "").strip()
                usage = getattr(response, "usage_metadata", None)
                in_tok = int(getattr(usage, "prompt_token_count", 0) or _approx_tokens(request.prompt))
                out_tok = int(getattr(usage, "candidates_token_count", 0) or _approx_tokens(text))
                latency = round((time.perf_counter() - start) * 1000.0, 3)
                return ModelResponse(
                    text=text,
                    model_id=model_id,
                    provider=self.name,
                    tier=request.tier,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    latency_ms=latency,
                    estimated_cost_usd=estimate_cost_usd(model_id, request.tier, in_tok, out_tok),
                    success=True,
                )
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                logger.warning("Gemini call attempt %d/%d failed: %s", attempt + 1, attempts, last_error)
                if attempt + 1 < attempts:
                    time.sleep(min(0.5 * (2**attempt), 2.0))

        return ModelResponse(
            text="",
            model_id=model_id,
            provider=self.name,
            tier=request.tier,
            latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
            success=False,
            error=f"GeminiProvider failed after {attempts} attempts: {last_error}",
        )


class ModelManager:
    """Coordinates provider selection, tier resolution, and budget enforcement."""

    def __init__(
        self,
        settings: Settings,
        provider: ModelProvider | None = None,
    ) -> None:
        self.settings = settings
        self._provider = provider
        self._vision_gemini: GeminiProvider | None = None

    @staticmethod
    def _build_provider(name: str, settings: Settings) -> ModelProvider:
        if name == "groq":
            return GroqProvider(settings)
        if name == "gemini":
            return GeminiProvider(settings)
        return MockModelProvider()

    @property
    def provider(self) -> ModelProvider:
        if self._provider is None:
            self._provider = self._build_provider(self.settings.provider, self.settings)
        return self._provider

    def _sanitize_error(self, err: str | None) -> str | None:
        if not err:
            return err
        cleaned = err
        for secret in (self.settings.groq_api_key, self.settings.gemini_api_key):
            if secret and secret in cleaned:
                cleaned = cleaned.replace(secret, "[REDACTED]")
        return cleaned

    def invoke(
        self,
        request: ModelRequest,
        budget_tracker: BudgetTracker | None = None,
    ) -> ModelResponse:
        """Invoke the configured model tier while enforcing budget constraints."""
        model_id = self.settings.resolve_model_id(request.tier.value)
        active_provider = self.provider

        # Route vision requests to Gemini when primary live provider is Groq
        if request.tier == ModelTier.VISION and active_provider.name == "groq":
            if self.settings.gemini_api_key:
                if self._vision_gemini is None:
                    self._vision_gemini = GeminiProvider(self.settings)
                active_provider = self._vision_gemini
                model_id = self.settings.vision_model
            else:
                return ModelResponse(
                    text="",
                    model_id=model_id,
                    provider=active_provider.name,
                    tier=request.tier,
                    success=False,
                    error="Vision inference requires GEMINI_API_KEY when active provider is groq.",
                )

        if budget_tracker is not None:
            allowed, reason = budget_tracker.can_call_model()
            if not allowed:
                return ModelResponse(
                    text="",
                    model_id=model_id,
                    provider=active_provider.name,
                    tier=request.tier,
                    success=False,
                    error=reason,
                )

        response = active_provider.generate(request, model_id=model_id)
        if not response.success and response.error:
            response.error = self._sanitize_error(response.error)
        if budget_tracker is not None:
            budget_tracker.record_model_response(response)

        # Optional explicit live-to-live fallback (never silently falls back to mock)
        if (
            not response.success
            and self.settings.fallback_provider
            and active_provider.name != self.settings.fallback_provider
            and active_provider.name != "mock"
            and request.tier != ModelTier.VISION
        ):
            can_fallback = True
            if budget_tracker is not None:
                can_fallback, _ = budget_tracker.can_call_model()
            if can_fallback:
                fb_name = self.settings.fallback_provider
                fb_provider = self._build_provider(fb_name, self.settings)
                fb_model = (
                    "gemini-3.5-flash-lite"
                    if fb_name == "gemini"
                    else "openai/gpt-oss-20b"
                )
                fb_resp = fb_provider.generate(request, model_id=fb_model)
                if not fb_resp.success and fb_resp.error:
                    fb_resp.error = self._sanitize_error(fb_resp.error)
                if budget_tracker is not None:
                    budget_tracker.record_model_response(fb_resp)
                if fb_resp.success:
                    return fb_resp

        return response
