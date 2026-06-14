"""Shared Gemini API helpers used across all ASBO pages.

Security:
- Never pass API keys into log messages; always redact before surfacing errors.
- Never log prompt contents or any user/personal data — only the exception type.

Resilience:
- Transient errors (503 UNAVAILABLE / model overloaded / high demand, 429) are
  retried a few times with increasing backoff before giving up. A failure never
  crashes the caller — callers catch the exception and show get_gemini_error_message.
"""
import logging
import time

from google import genai

logger = logging.getLogger(__name__)

GEMINI_MODEL = "gemini-3.5-flash"

# Seconds to wait before each retry (so 3 total attempts: initial + 2 retries).
_RETRY_BACKOFFS = (2, 4)

# Shown to the user when Gemini is temporarily unavailable / overloaded.
GEMINI_BUSY_MESSAGE = (
    "현재 Gemini API 사용량이 많아 응답을 받을 수 없습니다. 잠시 후 다시 시도해주세요."
)


def _is_transient_gemini_error(error) -> bool:
    """True for retryable 'service busy/unavailable' style errors (503, overloaded, 429)."""
    status_code = getattr(error, "status_code", None)
    error_code = getattr(error, "code", None)
    if status_code in (503, 429) or error_code in (503, 429):
        return True
    text = str(error).lower()
    return any(
        marker in text
        for marker in (
            "unavailable",
            "503",
            "overloaded",
            "high demand",
            "try again later",
            "temporarily",
        )
    )


def call_gemini(api_key: str, prompt: str, model: str = GEMINI_MODEL) -> str:
    """Make a single-turn Gemini text generation call with transient-error retries.

    Returns the stripped response text. Raises on persistent failure or empty
    response (callers wrap this in try/except and surface get_gemini_error_message).
    Never logs the API key or prompt — only the exception type on a retry.
    """
    last_error: Exception | None = None
    for attempt in range(len(_RETRY_BACKOFFS) + 1):
        try:
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(model=model, contents=prompt)
            result = (response.text or "").strip()
            if not result:
                raise RuntimeError("Gemini returned an empty response.")
            return result
        except Exception as error:  # noqa: BLE001 — classify below, never leak details
            last_error = error
            if attempt < len(_RETRY_BACKOFFS) and _is_transient_gemini_error(error):
                wait = _RETRY_BACKOFFS[attempt]
                # Log only the exception TYPE — never the key, prompt, or message body.
                logger.warning(
                    "Gemini transient error (%s); retry %d/%d in %ds",
                    type(error).__name__,
                    attempt + 1,
                    len(_RETRY_BACKOFFS),
                    wait,
                )
                time.sleep(wait)
                continue
            raise
    # Defensive: loop always returns or raises, but keep type-checkers happy.
    raise last_error if last_error else RuntimeError("Gemini call failed.")


def get_gemini_error_message(error, api_key: str | None = None) -> str:
    """Translate a Gemini API exception into a safe, user-friendly Korean message.

    Redacts the API key from the error string so it is never shown to the user.
    """
    error_message = str(error).strip()
    if api_key:
        error_message = error_message.replace(str(api_key), "[REDACTED]")
    error_text = error_message.lower()
    status_code = getattr(error, "status_code", None)
    error_code = getattr(error, "code", None)

    if status_code in (401, 403) or error_code in (401, 403):
        return (
            "Gemini API 인증 또는 사용 권한을 확인할 수 없습니다. "
            "Google AI Studio에서 키가 활성 상태인지 확인하고, "
            "노출된 키라면 새 키로 교체해 주세요."
        )
    if (
        status_code == 503
        or error_code == 503
        or "unavailable" in error_text
        or "overloaded" in error_text
        or "high demand" in error_text
    ):
        return GEMINI_BUSY_MESSAGE
    if status_code == 429 or error_code == 429 or "resource_exhausted" in error_text:
        return (
            "Gemini API 사용 한도에 도달했습니다. "
            "잠시 후 다시 시도하거나 프로젝트 할당량을 확인해 주세요."
        )
    if status_code == 404 or error_code == 404 or "not_found" in error_text:
        return (
            "현재 프로젝트에서 요청한 Gemini 모델을 사용할 수 없습니다. "
            "모델 접근 권한과 지원 지역을 확인해 주세요."
        )
    if (
        status_code == 400
        or error_code == 400
        or "api key not valid" in error_text
        or "invalid_argument" in error_text
    ):
        return (
            "Gemini API 키가 유효하지 않거나 요청 설정이 올바르지 않습니다. "
            "Google AI Studio에서 새 키를 발급해 다시 설정해 주세요."
        )

    safe_error_message = error_message.replace("\n", " ")[:500]
    if safe_error_message:
        return f"Gemini API 호출에 실패했습니다: {safe_error_message}"
    return "Gemini API 호출에 실패했습니다. 잠시 후 다시 시도해 주세요."
