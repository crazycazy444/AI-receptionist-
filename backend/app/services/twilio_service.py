"""Twilio SIP integration service."""
import logging
from typing import Optional
from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse, Connect, Stream
from app.config.settings import settings
from app.models.schemas import CallStatus, IncomingCall

logger = logging.getLogger(__name__)


class TwilioService:
    """Service for handling Twilio SIP calls and WebRTC streams."""

    def __init__(self):
        """Initialize Twilio client."""
        self.client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        self.phone_number = settings.twilio_phone_number

    def generate_twiml_for_sip(self, call_sid: str, stream_url: str) -> str:
        """Generate TwiML for SIP call with WebSocket streaming."""
        response = VoiceResponse()
        
        # Connect to WebSocket for real-time audio streaming
        connect = Connect()
        connect.stream(url=stream_url)
        response.append(connect)
        
        logger.info(f"Generated TwiML for call {call_sid}")
        return str(response)

    def generate_twiml_with_consent(self, call_sid: str, stream_url: str) -> str:
        """Generate TwiML with GDPR consent collection."""
        response = VoiceResponse()
        
        # Play recording disclaimer
        response.say(settings.recording_disclaimer)
        
        # Gather consent
        gather = self._create_gather_for_consent()
        response.append(gather)
        
        # If no input, proceed with connection
        connect = Connect()
        connect.stream(url=stream_url)
        response.append(connect)
        
        logger.info(f"Generated TwiML with consent for call {call_sid}")
        return str(response)

    def _create_gather_for_consent(self):
        """Create gather block for consent collection."""
        from twilio.twiml.voice_response import Gather
        gather = Gather(
            num_digits=1,
            action="/api/calls/consent",
            method="POST",
            timeout=10
        )
        gather.say("Press 1 to continue with the call and recording. Press 2 to decline.")
        return gather

    def handle_incoming_call(self, from_number: str, to_number: str, call_sid: str) -> IncomingCall:
        """Handle incoming SIP call."""
        call = IncomingCall(
            call_sid=call_sid,
            from_number=from_number,
            to_number=to_number,
            status=CallStatus.INCOMING
        )
        logger.info(f"Received call from {from_number} to {to_number} (SID: {call_sid})")
        return call

    def is_vip_caller(self, phone_number: str) -> bool:
        """Check if caller is VIP."""
        normalized_number = self._normalize_phone_number(phone_number)
        vip_numbers = [self._normalize_phone_number(num) for num in settings.vip_numbers_list]
        return normalized_number in vip_numbers

    def _normalize_phone_number(self, phone_number: str) -> str:
        """Normalize phone number for comparison."""
        return phone_number.replace("+", "").replace("-", "").replace(" ", "").strip()[-10:]

    def redirect_to_vip_executive(self, call_sid: str) -> bool:
        """Redirect VIP call to executive mobile."""
        try:
            call = self.client.calls(call_sid).update(
                url=f"/api/calls/redirect/{call_sid}",
                method="POST"
            )
            logger.info(f"Redirected VIP call {call_sid} to executive")
            return True
        except Exception as e:
            logger.error(f"Failed to redirect VIP call {call_sid}: {e}")
            return False

    def escalate_to_human(self, call_sid: str, target_number: Optional[str] = None) -> bool:
        """Escalate call to human operator."""
        target = target_number or settings.human_phone_number
        try:
            call = self.client.calls(call_sid).update(
                url=f"/api/calls/transfer/{target}",
                method="POST"
            )
            logger.info(f"Escalated call {call_sid} to {target}")
            return True
        except Exception as e:
            logger.error(f"Failed to escalate call {call_sid}: {e}")
            return False

    def hangup_call(self, call_sid: str) -> bool:
        """Hangup active call."""
        try:
            call = self.client.calls(call_sid).update(status="completed")
            logger.info(f"Hung up call {call_sid}")
            return True
        except Exception as e:
            logger.error(f"Failed to hangup call {call_sid}: {e}")
            return False

    def send_sms(self, to_number: str, message: str) -> bool:
        """Send SMS notification."""
        try:
            message_obj = self.client.messages.create(
                body=message,
                from_=self.phone_number,
                to=to_number
            )
            logger.info(f"Sent SMS to {to_number} (SID: {message_obj.sid})")
            return True
        except Exception as e:
            logger.error(f"Failed to send SMS to {to_number}: {e}")
            return False

    def get_call_info(self, call_sid: str) -> Optional[dict]:
        """Retrieve call information from Twilio."""
        try:
            call = self.client.calls(call_sid).fetch()
            return {
                "sid": call.sid,
                "status": call.status,
                "from": call.from_,
                "to": call.to,
                "duration": call.duration,
                "start_time": call.start_time,
                "end_time": call.end_time,
            }
        except Exception as e:
            logger.error(f"Failed to get call info for {call_sid}: {e}")
            return None


# Global service instance
twilio_service = TwilioService()
