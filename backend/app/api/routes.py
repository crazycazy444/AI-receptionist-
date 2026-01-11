"""FastAPI routes for AI Receptionist."""
import logging
import asyncio
import time
from typing import Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, BackgroundTasks
from fastapi.responses import JSONResponse, PlainTextResponse
import uvicorn

from app.config.settings import settings
from app.models.schemas import (
    IncomingCall, CallStatus, ConsentResponse, AppointmentRequest, AppointmentResponse,
    AvailabilityCheck, AvailabilityResponse, EscalationRequest, MetricsData,
    TranscriptionResponse, SynthesisResponse, IntentDetection, LanguageCode
)
from app.services import (
    twilio_service, whisper_service, elevenlabs_service, openai_service,
    calendar_service, s3_service, qldb_service, redaction_service,
    crm_service, metrics_service, ab_testing_service,
    vad_service, interruption_handler
)

logger = logging.getLogger(__name__)

router = APIRouter()
active_calls: dict = {}  # call_sid -> call_data


@router.post("/api/calls/incoming", response_model=dict)
async def handle_incoming_call(
    call_sid: str,
    from_number: str,
    to_number: str,
    background_tasks: BackgroundTasks
):
    """Handle incoming SIP call from Twilio."""
    try:
        # Create call record
        call = twilio_service.handle_incoming_call(from_number, to_number, call_sid)

        # Initialize call data
        active_calls[call_sid] = {
            "call": call,
            "start_time": datetime.utcnow(),
            "language": settings.default_language,
            "transcript": [],
            "interruptions": 0,
            "intent_history": [],
            "consent_granted": False,
            "is_vip": twilio_service.is_vip_caller(from_number)
        }

        # Log call start to QLDB
        background_tasks.add_task(
            qldb_service.log_call_start,
            call_sid,
            from_number,
            {"is_vip": active_calls[call_sid]["is_vip"]}
        )

        # Update metrics
        metrics_service.set_active_calls(len(active_calls))
        metrics_service.increment_total_calls("incoming")

        logger.info(f"Accepted incoming call {call_sid}")

        # Generate TwiML for the call
        stream_url = f"ws://localhost:8000/api/calls/stream/{call_sid}"
        twiml = twilio_service.generate_twiml_with_consent(call_sid, stream_url)

        return PlainTextResponse(content=twiml, media_type="application/xml")

    except Exception as e:
        logger.error(f"Error handling incoming call: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api/calls/consent")
