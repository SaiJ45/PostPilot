# tools/observability.py
# PostPilot LLM metrics tracker for observability

import time
import logging

logger = logging.getLogger(__name__)

class LLMMetricsTracker:
    @staticmethod
    def record_call(
        provider: str,
        model: str,
        success: bool,
        latency_ms: int,
        tokens_used: int = 0,
        error_code: str = None,
        error_message: str = None
    ):
        """Record and log LLM API call metrics"""
        status = "SUCCESS" if success else f"FAILED ({error_code or 'Unknown'})"
        msg = (
            f"[OBSERVABILITY] LLM Call to {provider} ({model}) - {status} | "
            f"Latency: {latency_ms}ms | Tokens: {tokens_used}"
        )
        if error_message:
            msg += f" | Error: {error_message}"
        
        logger.info(msg)
        print(msg)
