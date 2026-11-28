"""CLAP embedding service for audio and text embeddings.

Uses laion/larger_clap_general from HuggingFace Transformers.
Produces 512-dimensional embeddings for both audio and text in the same vector space.
"""

import logging
from pathlib import Path
from typing import List, Optional, Union

import numpy as np
import torch
import torchaudio
from transformers import ClapModel, ClapProcessor

from core.config import settings

logger = logging.getLogger(__name__)

# CLAP expects 48 kHz audio
CLAP_SAMPLE_RATE = 48000
EMBEDDING_DIM = 512


class CLAPEmbeddingService:
    """Service for generating CLAP embeddings from audio files and text queries."""

    def __init__(
        self,
        model_id: Optional[str] = None,
        device: Optional[str] = None,
        load_model: bool = True,
    ):
        """Initialize the CLAP embedding service.

        Args:
            model_id: HuggingFace model ID (defaults to settings.CLAP_MODEL_ID)
            device: torch device ('cpu', 'cuda', or None for auto-detect)
            load_model: If False, skips loading model weights (useful for testing)
        """
        self.model_id = model_id or settings.CLAP_MODEL_ID
        self.device = device or settings.DEVICE or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model: Optional[ClapModel] = None
        self.processor: Optional[ClapProcessor] = None
        self._loaded = False

        if load_model:
            self.load_model()

    def load_model(self) -> None:
        """Load CLAP model and processor from HuggingFace."""
        if self._loaded:
            logger.warning("CLAP model already loaded")
            return

        logger.info(f"Loading CLAP model: {self.model_id} on device: {self.device}")
        try:
            self.processor = ClapProcessor.from_pretrained(self.model_id)
            self.model = ClapModel.from_pretrained(self.model_id)
            self.model.to(self.device)
            self.model.eval()
            self._loaded = True
            logger.info("CLAP model loaded successfully")
        except Exception as e:
            logger.error(f"Failed to load CLAP model: {e}")
            raise

    def _ensure_loaded(self) -> None:
        """Ensure model is loaded before inference."""
        if not self._loaded or self.model is None or self.processor is None:
            self.load_model()

    def _load_and_resample_audio(self, audio_path: Union[str, Path]) -> torch.Tensor:
        """Load audio file and resample to CLAP's expected 48 kHz.

        Args:
            audio_path: Path to audio file

        Returns:
            Waveform tensor of shape [1, samples] at 48 kHz
        """
        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        waveform, sample_rate = torchaudio.load(str(audio_path))

        # Convert to mono if stereo
        if waveform.shape[0] > 1:
            waveform = torch.mean(waveform, dim=0, keepdim=True)

        # Resample to 48 kHz if needed
        if sample_rate != CLAP_SAMPLE_RATE:
            resampler = torchaudio.transforms.Resample(
                orig_freq=sample_rate, new_freq=CLAP_SAMPLE_RATE
            )
            waveform = resampler(waveform)

        return waveform

    @torch.no_grad()
    def embed_audio(self, audio_path: Union[str, Path]) -> np.ndarray:
        """Generate a 512-dimensional embedding from an audio file.

        Args:
            audio_path: Path to audio file (wav, mp3, flac, etc.)

        Returns:
            Normalized embedding vector of shape [512]
        """
        self._ensure_loaded()

        waveform = self._load_and_resample_audio(audio_path)

        # Process audio for CLAP
        inputs = self.processor(
            audios=waveform.numpy(),
            sampling_rate=CLAP_SAMPLE_RATE,
            return_tensors="pt",
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        # Get audio embeddings
        audio_features = self.model.get_audio_features(**inputs)
        # audio_features shape: [1, 512]

        # Normalize
        embedding = torch.nn.functional.normalize(audio_features, p=2, dim=-1)
        embedding = embedding.cpu().numpy().flatten()

        return embedding.astype(np.float32)

    @torch.no_grad()
    def embed_audio_batch(self, audio_paths: List[Union[str, Path]]) -> np.ndarray:
        """Generate embeddings for multiple audio files.

        Args:
            audio_paths: List of paths to audio files

        Returns:
            Array of normalized embeddings of shape [n, 512]
        """
        self._ensure_loaded()

        waveforms = []

        for path in audio_paths:
            waveform = self._load_and_resample_audio(path)
            waveforms.append(waveform)

        # Pad waveforms to same length for batching
        max_len = max(w.shape[1] for w in waveforms)
        padded = []
        for w in waveforms:
            if w.shape[1] < max_len:
                padding = torch.zeros(1, max_len - w.shape[1])
                w = torch.cat([w, padding], dim=1)
            padded.append(w)

        batch_waveform = torch.cat(padded, dim=0)  # [n, 1, samples]

        inputs = self.processor(
            audios=batch_waveform.numpy(),
            sampling_rate=CLAP_SAMPLE_RATE,
            return_tensors="pt",
            padding=True,
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        audio_features = self.model.get_audio_features(**inputs)  # [n, 512]
        embeddings = torch.nn.functional.normalize(audio_features, p=2, dim=-1)
        embeddings = embeddings.cpu().numpy().astype(np.float32)

        return embeddings

    @torch.no_grad()
    def embed_text(self, text: str) -> np.ndarray:
        """Generate a 512-dimensional embedding from a text query.

        Args:
            text: Text description (e.g., "upbeat jazz with saxophone")

        Returns:
            Normalized embedding vector of shape [512]
        """
        self._ensure_loaded()

        if not text or not text.strip():
            raise ValueError("Text query cannot be empty")

        inputs = self.processor(
            text=[text.strip()],
            return_tensors="pt",
            padding=True,
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        text_features = self.model.get_text_features(**inputs)  # [1, 512]
        embedding = torch.nn.functional.normalize(text_features, p=2, dim=-1)
        embedding = embedding.cpu().numpy().flatten()

        return embedding.astype(np.float32)

    @torch.no_grad()
    def embed_text_batch(self, texts: List[str]) -> np.ndarray:
        """Generate embeddings for multiple text queries.

        Args:
            texts: List of text descriptions

        Returns:
            Array of normalized embeddings of shape [n, 512]
        """
        self._ensure_loaded()

        if not texts:
            return np.empty((0, EMBEDDING_DIM), dtype=np.float32)

        inputs = self.processor(
            text=[t.strip() for t in texts],
            return_tensors="pt",
            padding=True,
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        text_features = self.model.get_text_features(**inputs)  # [n, 512]
        embeddings = torch.nn.functional.normalize(text_features, p=2, dim=-1)
        embeddings = embeddings.cpu().numpy().astype(np.float32)

        return embeddings

    def cosine_similarity(self, embedding_a: np.ndarray, embedding_b: np.ndarray) -> float:
        """Compute cosine similarity between two embeddings.

        Since CLAP embeddings are already L2-normalized, this is just dot product.
        """
        return float(np.dot(embedding_a, embedding_b))


# Singleton instance for use across the application
_clap_service: Optional[CLAPEmbeddingService] = None


def get_clap_service() -> CLAPEmbeddingService:
    """Get or create a singleton CLAPEmbeddingService instance."""
    global _clap_service
    if _clap_service is None:
        _clap_service = CLAPEmbeddingService()
    return _clap_service