async def handle_consent(
    call_sid: str,
    Digits: str,
    background_tasks: BackgroundTasks
):
    """Handle GDPR consent response."""
    try:
        call_data = active_calls.get(call_sid)
        if not call_data:
            raise HTTPException(status_code=404, detail="Call not found")

        consent_granted = Digits == "1"
        call_data["consent_granted"] = consent_granted

        # Log consent to QLDB
        background_tasks.add_task(
            qldb_service.log_event,
            {
                "call_sid": call_sid,
                "event_type": "consent_given" if consent_granted else "consent_declined",
                "caller_number": call_data["call"].from_number,
                "data": {"consent_granted": consent_granted},
                "timestamp": datetime.utcnow()
            }
        )

        logger.info(f"Consent {'granted' if consent_granted else 'declined'} for call {call_sid}")

        # Connect to WebSocket for audio streaming
        stream_url = f"ws://localhost:8000/api/calls/stream/{call_sid}"
        twiml = twilio_service.generate_twiml_for_sip(call_sid, stream_url)

        return PlainTextResponse(content=twiml, media_type="application/xml")

    except Exception as e:
        logger.error(f"Error handling consent: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.websocket("/api/calls/stream/{call_sid}")
async def call_audio_stream(websocket: WebSocket, call_sid: str):
    """WebSocket for real-time bidirectional audio streaming."""
    await websocket.accept()

    call_data = active_calls.get(call_sid)
    if not call_data:
        await websocket.close(code=4004)
        return

    logger.info(f"Audio stream connected for call {call_sid}")
    audio_buffer = bytearray()

    try:
        while True:
            # Receive audio data from caller
            data = await websocket.receive_bytes()
            audio_buffer.extend(data)

            # Check for speech and interruptions using VAD
            if vad_service.is_speech(bytes(data[-640:])):  # Check last 20ms
                # Detect if caller is interrupting
                should_interrupt, offset = interruption_handler.should_interrupt_ai(bytes(audio_buffer))
                if should_interrupt:
                    call_data["interruptions"] += 1
                    metrics_service.increment_interruptions(call_sid)
                    await websocket.send_json({
                        "type": "interruption",
                        "offset": offset
                    })

            # Process audio in chunks (every ~3 seconds)
            if len(audio_buffer) >= 48000:  # ~3 seconds at 16kHz
                await process_audio_chunk(websocket, call_sid, bytes(audio_buffer))
                audio_buffer.clear()

    except WebSocketDisconnect:
        logger.info(f"Audio stream disconnected for call {call_sid}")
    except Exception as e:
        logger.error(f"Error in audio stream: {e}")
    finally:
        await end_call(call_sid)
        await websocket.close()


async def process_audio_chunk(websocket: WebSocket, call_sid: str, audio_data: bytes):
    """Process a chunk of audio: transcribe, detect intent, respond."""
    call_data = active_calls.get(call_sid)
    if not call_data:
        return

    try:
        start_time = time.time()

        # Detect language and transcribe
        detected_lang = await whisper_service.detect_language(audio_data)
        call_data["language"] = detected_lang

        transcription = await whisper_service.transcribe(audio_data, detected_lang)

        # Log transcription duration
        transcription_duration = time.time() - start_time
        metrics_service.observe_transcription_duration(transcription_duration, detected_lang.value)
        metrics_service.increment_transcriptions(detected_lang.value)

        if not transcription.text.strip():
            return

        # Add to transcript
        call_data["transcript"].append({
            "text": transcription.text,
            "language": detected_lang.value,
            "timestamp": datetime.utcnow().isoformat()
        })

        # Detect intent
        intent_start = time.time()
        intent = await openai_service.detect_intent(
            transcription.text,
            detected_lang,
            context={"call_sid": call_sid}
        )
        intent_duration = time.time() - intent_start

        # Log intent metrics
        metrics_service.observe_intent_detection_duration(intent_duration, intent.intent.value)
        metrics_service.increment_intents_detected(intent.intent.value)
        metrics_service.record_confidence(intent.confidence)

        call_data["intent_history"].append({
            "intent": intent.intent.value,
            "confidence": intent.confidence,
            "timestamp": datetime.utcnow().isoformat()
        })

        # Log intent to QLDB
        await qldb_service.log_intent_detected(
            call_sid,
            call_data["call"].from_number,
            intent.intent.value,
            intent.confidence
        )

        # Handle VIP escalation
        if call_data["is_vip"] and intent.intent == IntentType.VIP_ESCALATION:
            await handle_vip_escalation(call_sid, intent)

        # Handle low confidence escalation
        elif intent.requires_escalation or intent.confidence < settings.max_human_escalation / 100:
            await handle_escalation(call_sid, intent)

        # Handle appointment booking
        elif intent.intent == IntentType.APPOINTMENT_BOOKING:
            await handle_appointment_booking(websocket, call_sid, intent, detected_lang)

        # Generate and send AI response
        else:
            await generate_ai_response(websocket, call_sid, intent, detected_lang)

    except Exception as e:
        logger.error(f"Error processing audio chunk: {e}")


async def generate_ai_response(websocket: WebSocket, call_sid: str, intent: IntentDetection, language: LanguageCode):
    """Generate and send AI response using ElevenLabs."""
    try:
        start_time = time.time()

        # Generate conversational response
        response_text = await openai_service.generate_response(
            "",
            intent.intent,
            language,
            context={"intent": intent.intent.value, "parameters": intent.parameters}
        )

        # Synthesize speech
        synthesis = await elevenlabs_service.synthesize(
            SynthesisRequest(text=response_text, language=language)
        )

        synthesis_duration = time.time() - start_time
        metrics_service.observe_synthesis_duration(synthesis_duration, synthesis.voice_id or "default")
        metrics_service.increment_synthesis_requests(synthesis.voice_id or "default")

        # Send audio to WebSocket
        await websocket.send_bytes(synthesis.audio_data)
        await websocket.send_json({
            "type": "response",
            "text": response_text,
            "language": language.value
        })

    except Exception as e:
        logger.error(f"Error generating AI response: {e}")


async def handle_appointment_booking(
    websocket: WebSocket,
    call_sid: str,
    intent: IntentDetection,
    language: LanguageCode
):
    """Handle appointment booking intent."""
    try:
        call_data = active_calls.get(call_sid)
        if not call_data:
            return

        params = intent.parameters

        # Check availability
        availability_check = AvailabilityCheck(
            calendar_id="primary",
            start_date=datetime.utcnow().strftime("%Y-%m-%d"),
            end_date=(datetime.utcnow() + timedelta(days=7)).strftime("%Y-%m-%d"),
            duration_minutes=params.get("duration_minutes", 30)
        )

        slots = await calendar_service.check_availability(availability_check)

        # Generate response about availability
        response_text = await openai_service.generate_response(
            "",
            IntentType.APPOINTMENT_BOOKING,
            language,
            context={
                "available_slots": len(slots),
                "parameters": params
            }
        )

        synthesis = await elevenlabs_service.synthesize(
            SynthesisRequest(text=response_text, language=language)
        )

        await websocket.send_bytes(synthesis.audio_data)

        # If parameters are complete, book the appointment
        if all(k in params for k in ["date", "time"]):
            appointment = AppointmentRequest(
                caller_number=call_data["call"].from_number,
                caller_name=params.get("caller_name"),
                requested_date=params["date"],
                requested_time=params["time"],
                duration_minutes=params.get("duration_minutes", 30),
                notes=params.get("notes")
            )

            result = await calendar_service.book_appointment(appointment)

            if result.confirmed:
                metrics_service.increment_appointments_booked("confirmed")
                # Send confirmation audio
                confirm_text = f"Your appointment has been booked for {params['date']} at {params['time']}. You'll receive a confirmation SMS shortly."
                confirm_synthesis = await elevenlabs_service.synthesize(
                    SynthesisRequest(text=confirm_text, language=language)
                )
                await websocket.send_bytes(confirm_synthesis.audio_data)
            else:
                metrics_service.increment_appointments_booked("failed")

    except Exception as e:
        logger.error(f"Error handling appointment booking: {e}")


async def handle_vip_escalation(call_sid: str, intent: IntentDetection):
    """Handle VIP caller escalation."""
    try:
        call_data = active_data.get(call_sid)
        if not call_data:
            return

        # Redirect to executive mobile
        success = twilio_service.redirect_to_vip_executive(call_sid)

        if success:
            metrics_service.increment_escalations("vip")
            await qldb_service.log_escalation(
                call_sid,
                call_data["call"].from_number,
                "VIP escalation",
                settings.vip_executive_mobile
            )
            await ab_testing_service.record_success(call_sid)
        else:
            logger.error(f"Failed to redirect VIP call {call_sid}")

    except Exception as e:
        logger.error(f"Error handling VIP escalation: {e}")


async def handle_escalation(call_sid: str, intent: IntentDetection):
    """Handle human escalation."""
    try:
        call_data = active_calls.get(call_sid)
        if not call_data:
            return

        # Escalate to human operator
        success = twilio_service.escalate_to_human(call_sid)

        if success:
            metrics_service.increment_escalations("low_confidence")
            await qldb_service.log_escalation(
                call_sid,
                call_data["call"].from_number,
                f"Low confidence ({intent.confidence}): {intent.reasoning}",
                settings.human_phone_number
            )
            await ab_testing_service.record_failure(call_sid)
        else:
            logger.error(f"Failed to escalate call {call_sid}")

    except Exception as e:
        logger.error(f"Error handling escalation: {e}")


async def end_call(call_sid: str):
    """Clean up after call ends."""
    try:
        call_data = active_calls.pop(call_sid, None)
        if not call_data:
            return

        end_time = datetime.utcnow()
        duration = int((end_time - call_data["start_time"]).total_seconds())

        # Update metrics
        metrics_service.set_active_calls(len(active_calls))
        metrics_service.observe_call_duration(duration, "completed")

        # Log call end to QLDB
        await qldb_service.log_call_end(
            call_sid,
            call_data["call"].from_number,
            duration,
            "completed"
        )

        # Create CRM lead
        transcript_text = " ".join(t["text"] for t in call_data["transcript"])
        last_intent = call_data["intent_history"][-1] if call_data["intent_history"] else None

        if last_intent:
            await crm_service.create_lead(
                call_sid,
                call_data["call"].from_number,
                None,
                last_intent["intent"],
                transcript_text[:500],  # Summary
                {
                    "duration": duration,
                    "language": call_data["language"],
                    "interruptions": call_data["interruptions"]
                }
            )

        # Log interaction
        await crm_service.log_interaction(
            call_sid,
            call_data["call"].from_number,
            duration,
            "completed",
            transcript_text[:200]
        )

        # Clean up metrics
        metrics_service.cleanup_call_metrics(call_sid)
        ab_testing_service.record_success(call_sid)

        logger.info(f"Call {call_sid} ended, duration: {duration}s")

    except Exception as e:
        logger.error(f"Error ending call {call_sid}: {e}")


@router.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "active_calls": len(active_calls)
    }


