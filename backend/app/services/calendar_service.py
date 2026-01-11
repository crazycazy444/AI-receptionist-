"""Calendar integration service using Cronofy with Redis race-lock."""
import logging
import json
import asyncio
from typing import Optional, List
from datetime import datetime, timedelta
import redis
import aiohttp
from app.config.settings import settings
from app.models.schemas import AvailabilityCheck, AvailabilitySlot, AppointmentRequest, AppointmentResponse

logger = logging.getLogger(__name__)


class CalendarService:
    """Service for calendar integration with Cronofy and Redis locking."""

    def __init__(self):
        """Initialize calendar service."""
        self.redis_client = redis.from_url(settings.redis_url)
        self.cronofy_token = settings.cronofy_token
        self.cronofy_base_url = "https://api.cronofy.com"
        self.lock_timeout = 30  # seconds

    async def check_availability(self, check: AvailabilityCheck) -> List[AvailabilitySlot]:
        """
        Check calendar availability with Redis race-lock.

        Prevents double-booking by using Redis distributed locks.
        """
        lock_key = f"calendar_lock:{check.calendar_id}"

        # Try to acquire lock
        lock_acquired = self._acquire_lock(lock_key)
        if not lock_acquired:
            logger.warning(f"Could not acquire lock for calendar {check.calendar_id}")
            return []

        try:
            # Fetch availability from Cronofy
            slots = await self._fetch_cronofy_availability(check)
            return slots

        finally:
            # Always release lock
            self._release_lock(lock_key)

    def _acquire_lock(self, lock_key: str) -> bool:
        """Acquire Redis distributed lock."""
        try:
            # SET NX (only set if not exists) with expiration
            result = self.redis_client.set(
                lock_key,
                "locked",
                nx=True,
                ex=self.lock_timeout
            )
            return bool(result)
        except Exception as e:
            logger.error(f"Failed to acquire lock: {e}")
            return False

    def _release_lock(self, lock_key: str):
        """Release Redis distributed lock."""
        try:
            self.redis_client.delete(lock_key)
        except Exception as e:
            logger.error(f"Failed to release lock: {e}")

    async def _fetch_cronofy_availability(self, check: AvailabilityCheck) -> List[AvailabilitySlot]:
        """Fetch availability from Cronofy API."""
        try:
            headers = {
                "Authorization": f"Bearer {self.cronofy_token}",
                "Content-Type": "application/json"
            }

            start_dt = datetime.fromisoformat(check.start_date)
            end_dt = datetime.fromisoformat(check.end_date)

            payload = {
                "calendar_ids": [check.calendar_id],
                "start": start_dt.isoformat(),
                "end": end_dt.isoformat(),
                "required_duration": check.duration_minutes * 60,
                "query_periods": [
                    {
                        "start": start_dt.isoformat(),
                        "end": end_dt.isoformat()
                    }
                ],
                "buffer": {
                    "before": 300,  # 5 minutes buffer
                    "after": 300
                }
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.cronofy_base_url}/v1/availability",
                    headers=headers,
                    json=payload
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        logger.error(f"Cronofy API error: {error_text}")
                        return []

                    data = await response.json()

                    # Parse available slots
                    slots = []
                    for slot in data.get("available_periods", []):
                        slots.append(AvailabilitySlot(
                            start=datetime.fromisoformat(slot["start"]),
                            end=datetime.fromisoformat(slot["end"]),
                            available=True
                        ))

                    logger.info(f"Found {len(slots)} available slots")
                    return slots

        except Exception as e:
            logger.error(f"Failed to fetch Cronofy availability: {e}")
            return []

    async def book_appointment(self, request: AppointmentRequest) -> AppointmentResponse:
        """
        Book an appointment in the calendar.

        Creates event, generates ICS file, and sends SMS confirmation.
        """
        lock_key = f"booking_lock:{request.caller_number}"

        if not self._acquire_lock(lock_key):
            logger.warning(f"Could not acquire booking lock for {request.caller_number}")
            return AppointmentResponse(
                appointment_id="",
                confirmed=False,
                message="Could not acquire booking lock. Please try again."
            )

        try:
            # Create appointment ID
            appointment_id = self._generate_appointment_id()

            # Create calendar event via Cronofy
            event_id = await self._create_cronofy_event(request, appointment_id)

            if event_id:
                # Generate ICS file
                ics_content = self._generate_ics_file(request, appointment_id, event_id)

                # Send SMS confirmation
                sms_sent = await self._send_confirmation_sms(request, appointment_id)

                logger.info(f"Booked appointment {appointment_id} for {request.caller_number}")

                return AppointmentResponse(
                    appointment_id=appointment_id,
                    confirmed=True,
                    calendar_event_id=event_id,
                    ics_file=ics_content,
                    sms_sent=sms_sent,
                    message="Appointment successfully booked."
                )
            else:
                return AppointmentResponse(
                    appointment_id=appointment_id,
                    confirmed=False,
                    message="Failed to create calendar event."
                )

        finally:
            self._release_lock(lock_key)

    async def _create_cronofy_event(
        self,
        request: AppointmentRequest,
        appointment_id: str
    ) -> Optional[str]:
        """Create event in Cronofy calendar."""
        try:
            headers = {
                "Authorization": f"Bearer {self.cronofy_token}",
                "Content-Type": "application/json"
            }

            start_dt = datetime.fromisoformat(f"{request.requested_date}T{request.requested_time}")
            end_dt = start_dt + timedelta(minutes=request.duration_minutes)

            event_id = f"apt-{appointment_id}"

            payload = {
                "event_id": event_id,
                "summary": f"Appointment - {request.caller_name or 'Caller'}",
                "description": f"Phone: {request.caller_number}\nNotes: {request.notes or ''}",
                "start": start_dt.isoformat(),
                "end": end_dt.isoformat(),
                "location": {"description": "Phone Call"},
                "categories": ["appointment"],
                "transparency": "opaque"
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.cronofy_base_url}/v1/calendars/primary/events",
                    headers=headers,
                    json=payload
                ) as response:
                    if response.status in [200, 201]:
                        logger.info(f"Created Cronofy event {event_id}")
                        return event_id
                    else:
                        error_text = await response.text()
                        logger.error(f"Failed to create Cronofy event: {error_text}")
                        return None

        except Exception as e:
            logger.error(f"Error creating Cronofy event: {e}")
            return None

    def _generate_ics_file(
        self,
        request: AppointmentRequest,
        appointment_id: str,
        event_id: str
    ) -> str:
        """Generate ICS file content for the appointment."""
        from ics import Calendar, Event

        cal = Calendar()
        event = Event()

        event.name = f"Appointment - {request.caller_name or 'Caller'}"
        event.description = f"Phone: {request.caller_number}\nNotes: {request.notes or ''}"
        event.begin = f"{request.requested_date} {request.requested_time}"
        event.duration = {"minutes": request.duration_minutes}
        event.uid = f"{event_id}@ai-receptionist.com"
        event.created = datetime.now()

        cal.events.add(event)
        return str(cal)

    async def _send_confirmation_sms(
        self,
        request: AppointmentRequest,
        appointment_id: str
    ) -> bool:
        """Send SMS confirmation using Twilio."""
        from app.services.twilio_service import twilio_service

        message = (
            f"Your appointment is confirmed for {request.requested_date} "
            f"at {request.requested_time}. "
            f"Reference ID: {appointment_id}"
        )

        return twilio_service.send_sms(request.caller_number, message)

    def _generate_appointment_id(self) -> str:
        """Generate unique appointment ID."""
        import uuid
        return str(uuid.uuid4())[:8].upper()

    async def get_free_busy(
        self,
        calendar_id: str,
        start_date: datetime,
        end_date: datetime
    ) -> List[dict]:
        """Get free/busy information from calendar."""
        try:
            headers = {
                "Authorization": f"Bearer {self.cronofy_token}",
                "Content-Type": "application/json"
            }

            payload = {
                "calendar_ids": [calendar_id],
                "start": start_date.isoformat(),
                "end": end_date.isoformat()
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.cronofy_base_url}/v1/calendars/free_busy",
                    headers=headers,
                    json=payload
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data.get("calendars", [])
                    else:
                        return []

        except Exception as e:
            logger.error(f"Failed to get free/busy info: {e}")
            return []


# Global service instance
calendar_service = CalendarService()
