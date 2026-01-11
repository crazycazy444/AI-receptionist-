"""Metrics service for Prometheus monitoring and Grafana visualization."""
import logging
import time
from typing import Dict, Optional
from collections import defaultdict
from prometheus_client import (
    Counter,
    Histogram,
    Gauge,
    start_http_server,
    CollectorRegistry,
    generate_latest
)
from app.config.settings import settings

logger = logging.getLogger(__name__)


class MetricsService:
    """Service for collecting and exposing metrics for Prometheus."""

    def __init__(self):
        """Initialize Prometheus metrics."""
        self.registry = CollectorRegistry()

        # Counters
        self.total_calls = Counter(
            'ai_receptionist_total_calls',
            'Total number of calls received',
            ['status'],
            registry=self.registry
        )

        self.transcriptions = Counter(
            'ai_receptionist_transcriptions_total',
            'Total number of transcriptions',
            ['language'],
            registry=self.registry
        )

        self.synthesis_requests = Counter(
            'ai_receptionist_synthesis_requests_total',
            'Total number of TTS synthesis requests',
            ['voice_id'],
            registry=self.registry
        )

        self.intents_detected = Counter(
            'ai_receptionist_intents_detected_total',
            'Total number of intents detected',
            ['intent_type'],
            registry=self.registry
        )

        self.escalations = Counter(
            'ai_receptionist_escalations_total',
            'Total number of human escalations',
            ['reason'],
            registry=self.registry
        )

        self.appointments_booked = Counter(
            'ai_receptionist_appointments_booked_total',
            'Total number of appointments booked',
            ['status'],
            registry=self.registry
        )

        self.pii_redactions = Counter(
            'ai_receptionist_pii_redactions_total',
            'Total number of PII redactions',
            ['entity_type'],
            registry=self.registry
        )

        # Histograms
        self.call_duration = Histogram(
            'ai_receptionist_call_duration_seconds',
            'Call duration in seconds',
            ['status'],
            buckets=(10, 30, 60, 120, 300, 600, 900, 1800),
            registry=self.registry
        )

        self.transcription_duration = Histogram(
            'ai_receptionist_transcription_duration_seconds',
            'Time taken to transcribe audio',
            ['language'],
            buckets=(0.1, 0.5, 1.0, 2.0, 5.0, 10.0),
            registry=self.registry
        )

        self.synthesis_duration = Histogram(
            'ai_receptionist_synthesis_duration_seconds',
            'Time taken to synthesize speech',
            ['voice_id'],
            buckets=(0.1, 0.5, 1.0, 2.0, 5.0),
            registry=self.registry
        )

        self.intent_detection_duration = Histogram(
            'ai_receptionist_intent_detection_duration_seconds',
            'Time taken to detect intent',
            ['intent_type'],
            buckets=(0.1, 0.5, 1.0, 2.0, 5.0),
            registry=self.registry
        )

        # Gauges
        self.active_calls = Gauge(
            'ai_receptionist_active_calls',
            'Number of currently active calls',
            registry=self.registry
        )

        self.avg_confidence = Gauge(
            'ai_receptionist_avg_confidence',
            'Average confidence score of intent detections',
            registry=self.registry
        )

        self.interruption_count = Gauge(
            'ai_receptionist_interruption_count',
            'Number of interruptions detected',
            ['call_sid'],
            registry=self.registry
        )

        # Internal tracking
        self._confidence_scores = []
        self._intent_counts = defaultdict(int)

    def increment_total_calls(self, status: str):
        """Increment total calls counter."""
        self.total_calls.labels(status=status).inc()

    def increment_transcriptions(self, language: str):
        """Increment transcriptions counter."""
        self.transcriptions.labels(language=language).inc()

    def increment_synthesis_requests(self, voice_id: str):
        """Increment synthesis requests counter."""
        self.synthesis_requests.labels(voice_id=voice_id).inc()

    def increment_intents_detected(self, intent_type: str):
        """Increment intents detected counter."""
        self.intents_detected.labels(intent_type=intent_type).inc()
        self._intent_counts[intent_type] += 1

    def increment_escalations(self, reason: str):
        """Increment escalations counter."""
        self.escalations.labels(reason=reason).inc()

    def increment_appointments_booked(self, status: str):
        """Increment appointments booked counter."""
        self.appointments_booked.labels(status=status).inc()

    def increment_pii_redactions(self, entity_type: str):
        """Increment PII redactions counter."""
        self.pii_redactions.labels(entity_type=entity_type).inc()

    def observe_call_duration(self, duration: float, status: str):
        """Observe call duration histogram."""
        self.call_duration.labels(status=status).observe(duration)

    def observe_transcription_duration(self, duration: float, language: str):
        """Observe transcription duration histogram."""
        self.transcription_duration.labels(language=language).observe(duration)

    def observe_synthesis_duration(self, duration: float, voice_id: str):
        """Observe synthesis duration histogram."""
        self.synthesis_duration.labels(voice_id=voice_id).observe(duration)

    def observe_intent_detection_duration(self, duration: float, intent_type: str):
        """Observe intent detection duration histogram."""
        self.intent_detection_duration.labels(intent_type=intent_type).observe(duration)

    def set_active_calls(self, count: int):
        """Set active calls gauge."""
        self.active_calls.set(count)

    def record_confidence(self, confidence: float):
        """Record confidence score for averaging."""
        self._confidence_scores.append(confidence)
        self._update_avg_confidence()

    def _update_avg_confidence(self):
        """Update average confidence gauge."""
        if self._confidence_scores:
            avg = sum(self._confidence_scores) / len(self._confidence_scores)
            self.avg_confidence.set(avg)

    def increment_interruptions(self, call_sid: str):
        """Increment interruption count for a call."""
        current = self.interruption_count.labels(call_sid=call_sid)._value.get()
        self.interruption_count.labels(call_sid=call_sid).set(current + 1)

    def cleanup_call_metrics(self, call_sid: str):
        """Clean up call-specific metrics."""
        try:
            self.interruption_count.remove(call_sid)
        except KeyError:
            pass

    def get_intent_distribution(self) -> Dict[str, int]:
        """Get distribution of detected intents."""
        return dict(self._intent_counts)

    def get_summary(self) -> Dict[str, any]:
        """Get metrics summary."""
        return {
            "total_calls": sum(self.total_calls.collect()[0].samples),
            "active_calls": self.active_calls._value.get(),
            "avg_confidence": self.avg_confidence._value.get(),
            "intent_distribution": self.get_intent_distribution(),
        }

    async def start_metrics_server(self, port: Optional[int] = None):
        """Start Prometheus metrics HTTP server."""
        port = port or settings.prometheus_port
        try:
            start_http_server(port, registry=self.registry)
            logger.info(f"Prometheus metrics server started on port {port}")
        except Exception as e:
            logger.error(f"Failed to start metrics server: {e}")