@router.get("/api/metrics", response_model=MetricsData)
async def get_metrics():
    """Get current metrics."""
    return MetricsData(
        total_calls=metrics_service.total_calls._value.get(),
        active_calls=len(active_calls),
        completed_calls=metrics_service.total_calls.labels(status="completed")._value.get(),
        escalated_calls=metrics_service.escalations._value.get(),
        failed_calls=metrics_service.total_calls.labels(status="failed")._value.get(),
        avg_call_duration_seconds=metrics_service.call_duration.labels(status="completed").observe(),
        intent_distribution=metrics_service.get_intent_distribution()
    )


@router.get("/api/ab-testing/results")
async def get_ab_testing_results():
    """Get A/B testing results."""
    return ab_testing_service.get_results()


@router.post("/api/calendar/availability", response_model=AvailabilityResponse)
async def check_availability(check: AvailabilityCheck):
    """Check calendar availability."""
    try:
        slots = await calendar_service.check_availability(check)
        return AvailabilityResponse(slots=slots)
    except Exception as e:
        logger.error(f"Error checking availability: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api/calendar/book", response_model=AppointmentResponse)
async def book_appointment(request: AppointmentRequest):
    """Book an appointment."""
    try:
        result = await calendar_service.book_appointment(request)
        return result
    except Exception as e:
        logger.error(f"Error booking appointment: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api/calls/escalate")
async def escalate_call(request: EscalationRequest):
    """Manual escalation endpoint."""
    try:
        success = twilio_service.escalate_to_human(request.call_sid)
        if success:
            await qldb_service.log_escalation(
                request.call_sid,
                request.caller_number,
                request.reason,
                settings.human_phone_number
            )
            return {"status": "escalated", "call_sid": request.call_sid}
        else:
            raise HTTPException(status_code=500, detail="Escalation failed")
    except Exception as e:
        logger.error(f"Error escalating call: {e}")
        raise HTTPException(status_code=500, detail=str(e))
