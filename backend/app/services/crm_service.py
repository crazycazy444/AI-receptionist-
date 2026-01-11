"""CRM integration service for HubSpot/Salesforce via n8N."""
import logging
import json
from typing import Optional, Dict, Any
import aiohttp
from app.config.settings import settings
from app.models.schemas import IntentType

logger = logging.getLogger(__name__)


class CRMService:
    """Service for CRM integration via n8N webhooks."""

    def __init__(self):
        """Initialize CRM service."""
        self.webhook_url = settings.crm_webhook
        self.hubspot_api_key = settings.hubspot_api_key
        self.salesforce_token = settings.salesforce_token

    async def create_lead(
        self,
        call_sid: str,
        caller_number: str,
        caller_name: Optional[str],
        intent: IntentType,
        conversation_summary: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Create lead in CRM via n8N webhook.

        Args:
            call_sid: Call identifier
            caller_number: Caller's phone number
            caller_name: Caller's name if provided
            intent: Detected intent
            conversation_summary: Summary of conversation
            metadata: Additional metadata

        Returns:
            True if successful, False otherwise
        """
        try:
            payload = {
                "event": "lead_created",
                "source": "ai_receptionist",
                "call_sid": call_sid,
                "contact": {
                    "phone": caller_number,
                    "name": caller_name or "Unknown"
                },
                "lead": {
                    "intent": intent.value,
                    "conversation_summary": conversation_summary,
                    "source": "phone_call"
                },
                "metadata": metadata or {}
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.webhook_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    if response.status in [200, 201]:
                        logger.info(f"Created lead for {caller_number} via n8N")
                        return True
                    else:
                        error_text = await response.text()
                        logger.error(f"CRM webhook failed: {error_text}")
                        return False

        except Exception as e:
            logger.error(f"Failed to create lead: {e}")
            return False

    async def update_lead_notes(
        self,
        call_sid: str,
        notes: str,
        additional_data: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Update lead notes after call completion."""
        try:
            payload = {
                "event": "lead_updated",
                "call_sid": call_sid,
                "notes": notes,
                "additional_data": additional_data or {}
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.webhook_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    success = response.status in [200, 201]
                    if success:
                        logger.info(f"Updated notes for {call_sid}")
                    return success

        except Exception as e:
            logger.error(f"Failed to update lead notes: {e}")
            return False

    async def log_interaction(
        self,
        call_sid: str,
        caller_number: str,
        duration_seconds: int,
        outcome: str,
        transcript_summary: Optional[str] = None
    ) -> bool:
        """
        Log call interaction to CRM.

        Args:
            call_sid: Call identifier
            caller_number: Caller's phone number
            duration_seconds: Call duration
            outcome: Call outcome (completed, escalated, etc.)
            transcript_summary: Optional transcript summary

        Returns:
            True if successful
        """
        try:
            payload = {
                "event": "interaction_logged",
                "call_sid": call_sid,
                "caller_number": caller_number,
                "interaction": {
                    "type": "phone_call",
                    "duration_seconds": duration_seconds,
                    "outcome": outcome,
                    "transcript_summary": transcript_summary
                }
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.webhook_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    success = response.status in [200, 201]
                    if success:
                        logger.info(f"Logged interaction for {call_sid}")
                    return success

        except Exception as e:
            logger.error(f"Failed to log interaction: {e}")
            return False

    async def check_existing_contact(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """
        Check if contact already exists in CRM.

        Args:
            phone_number: Phone number to check

        Returns:
            Contact info if exists, None otherwise
        """
        try:
            payload = {
                "event": "contact_lookup",
                "phone": phone_number
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.webhook_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        if data.get("found"):
                            return data.get("contact")
                    return None

        except Exception as e:
            logger.error(f"Failed to check existing contact: {e}")
            return None

    async def create_hubspot_contact(self, contact_data: Dict[str, Any]) -> Optional[str]:
        """
        Directly create contact in HubSpot.

        Args:
            contact_data: Contact information

        Returns:
            Contact ID if successful
        """
        if not self.hubspot_api_key:
            logger.warning("HubSpot API key not configured")
            return None

        try:
            url = "https://api.hubapi.com/crm/v3/objects/contacts"
            headers = {
                "Authorization": f"Bearer {self.hubspot_api_key}",
                "Content-Type": "application/json"
            }

            payload = {
                "properties": {
                    "phone": contact_data.get("phone"),
                    "firstname": contact_data.get("first_name", ""),
                    "lastname": contact_data.get("last_name", ""),
                    "lifecyclestage": "lead"
                }
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, json=payload) as response:
                    if response.status == 201:
                        data = await response.json()
                        contact_id = data.get("id")
                        logger.info(f"Created HubSpot contact: {contact_id}")
                        return contact_id
                    else:
                        logger.error(f"HubSpot API error: {response.status}")
                        return None

        except Exception as e:
            logger.error(f"Failed to create HubSpot contact: {e}")
            return None

    async def create_salesforce_lead(self, lead_data: Dict[str, Any]) -> Optional[str]:
        """
        Directly create lead in Salesforce.

        Args:
            lead_data: Lead information

        Returns:
            Lead ID if successful
        """
        if not self.salesforce_token:
            logger.warning("Salesforce token not configured")
            return None

        try:
            url = f"https://{settings.salesforce_domain or 'yourdomain'}.my.salesforce.com/services/data/v56.0/sobjects/Lead/"
            headers = {
                "Authorization": f"Bearer {self.salesforce_token}",
                "Content-Type": "application/json"
            }

            payload = {
                "Phone": lead_data.get("phone"),
                "FirstName": lead_data.get("first_name", ""),
                "LastName": lead_data.get("last_name", ""),
                "Company": lead_data.get("company", ""),
                "LeadSource": "AI Receptionist",
                "Description": lead_data.get("description", "")
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, json=payload) as response:
                    if response.status == 201:
                        data = await response.json()
                        lead_id = data.get("id")
                        logger.info(f"Created Salesforce lead: {lead_id}")
                        return lead_id
                    else:
                        logger.error(f"Salesforce API error: {response.status}")
                        return None

        except Exception as e:
            logger.error(f"Failed to create Salesforce lead: {e}")
            return None

    async def sync_call_recording(
        self,
        call_sid: str,
        recording_url: str,
        transcript: str
    ) -> bool:
        """
        Sync call recording and transcript to CRM.

        Args:
            call_sid: Call identifier
            recording_url: S3 URL of recording
            transcript: Full transcript

        Returns:
            True if successful
        """
        try:
            payload = {
                "event": "recording_synced",
                "call_sid": call_sid,
                "recording_url": recording_url,
                "transcript": transcript
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.webhook_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    success = response.status in [200, 201]
                    if success:
                        logger.info(f"Synced recording for {call_sid}")
                    return success

        except Exception as e:
            logger.error(f"Failed to sync recording: {e}")
            return False


# Global service instance
crm_service = CRMService()