class ABOption:
    """A/B test option for prompt variants."""
    def __init__(self, name: str, prompt: str):
        self.name = name
        self.prompt = prompt
        self.call_count = 0
        self.success_count = 0


class ABTestingService:
    """Service for A/B testing prompts and configurations."""

    def __init__(self):
        """Initialize A/B testing service."""
        self.options: Dict[str, ABOption] = {}
        self.current_assignments: Dict[str, str] = {}  # call_sid -> option_name
        self.enabled = settings.enable_ab_testing

    def register_option(self, name: str, prompt: str):
        """Register an A/B test option."""
        self.options[name] = ABOption(name, prompt)
        logger.info(f"Registered A/B test option: {name}")

    def assign_option(self, call_sid: str) -> Optional[ABOption]:
        """Assign an A/B test option to a call."""
        if not self.enabled or not self.options:
            return None

        # Round-robin assignment based on existing call counts
        option_name = min(self.options.keys(), key=lambda k: self.options[k].call_count)
        option = self.options[option_name]

        option.call_count += 1
        self.current_assignments[call_sid] = option_name

        logger.info(f"Assigned option '{option_name}' to call {call_sid}")
        return option

    def record_success(self, call_sid: str):
        """Record successful completion for a call."""
        option_name = self.current_assignments.get(call_sid)
        if option_name and option_name in self.options:
            self.options[option_name].success_count += 1
            logger.info(f"Recorded success for option '{option_name}'")

    def record_failure(self, call_sid: str):
        """Record failure/escalation for a call."""
        option_name = self.current_assignments.get(call_sid)
        if option_name and option_name in self.options:
            # Just tracked, no special handling needed
            logger.debug(f"Recorded failure for option '{option_name}'")

    def get_results(self) -> Dict[str, Dict[str, any]]:
        """Get A/B test results."""
        results = {}
        for name, option in self.options.items():
            success_rate = (
                option.success_count / option.call_count * 100
                if option.call_count > 0
                else 0
            )
            results[name] = {
                "call_count": option.call_count,
                "success_count": option.success_count,
                "success_rate": f"{success_rate:.2f}%",
            }
        return results

    def get_winning_option(self) -> Optional[str]:
        """Get the option with highest success rate."""
        if not self.options:
            return None

        winning = max(
            self.options.keys(),
            key=lambda k: (
                self.options[k].success_count / self.options[k].call_count
                if self.options[k].call_count > 0
                else 0
            )
        )
        return winning


# Global service instances
metrics_service = MetricsService()
ab_testing_service = ABTestingService()

# Register default A/B test options
ab_testing_service.register_option(
    "A",
    "You are an AI receptionist assistant. Be thorough and explicit in your responses."
)
ab_testing_service.register_option(
    "B",
    "You are an AI receptionist. Be concise and conversational."
)
