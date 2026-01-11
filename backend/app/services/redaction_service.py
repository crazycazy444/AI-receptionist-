"""PII redaction service for PCI/HIPAA compliance."""
import logging
import re
from typing import List, Tuple, Optional
from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import RecognizerResult, OperatorConfig
from app.config.settings import settings

logger = logging.getLogger(__name__)


class RedactionService:
    """Service for redacting PII, PCI, and HIPAA data from text and audio transcripts."""

    def __init__(self):
        """Initialize redaction service."""
        self.analyzer = AnalyzerEngine()
        self.anonymizer = AnonymizerEngine()

    def analyze_pii(self, text: str, language: str = "en") -> List[RecognizerResult]:
        """
        Analyze text for PII entities.

        Args:
            text: Text to analyze
            language: Language code

        Returns:
            List of recognized PII entities
        """
        try:
            results = self.analyzer.analyze(
                text=text,
                language=language,
                entities=[
                    # PII (Personally Identifiable Information)
                    "PERSON",
                    "EMAIL_ADDRESS",
                    "PHONE_NUMBER",
                    "US_SSN",  # Social Security Number
                    "IBAN_CODE",  # Bank account
                    "IP_ADDRESS",

                    # HIPAA (Health Information)
                    "DATE_TIME",
                    "LOCATION",  # Can be healthcare facilities
                    "NRP",  # Non-restricted personal data

                    # PCI (Payment Card Industry)
                    "CREDIT_CARD",
                    "US_PASSPORT",
                    "US_DRIVER_LICENSE",
                ]
            )
            logger.info(f"Found {len(results)} PII entities")
            return results

        except Exception as e:
            logger.error(f"PII analysis failed: {e}")
            return []

    def redact_text(
        self,
        text: str,
        entities: Optional[List[RecognizerResult]] = None,
        language: str = "en"
    ) -> Tuple[str, List[str]]:
        """
        Redact PII from text.

        Args:
            text: Text to redact
            entities: Pre-analyzed entities (will analyze if None)
            language: Language code

        Returns:
            (redacted_text, list_of_redacted_types)
        """
        try:
            if entities is None:
                entities = self.analyze_pii(text, language)

            if not entities:
                return text, []

            # Anonymize using default redaction
            anonymized = self.anonymizer.anonymize(
                text=text,
                analyzer_results=entities,
                operators={"DEFAULT": OperatorConfig("replace", {"new_value": "[REDACTED]"})}
            )

            # Collect unique entity types
            redacted_types = list(set(entity.entity_type for entity in entities))

            logger.info(f"Redacted {len(entities)} entities of types: {redacted_types}")
            return anonymized.text, redacted_types

        except Exception as e:
            logger.error(f"Text redaction failed: {e}")
            return text, []

    def redact_credit_card(self, text: str) -> Tuple[str, bool]:
        """
        Specifically redact credit card numbers (PCI compliance).

        Args:
            text: Text to check

        Returns:
            (redacted_text, was_card_found)
        """
        # Pattern for credit cards (14-19 digits, with or without spaces/dashes)
        patterns = [
            r'\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b',  # 16 digits
            r'\b\d{4}[-\s]?\d{6}[-\s]?\d{5}\b',  # 15 digits (Amex)
            r'\b\d{13,19}\b',  # 13-19 consecutive digits
        ]

        redacted = text
        found = False

        for pattern in patterns:
            matches = re.findall(pattern, redacted)
            if matches:
                found = True
                # Redact showing only last 4 digits (common PCI practice)
                def replace_card(match):
                    card = re.sub(r'[-\s]', '', match.group())
                    if len(card) >= 4:
                        return '*' * (len(card) - 4) + card[-4:]
                    return '****'

                redacted = re.sub(pattern, replace_card, redacted)

        if found:
            logger.info("Redacted credit card numbers for PCI compliance")

        return redacted, found

    def redact_ssn(self, text: str) -> Tuple[str, bool]:
        """
        Redact Social Security Numbers.

        Args:
            text: Text to check

        Returns:
            (redacted_text, was_ssn_found)
        """
        # SSN patterns: XXX-XX-XXXX or XXXXXXXXX or XXX XX XXXX
        patterns = [
            r'\b\d{3}[-\s]?\d{2}[-\s]?\d{4}\b',
        ]

        redacted = text
        found = False

        for pattern in patterns:
            if re.search(pattern, redacted):
                found = True
                redacted = re.sub(pattern, '[REDACTED]', redacted)

        if found:
            logger.info("Redacted Social Security Numbers")

        return redacted, found

    def redact_email(self, text: str) -> Tuple[str, bool]:
        """
        Redact email addresses.

        Args:
            text: Text to check

        Returns:
            (redacted_text, was_email_found)
        """
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        matches = re.findall(email_pattern, text)

        if matches:
            redacted = re.sub(email_pattern, '[EMAIL REDACTED]', text)
            logger.info(f"Redacted {len(matches)} email addresses")
            return redacted, True

        return text, False

    def redact_phone_number(self, text: str) -> Tuple[str, bool]:
        """
        Redact phone numbers.

        Args:
            text: Text to check

        Returns:
            (redacted_text, was_phone_found)
        """
        # Various phone number formats
        patterns = [
            r'\+?1?[-.\s]?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}',  # US format
            r'\b\d{10}\b',  # 10 digits
        ]

        redacted = text
        found = False

        for pattern in patterns:
            if re.search(pattern, redacted):
                found = True
                # Show only area code for context
                def replace_phone(match):
                    phone = re.sub(r'[^\d]', '', match.group())
                    if len(phone) >= 3:
                        return phone[:3] + '-XXX-XXXX'
                    return '[PHONE REDACTED]'

                redacted = re.sub(pattern, replace_phone, redacted)

        if found:
            logger.info("Redacted phone numbers")

        return redacted, found

    def comprehensive_redaction(self, text: str, language: str = "en") -> Tuple[str, dict]:
        """
        Perform comprehensive redaction combining all methods.

        Args:
            text: Text to redact
            language: Language code

        Returns:
            (redacted_text, redaction_summary)
        """
        redacted = text
        summary = {
            "total_entities": 0,
            "entities_by_type": {},
            "redaction_methods": []
        }

        # 1. Presidio PII analysis
        entities = self.analyze_pii(text, language)
        if entities:
            redacted, redacted_types = self.redact_text(redacted, entities, language)
            summary["redaction_methods"].append("presidio")
            summary["entities_by_type"]["presidio"] = redacted_types
            summary["total_entities"] += len(entities)

        # 2. Specific PCI redactions
        redacted, had_cc = self.redact_credit_card(redacted)
        if had_cc:
            summary["redaction_methods"].append("credit_card")
            summary["entities_by_type"]["credit_card"] = True

        # 3. SSN redaction
        redacted, had_ssn = self.redact_ssn(redacted)
        if had_ssn:
            summary["redaction_methods"].append("ssn")
            summary["entities_by_type"]["ssn"] = True

        # 4. Email redaction
        redacted, had_email = self.redact_email(redacted)
        if had_email:
            summary["redaction_methods"].append("email")
            summary["entities_by_type"]["email"] = True

        # 5. Phone redaction
        redacted, had_phone = self.redact_phone_number(redacted)
        if had_phone:
            summary["redaction_methods"].append("phone")
            summary["entities_by_type"]["phone"] = True

        logger.info(f"Comprehensive redaction complete: {summary}")
        return redacted, summary

    def redact_transcript(self, transcript: str, language: str = "en") -> dict:
        """
        Redact a full call transcript.

        Args:
            transcript: Full transcript text
            language: Language code

        Returns:
            Dict with redacted transcript and metadata
        """
        redacted_text, summary = self.comprehensive_redaction(transcript, language)

        return {
            "original_length": len(transcript),
            "redacted_length": len(redacted_text),
            "redacted_text": redacted_text,
            "redaction_summary": summary,
            "compliance_met": summary["total_entities"] > 0 or len(summary["redaction_methods"]) > 0
        }


# Global service instance
redaction_service = RedactionService()
