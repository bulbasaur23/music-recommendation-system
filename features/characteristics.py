"""librosa-based audio characteristics analyzer.

Extracts timbre, harmony, dynamics, and rhythm features from audio files.
Outputs normalized statistics per characteristic group for use in on/off
filtering and explainability.
"""

import logging
from pathlib import Path
from typing import Dict, List, Optional, Union

import librosa
import numpy as np

logger = logging.getLogger(__name__)

# Default sample rate for analysis
ANALYSIS_SAMPLE_RATE = 22050


class CharacteristicsAnalyzer:
    """Analyzes audio characteristics: timbre, harmony, dynamics, rhythm."""

    def __init__(self, sample_rate: int = ANALYSIS_SAMPLE_RATE):
        """Initialize the analyzer.

        Args:
            sample_rate: Target sample rate for analysis (librosa will resample)
        """
        self.sample_rate = sample_rate

    def analyze(self, audio_path: Union[str, Path]) -> Dict[str, dict]:
        """Run full characteristic analysis on an audio file.

        Args:
            audio_path: Path to audio file

        Returns:
            Dictionary with keys: timbre, harmony, dynamics, rhythm.
            Each contains normalized statistics (0-1 range where applicable).
        """
        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        # Load audio
        y, sr = librosa.load(str(audio_path), sr=self.sample_rate, mono=True)

        if len(y) == 0 or np.all(y == 0):
            raise ValueError(f"Audio file is empty or silent: {audio_path}")

        return {
            "timbre": self._analyze_timbre(y, sr),
            "harmony": self._analyze_harmony(y, sr),
            "dynamics": self._analyze_dynamics(y, sr),
            "rhythm": self._analyze_rhythm(y, sr),
        }

    # ------------------------------------------------------------------
    # Timbre: tonal quality, color, brightness, warmth
    # ------------------------------------------------------------------
    def _analyze_timbre(self, y: np.ndarray, sr: int) -> dict:
        """Extract timbre-related features.

        Timbre describes the "color" or "quality" of sound — what makes a
        piano sound different from a guitar even at the same pitch.
        """
        # MFCCs (Mel-frequency cepstral coefficients) — spectral envelope shape
        mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
        mfcc_mean = np.mean(mfcc, axis=1)
        mfcc_std = np.std(mfcc, axis=1)

        # Spectral centroid — "brightness" (higher = brighter)
        spectral_centroid = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
        centroid_mean = float(np.mean(spectral_centroid))
        centroid_std = float(np.std(spectral_centroid))

        # Spectral bandwidth — spread of spectrum around centroid
        spectral_bandwidth = librosa.feature.spectral_bandwidth(y=y, sr=sr)[0]
        bandwidth_mean = float(np.mean(spectral_bandwidth))

        # Zero-crossing rate — noisiness / percussiveness
        zcr = librosa.feature.zero_crossing_rate(y)[0]
        zcr_mean = float(np.mean(zcr))

        # Spectral rolloff — frequency below which most energy lies
        rolloff = librosa.feature.spectral_rolloff(y=y, sr=sr)[0]
        rolloff_mean = float(np.mean(rolloff))

        return {
            "mfcc_mean": mfcc_mean.tolist(),
            "mfcc_std": mfcc_std.tolist(),
            "spectral_centroid_mean": centroid_mean,
            "spectral_centroid_std": centroid_std,
            "spectral_brightness_normalized": self._normalize_brightness(centroid_mean),
            "spectral_bandwidth_mean": bandwidth_mean,
            "zero_crossing_rate_mean": zcr_mean,
            "spectral_rolloff_mean": rolloff_mean,
        }

    # ------------------------------------------------------------------
    # Harmony: pitch content, chords, key, consonance
    # ------------------------------------------------------------------
    def _analyze_harmony(self, y: np.ndarray, sr: int) -> dict:
        """Extract harmony-related features.

        Harmony describes pitch relationships — chords, key, and consonance.
        """
        # Chroma STFT — 12-bin pitch class profile
        chroma = librosa.feature.chroma_stft(y=y, sr=sr)
        chroma_mean = np.mean(chroma, axis=1)
        chroma_std = np.std(chroma, axis=1)

        # Key estimation — strongest chroma bin
        key_index = int(np.argmax(chroma_mean))
        key_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        estimated_key = key_names[key_index]

        # Harmonic-percussive separation — ratio of harmonic energy
        y_harmonic, _ = librosa.effects.hpss(y)
        harmonic_energy = float(np.sum(y_harmonic ** 2))
        total_energy = float(np.sum(y ** 2)) + 1e-10
        harmonic_ratio = harmonic_energy / total_energy

        # Chroma variance — chord stability / complexity
        chroma_variance = float(np.var(chroma_mean))

        return {
            "chroma_mean": chroma_mean.tolist(),
            "chroma_std": chroma_std.tolist(),
            "estimated_key": estimated_key,
            "key_index": key_index,
            "harmonic_ratio": harmonic_ratio,
            "chroma_variance": chroma_variance,
        }

    # ------------------------------------------------------------------
    # Dynamics: loudness, volume variation, compression
    # ------------------------------------------------------------------
    def _analyze_dynamics(self, y: np.ndarray, sr: int) -> dict:
        """Extract dynamics-related features.

        Dynamics describes loudness and volume variation over time.
        """
        # RMS energy — perceived loudness
        rms = librosa.feature.rms(y=y)[0]
        rms_mean = float(np.mean(rms))
        rms_std = float(np.std(rms))

        # Peak-to-RMS ratio — dynamic range / compression indicator
        peak = float(np.max(np.abs(y)))
        peak_to_rms_ratio = peak / (rms_mean + 1e-10)

        # Dynamic range (dB) — difference between loud and quiet sections
        rms_db = librosa.amplitude_to_db(rms, ref=np.max)
        dynamic_range_db = float(np.max(rms_db) - np.min(rms_db))

        return {
            "rms_mean": rms_mean,
            "rms_std": rms_std,
            "rms_db_mean": float(np.mean(rms_db)),
            "peak_to_rms_ratio": peak_to_rms_ratio,
            "dynamic_range_db": dynamic_range_db,
            "loudness_normalized": self._normalize_loudness(rms_mean),
        }

    # ------------------------------------------------------------------
    # Rhythm: tempo, beat, onset patterns
    # ------------------------------------------------------------------
    def _analyze_rhythm(self, y: np.ndarray, sr: int) -> dict:
        """Extract rhythm-related features.

        Rhythm describes temporal patterns — tempo, beats, and onsets.
        """
        # Tempo estimation (BPM)
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
        tempo_bpm = float(tempo)

        # Onset strength — how strong note attacks are
        onset_env = librosa.onset.onset_strength(y=y, sr=sr)
        onset_mean = float(np.mean(onset_env))
        onset_std = float(np.std(onset_env))

        # Beat tracking — positions of beats
        _, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
        beat_count = len(beat_frames)

        # Tempogram — tempo variation over time
        tempogram = librosa.feature.tempogram(y=y, sr=sr)
        tempogram_mean = float(np.mean(tempogram))

        return {
            "tempo_bpm": tempo_bpm,
            "tempo_normalized": self._normalize_tempo(tempo_bpm),
            "onset_strength_mean": onset_mean,
            "onset_strength_std": onset_std,
            "beat_count": beat_count,
            "tempogram_mean": tempogram_mean,
        }

    # ------------------------------------------------------------------
    # Normalization helpers (0-1 range for filter weights)
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize_brightness(centroid: float) -> float:
        """Normalize spectral centroid to 0-1 brightness score.

        Typical speech: ~1000-3000 Hz
        Bright sounds: >4000 Hz
        Dark sounds: <1000 Hz
        """
        # Logistic-style normalization centered at 2000 Hz
        return float(1.0 / (1.0 + np.exp(-(centroid - 2000.0) / 1000.0)))

    @staticmethod
    def _normalize_loudness(rms: float) -> float:
        """Normalize RMS energy to 0-1 loudness score."""
        return float(1.0 / (1.0 + np.exp(-(rms - 0.1) / 0.05)))

    @staticmethod
    def _normalize_tempo(tempo_bpm: float) -> float:
        """Normalize tempo to 0-1 scale.

        60 BPM = slow (0.0), 180 BPM = fast (1.0)
        """
        return float(np.clip((tempo_bpm - 60.0) / 120.0, 0.0, 1.0))

    def get_characteristic_groups(self) -> List[str]:
        """Return the four characteristic group names."""
        return ["timbre", "harmony", "dynamics", "rhythm"]

    def get_filter_subcategories(self) -> Dict[str, List[str]]:
        """Return filterable subcategories per characteristic group.

        These map to on/off toggles in the UI (T8).
        """
        return {
            "timbre": [
                "brightness",
                "warmth",
                "roughness",
                "vocal_like",
            ],
            "harmony": [
                "major_minor",
                "chord_complexity",
                "key_stability",
            ],
            "dynamics": [
                "loudness",
                "dynamic_range",
                "compression",
            ],
            "rhythm": [
                "tempo",
                "beat_strength",
                "syncopation",
            ],
        }


# Singleton instance
_analyzer: Optional[CharacteristicsAnalyzer] = None


def get_analyzer() -> CharacteristicsAnalyzer:
    """Get or create a singleton CharacteristicsAnalyzer instance."""
    global _analyzer
    if _analyzer is None:
        _analyzer = CharacteristicsAnalyzer()
    return _analyzer