"""WebRTC Voice Activity Detection service for handling interruptions."""
import logging
import webrtcvad
import numpy as np
from typing import List, Tuple, Optional
from app.config.settings import settings

logger = logging.getLogger(__name__)


class VADService:
    """Voice Activity Detection using WebRTC VAD."""

    def __init__(self, aggressiveness: int = 2):
        """
        Initialize VAD service.

        Args:
            aggressiveness: 0-3, higher = more sensitive to speech
        """
        self.vad = webrtcvad.Vad(aggressiveness)
        self.sample_rate = settings.sample_rate
        self.frame_duration_ms = 30  # Standard WebRTC VAD frame size

    def is_speech(self, frame: bytes) -> bool:
        """
        Determine if a frame contains speech.

        Args:
            frame: Audio frame bytes (must be self.frame_duration_ms at sample_rate)

        Returns:
            True if speech detected, False otherwise
        """
        try:
            return bool(self.vad.is_speech(frame, self.sample_rate))
        except Exception as e:
            logger.error(f"VAD error: {e}")
            return False

    def split_audio(self, audio_bytes: bytes) -> List[bytes]:
        """
        Split audio into frames for VAD processing.

        Args:
            audio_bytes: Raw audio data

        Returns:
            List of frames, each self.frame_duration_ms long
        """
        frame_size = int(self.sample_rate * self.frame_duration_ms / 1000 * 2)  # 2 bytes per sample (16-bit)
        frames = []

        for i in range(0, len(audio_bytes), frame_size):
            frame = audio_bytes[i:i + frame_size]
            if len(frame) < frame_size:
                frame = frame + b"\x00" * (frame_size - len(frame))  # Pad with zeros
            frames.append(frame)

        return frames

    def detect_speech_segments(
        self,
        audio_bytes: bytes,
        padding_ms: int = 300
    ) -> List[Tuple[float, float]]:
        """
        Detect speech segments in audio.

        Args:
            audio_bytes: Raw audio data
            padding_ms: Padding to add around speech segments (ms)

        Returns:
            List of (start_time, end_time) tuples in seconds
        """
        frames = self.split_audio(audio_bytes)
        speech_frames = [self.is_speech(frame) for frame in frames]

        segments = []
        in_speech = False
        start_idx = 0

        padding_frames = int(padding_ms / self.frame_duration_ms)

        for i, is_speech in enumerate(speech_frames):
            if is_speech and not in_speech:
                # Speech started
                in_speech = True
                start_idx = max(0, i - padding_frames)
            elif not is_speech and in_speech:
                # Speech ended
                in_speech = False
                end_idx = min(len(frames), i + padding_frames)
                segments.append((start_idx, end_idx))

        # Handle case where audio ends while still in speech
        if in_speech:
            end_idx = len(frames)
            segments.append((start_idx, end_idx))

        # Convert frame indices to seconds
        segment_times = []
        for start, end in segments:
            start_time = start * self.frame_duration_ms / 1000
            end_time = end * self.frame_duration_ms / 1000
            segment_times.append((start_time, end_time))

        return segment_times

    def detect_interruption(
        self,
        audio_bytes: bytes,
        check_interval_ms: int = 1000
    ) -> Tuple[bool, Optional[float]]:
        """
        Detect if caller interrupted the AI.

        Args:
            audio_bytes: Recent audio chunk to check
            check_interval_ms: How often to check for interruption

        Returns:
            (interruption_detected, interruption_time_seconds)
        """
        frames = self.split_audio(audio_bytes)
        frames_to_check = int(check_interval_ms / self.frame_duration_ms)

        # Check the most recent frames
        recent_frames = frames[-frames_to_check:] if len(frames) > frames_to_check else frames

        # Count speech frames
        speech_count = sum(1 for frame in recent_frames if self.is_speech(frame))

        # If significant portion has speech, it's an interruption
        threshold = len(recent_frames) * 0.7  # 70% of frames
        interrupted = speech_count >= threshold

        if interrupted:
            interruption_time = len(audio_bytes) / (self.sample_rate * 2)  # Convert to seconds
            logger.info(f"Interruption detected at {interruption_time:.2f}s")
            return True, interruption_time

        return False, None

    def calculate_speech_percentage(self, audio_bytes: bytes) -> float:
        """
        Calculate percentage of audio that contains speech.

        Args:
            audio_bytes: Raw audio data

        Returns:
            Percentage (0-100) of audio containing speech
        """
        frames = self.split_audio(audio_bytes)
        speech_frames = sum(1 for frame in frames if self.is_speech(frame))
        return (speech_frames / len(frames)) * 100 if frames else 0

    def find_longest_speech_segment(self, audio_bytes: bytes) -> Optional[Tuple[float, float]]:
        """
        Find the longest continuous speech segment.

        Useful for determining dominant utterance.
        """
        segments = self.detect_speech_segments(audio_bytes)

        if not segments:
            return None

        longest = max(segments, key=lambda s: s[1] - s[0])
        return longest


class InterruptionHandler:
    """Handle interruption logic during calls."""

    def __init__(self, vad_service: VADService):
        self.vad = vad_service
        self.is_speaking = False
        self.interruption_threshold = 0.7  # 70% of frames with speech

    def should_interrupt_ai(self, audio_chunk: bytes) -> bool:
        """
        Determine if AI should stop speaking due to caller interruption.

        Args:
            audio_chunk: Audio chunk from caller

        Returns:
            True if AI should interrupt itself
        """
        speech_percentage = self.vad.calculate_speech_percentage(audio_chunk)
        return speech_percentage > self.interruption_threshold

    def get_interruption_offset(self, audio_chunk: bytes) -> float:
        """
        Get the time offset where interruption occurred.

        Returns:
            Offset in seconds from start of audio chunk
        """
        segments = self.vad.detect_speech_segments(audio_chunk)
        if segments:
            return segments[0][0]  # First speech segment start
        return 0.0


# Global service instance
vad_service = VADService(aggressiveness=2)
interruption_handler = InterruptionHandler(vad_service)
