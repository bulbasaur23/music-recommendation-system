"""Audio fingerprinting for deduplication.

Generates a perceptual fingerprint hash from audio spectral features.
Used to detect duplicate tracks before embedding and storing in pgvector.
"""

import hashlib
import logging
from pathlib import Path
from typing import Optional, Union

import librosa
import numpy as np

logger = logging.getLogger(__name__)

# Fingerprint parameters
FINGERPRINT_SAMPLE_RATE = 8000  # Low sample rate is fine for fingerprinting
N_FFT = 2048
HOP_LENGTH = 512
N_MELS = 128
FINGERPRINT_DIM = 64  # Compressed fingerprint dimension


class AudioFingerprinter:
    """Generates and compares audio fingerprints for deduplication."""

    def __init__(
        self,
        sample_rate: int = FINGERPRINT_SAMPLE_RATE,
        n_fft: int = N_FFT,
        hop_length: int = HOP_LENGTH,
        n_mels: int = N_MELS,
        fingerprint_dim: int = FINGERPRINT_DIM,
    ):
        """Initialize the fingerprinter.

        Args:
            sample_rate: Target sample rate for fingerprinting
            n_fft: FFT window size
            hop_length: Hop length between frames
            n_mels: Number of mel bands
            fingerprint_dim: Dimension of compressed fingerprint vector
        """
        self.sample_rate = sample_rate
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.n_mels = n_mels
        self.fingerprint_dim = fingerprint_dim

    def generate_fingerprint(self, audio_path: Union[str, Path]) -> str:
        """Generate a hash-based fingerprint for an audio file.

        Args:
            audio_path: Path to audio file

        Returns:
            SHA-256 hex digest of the fingerprint vector
        """
        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        # Load audio at low sample rate (fingerprinting doesn't need high fidelity)
        y, sr = librosa.load(str(audio_path), sr=self.sample_rate, mono=True)

        if len(y) == 0 or np.all(y == 0):
            raise ValueError(f"Audio file is empty or silent: {audio_path}")

        # Compute mel spectrogram
        mel_spec = librosa.feature.melspectrogram(
            y=y,
            sr=sr,
            n_fft=self.n_fft,
            hop_length=self.hop_length,
            n_mels=self.n_mels,
        )

        # Convert to log scale (dB)
        log_mel = librosa.power_to_db(mel_spec, ref=np.max)

        # Create fingerprint by taking statistical summaries across time
        # This makes it robust to small timing differences
        fingerprint_vector = self._compress_to_fingerprint(log_mel)

        # Hash to fixed-length string
        fingerprint_bytes = fingerprint_vector.tobytes()
        fingerprint_hash = hashlib.sha256(fingerprint_bytes).hexdigest()

        logger.info(f"Generated fingerprint for {audio_path}: {fingerprint_hash[:16]}...")
        return fingerprint_hash

    def _compress_to_fingerprint(self, log_mel: np.ndarray) -> np.ndarray:
        """Compress log-mel spectrogram into a fixed-dimension fingerprint.

        Uses mean and std across time for each mel band, then projects
        down to fingerprint_dim using random projection (deterministic).

        Args:
            log_mel: Log-mel spectrogram of shape [n_mels, time_frames]

        Returns:
            Fingerprint vector of shape [fingerprint_dim]
        """
        # Statistical summary across time: [n_mels, 2] (mean, std per band)
        mel_mean = np.mean(log_mel, axis=1)
        mel_std = np.std(log_mel, axis=1)
        stats = np.concatenate([mel_mean, mel_std])  # [n_mels * 2]

        # Deterministic random projection to fingerprint_dim
        # Use a fixed seed so the same audio always produces the same fingerprint
        rng = np.random.RandomState(42)
        projection_matrix = rng.randn(len(stats), self.fingerprint_dim)

        # Project and normalize
        fingerprint = stats @ projection_matrix
        fingerprint = fingerprint / (np.linalg.norm(fingerprint) + 1e-10)

        return fingerprint.astype(np.float32)

    def compute_similarity(self, hash_a: str, hash_b: str) -> float:
        """Compute similarity between two fingerprint hashes.

        Since we use SHA-256 hashes, exact match = 1.0, different = 0.0.
        For near-duplicate detection, compare the raw vectors instead.

        Args:
            hash_a: First fingerprint hash
            hash_b: Second fingerprint hash

        Returns:
            1.0 if identical, 0.0 otherwise
        """
        return 1.0 if hash_a == hash_b else 0.0

    def generate_fingerprint_vector(self, audio_path: Union[str, Path]) -> np.ndarray:
        """Generate the raw fingerprint vector (before hashing).

        Useful for near-duplicate detection with cosine similarity.

        Args:
            audio_path: Path to audio file

        Returns:
            Normalized fingerprint vector of shape [fingerprint_dim]
        """
        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        y, sr = librosa.load(str(audio_path), sr=self.sample_rate, mono=True)

        if len(y) == 0 or np.all(y == 0):
            raise ValueError(f"Audio file is empty or silent: {audio_path}")

        mel_spec = librosa.feature.melspectrogram(
            y=y,
            sr=sr,
            n_fft=self.n_fft,
            hop_length=self.hop_length,
            n_mels=self.n_mels,
        )

        log_mel = librosa.power_to_db(mel_spec, ref=np.max)
        return self._compress_to_fingerprint(log_mel)


# Singleton instance
_fingerprinter: Optional[AudioFingerprinter] = None


def get_fingerprinter() -> AudioFingerprinter:
    """Get or create a singleton AudioFingerprinter instance."""
    global _fingerprinter
    if _fingerprinter is None:
        _fingerprinter = AudioFingerprinter()
    return _fingerprinter