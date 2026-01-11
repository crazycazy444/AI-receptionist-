"""OpenAI service for intent detection and function calling."""
import json
import logging
from typing import Dict, Any, Optional, List
from openai import AsyncOpenAI
from app.config.settings import settings
from app.models.schemas import IntentType, IntentDetection, LanguageCode

logger = logging.getLogger(__name__)


class OpenAIService:
    """Service for OpenAI GPT models with function calling."""

    def __init__(self):
        """Initialize OpenAI client."""
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = "gpt-4-turbo-preview"

    def _get_prompt_variant(self) -> str:
        """Get the appropriate prompt variant based on A/B testing."""
        if settings.enable_ab_testing:
            return settings.prompt_variant
        return "A"

    def _get_system_prompt(self, language: LanguageCode = LanguageCode.EN) -> str:
        """Get system prompt for intent detection."""
        prompts = {
            "A": self._get_prompt_variant_a(language),
            "B": self._get_prompt_variant_b(language),
        }
        return prompts.get(self._get_prompt_variant(), prompts["A"])

    def _get_prompt_variant_a(self, language: LanguageCode) -> str:
        """Prompt variant A - more detailed and explicit."""
        return f"""You are an AI receptionist assistant. Your role is to understand caller intent and extract relevant information.

Language: {language.value}

Analyze the caller's input and determine:
1. The primary intent
2. Confidence level (0.0 to 1.0)
3. Relevant parameters
4. Whether human escalation is needed (confidence < 0.7)

Available intents:
- appointment_booking: Caller wants to schedule an appointment
- general_inquiry: General questions or information requests
- technical_support: Technical issues or troubleshooting
- sales_inquiry: Questions about products/services/pricing
- billing_question: Billing, payments, or account issues
- human_request: Caller explicitly asks to speak with a human
- vip_escalation: Special handling for VIP callers
- unknown: Cannot determine intent

Escalation criteria:
- Confidence below 0.7
- Caller explicitly requests human
- Complex or sensitive issues
- Threatening or abusive language

Respond using the appropriate function call."""

    def _get_prompt_variant_b(self, language: LanguageCode) -> str:
        """Prompt variant B - more concise and conversational."""
        return f"""You are an AI receptionist helping callers with their needs.

Language: {language.value}

Determine the caller's intent from these options:
- appointment_booking
- general_inquiry
- technical_support
- sales_inquiry
- billing_question
- human_request
- vip_escalation
- unknown

Extract confidence (0-1) and any relevant details. Escalate to human if confidence is below 70% or caller requests it directly."""

    async def detect_intent(
        self,
        user_input: str,
        language: LanguageCode = LanguageCode.EN,
        context: Optional[Dict[str, Any]] = None
    ) -> IntentDetection:
        """Detect intent from user input using OpenAI function calling."""
        try:
            messages = [
                {"role": "system", "content": self._get_system_prompt(language)},
                {"role": "user", "content": user_input}
            ]

            # Add context if available
            if context:
                messages.insert(1, {
                    "role": "system",
                    "content": f"Conversation context: {json.dumps(context)}"
                })

            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                functions=self._get_function_definitions(),
                function_call="auto",
                temperature=0.3,
                max_tokens=500
            )

            message = response.choices[0].message

            # Parse function call result
            if message.function_call:
                function_args = json.loads(message.function_call.arguments)
                return IntentDetection(**function_args)

            # Fallback if no function call
            logger.warning("No function call in OpenAI response, using fallback")
            return IntentDetection(
                intent=IntentType.UNKNOWN,
                confidence=0.0,
                parameters={},
                requires_escalation=True,
                reasoning="No function call returned"
            )

        except Exception as e:
            logger.error(f"Intent detection failed: {e}")
            # Return fallback detection
            return IntentDetection(
                intent=IntentType.UNKNOWN,
                confidence=0.0,
                parameters={},
                requires_escalation=True,
                reasoning=f"Error: {str(e)}"
            )

    def _get_function_definitions(self) -> List[Dict[str, Any]]:
        """Define OpenAI function schemas for intent detection."""
        return [
            {
                "name": "report_intent",
                "description": "Report the detected intent and extracted information",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "intent": {
                            "type": "string",
                            "enum": [
                                "appointment_booking",
                                "general_inquiry",
                                "technical_support",
                                "sales_inquiry",
                                "billing_question",
                                "human_request",
                                "vip_escalation",
                                "unknown"
                            ],
                            "description": "The primary intent detected from the caller's input"
                        },
                        "confidence": {
                            "type": "number",
                            "minimum": 0.0,
                            "maximum": 1.0,
                            "description": "Confidence level in the intent detection"
                        },
                        "parameters": {
                            "type": "object",
                            "description": "Extracted parameters relevant to the intent",
                            "properties": {
                                "caller_name": {"type": "string"},
                                "date": {"type": "string"},
                                "time": {"type": "string"},
                                "duration_minutes": {"type": "number"},
                                "reason": {"type": "string"},
                                "department": {"type": "string"},
                                "urgency": {"type": "string"},
                                "email": {"type": "string"},
                                "notes": {"type": "string"}
                            }
                        },
                        "requires_escalation": {
                            "type": "boolean",
                            "description": "Whether the call should be escalated to a human"
                        },
                        "reasoning": {
                            "type": "string",
                            "description": "Brief explanation of the intent detection and any escalation decision"
                        }
                    },
                    "required": ["intent", "confidence", "requires_escalation"]
                }
            }
        ]

    async def generate_response(
        self,
        user_input: str,
        intent: IntentType,
        language: LanguageCode = LanguageCode.EN,
        context: Optional[Dict[str, Any]] = None
    ) -> str:
        """Generate a conversational response to the user."""
        try:
            system_prompt = self._get_response_prompt(intent, language)

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_input}
            ]

            if context:
                messages.insert(1, {
                    "role": "system",
                    "content": f"Context: {json.dumps(context)}"
                })

            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.7,
                max_tokens=300
            )

            return response.choices[0].message.content or ""

        except Exception as e:
            logger.error(f"Response generation failed: {e}")
            return "I apologize, but I'm having trouble responding right now. Please try again."

    def _get_response_prompt(self, intent: IntentType, language: LanguageCode) -> str:
        """Get system prompt for generating conversational responses."""
        prompts = {
            IntentType.APPOINTMENT_BOOKING: (
                "You are a helpful receptionist scheduling appointments. "
                "Be polite, efficient, and confirm all details clearly."
            ),
            IntentType.GENERAL_INQUIRY: (
                "You are a knowledgeable receptionist answering general questions. "
                "Be helpful and concise."
            ),
            IntentType.TECHNICAL_SUPPORT: (
                "You are a technical support specialist. "
                "Gather details, provide clear instructions, and escalate complex issues."
            ),
            IntentType.SALES_INQUIRY: (
                "You are a sales assistant. "
                "Provide helpful information about products/services and direct to appropriate resources."
            ),
            IntentType.BILLING_QUESTION: (
                "You are a billing specialist. "
                "Be professional, verify account details, and provide clear explanations."
            ),
            IntentType.HUMAN_REQUEST: (
                "You are a receptionist. "
                "Acknowledge the request politely and explain that you're connecting them with a human agent."
            ),
            IntentType.VIP_ESCALATION: (
                "You are handling a VIP caller. "
                "Be especially courteous and expedite their request promptly."
            ),
            IntentType.UNKNOWN: (
                "You are a receptionist. "
                "Politely ask for clarification and try to understand the caller's needs."
            ),
        }
        base_prompt = prompts.get(intent, prompts[IntentType.UNKNOWN])
        return f"{base_prompt}\nLanguage: {language.value}"


# Global service instance
openai_service = OpenAIService()
