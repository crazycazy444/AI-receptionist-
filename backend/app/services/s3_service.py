"""AWS S3 service for encrypted audio recording storage."""
import logging
import boto3
import hashlib
from typing import Optional
from datetime import datetime
from cryptography.fernet import Fernet
from app.config.settings import settings
from app.models.schemas import RecordingMetadata, LanguageCode

logger = logging.getLogger(__name__)


class S3Service:
    """Service for encrypted audio recording storage in S3."""

    def __init__(self):
        """Initialize S3 client and encryption."""
        self.s3_client = boto3.client(
            "s3",
            region_name=settings.aws_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key
        )
        self.bucket_name = settings.s3_bucket
        self.encryption_key = settings.encryption_key.encode() if settings.encryption_key else None

    def _get_cipher(self) -> Optional[Fernet]:
        """Get encryption cipher."""
        if self.encryption_key:
            try:
                return Fernet(self.encryption_key)
            except Exception as e:
                logger.error(f"Failed to create encryption cipher: {e}")
        return None

    def encrypt_audio(self, audio_data: bytes) -> bytes:
        """Encrypt audio data before upload."""
        cipher = self._get_cipher()
        if cipher:
            try:
                encrypted = cipher.encrypt(audio_data)
                logger.debug(f"Encrypted {len(audio_data)} bytes to {len(encrypted)} bytes")
                return encrypted
            except Exception as e:
                logger.error(f"Encryption failed: {e}")
        return audio_data

    def decrypt_audio(self, encrypted_data: bytes) -> bytes:
        """Decrypt audio data after download."""
        cipher = self._get_cipher()
        if cipher:
            try:
                decrypted = cipher.decrypt(encrypted_data)
                logger.debug(f"Decrypted {len(encrypted_data)} bytes to {len(decrypted)} bytes")
                return decrypted
            except Exception as e:
                logger.error(f"Decryption failed: {e}")
        return encrypted_data

    def _calculate_checksum(self, data: bytes) -> str:
        """Calculate SHA-256 checksum of data."""
        return hashlib.sha256(data).hexdigest()

    def _generate_s3_key(
        self,
        call_sid: str,
        timestamp: datetime,
        language: LanguageCode = LanguageCode.EN
    ) -> str:
        """Generate S3 object key for recording."""
        date_str = timestamp.strftime("%Y/%m/%d")
        return f"recordings/{date_str}/{call_sid}_{timestamp.strftime('%H%M%S')}.{language.value}.enc"

    async def upload_recording(
        self,
        call_sid: str,
        audio_data: bytes,
        caller_number: str,
        start_time: datetime,
        end_time: datetime,
        language: LanguageCode = LanguageCode.EN,
        redacted: bool = True
    ) -> RecordingMetadata:
        """
        Upload encrypted recording to S3.

        Args:
            call_sid: Call identifier
            audio_data: Raw audio bytes (stereo)
            caller_number: Caller phone number
            start_time: Recording start time
            end_time: Recording end time
            language: Detected language
            redacted: Whether PII was redacted

        Returns:
            RecordingMetadata with S3 details
        """
        try:
            # Calculate duration
            duration_seconds = int((end_time - start_time).total_seconds())

            # Encrypt audio
            encrypted_audio = self.encrypt_audio(audio_data)

            # Calculate checksum
            checksum = self._calculate_checksum(encrypted_audio)

            # Generate S3 key
            s3_key = self._generate_s3_key(call_sid, start_time, language)

            # Upload to S3
            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=s3_key,
                Body=encrypted_audio,
                ContentType="audio/wav",
                Metadata={
                    "call_sid": call_sid,
                    "caller_number": caller_number,
                    "language": language.value,
                    "start_time": start_time.isoformat(),
                    "end_time": end_time.isoformat(),
                    "duration_seconds": str(duration_seconds),
                    "redacted": str(redacted),
                    "checksum": checksum
                },
                ServerSideEncryption="AES256"
            )

            logger.info(
                f"Uploaded recording {call_sid} to S3: {s3_key} "
                f"({len(audio_data)} bytes)"
            )

            return RecordingMetadata(
                call_sid=call_sid,
                caller_number=caller_number,
                start_time=start_time,
                end_time=end_time,
                duration_seconds=duration_seconds,
                language=language,
                has_redacted_pii=redacted,
                file_path=f"s3://{self.bucket_name}/{s3_key}",
                checksum=checksum
            )

        except Exception as e:
            logger.error(f"Failed to upload recording to S3: {e}")
            raise

    async def download_recording(self, call_sid: str, s3_key: str) -> Optional[bytes]:
        """Download and decrypt recording from S3."""
        try:
            response = self.s3_client.get_object(
                Bucket=self.bucket_name,
                Key=s3_key
            )

            encrypted_data = response["Body"].read()
            decrypted_audio = self.decrypt_audio(encrypted_data)

            logger.info(f"Downloaded recording {call_sid} from S3")
            return decrypted_audio

        except Exception as e:
            logger.error(f"Failed to download recording from S3: {e}")
            return None

    async def delete_recording(self, s3_key: str) -> bool:
        """Delete recording from S3."""
        try:
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=s3_key
            )
            logger.info(f"Deleted recording {s3_key} from S3")
            return True
        except Exception as e:
            logger.error(f"Failed to delete recording from S3: {e}")
            return False

    async def generate_presigned_url(
        self,
        s3_key: str,
        expiration_seconds: int = 3600
    ) -> Optional[str]:
        """Generate presigned URL for temporary access."""
        try:
            url = self.s3_client.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self.bucket_name,
                    "Key": s3_key
                },
                ExpiresIn=expiration_seconds
            )
            return url
        except Exception as e:
            logger.error(f"Failed to generate presigned URL: {e}")
            return None

    async def list_recordings_for_call(self, call_sid: str) -> list:
        """List all recordings for a specific call."""
        try:
            prefix = f"recordings/{call_sid.split('_')[0][:8]}/" if "_" in call_sid else "recordings/"

            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket_name,
                Prefix=prefix
            )

            recordings = []
            for obj in response.get("Contents", []):
                if call_sid in obj["Key"]:
                    recordings.append({
                        "key": obj["Key"],
                        "size": obj["Size"],
                        "last_modified": obj["LastModified"],
                        "url": f"s3://{self.bucket_name}/{obj['Key']}"
                    })

            return recordings

        except Exception as e:
            logger.error(f"Failed to list recordings: {e}")
            return []


# Global service instance
s3_service = S3Service()
