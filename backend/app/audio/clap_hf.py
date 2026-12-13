"""The real CLAP backend: Hugging Face ``transformers`` + CPU PyTorch.

Imported lazily (only when the embedder first needs the model), so importing
the app, running unit tests or the worker's DB code never pays for torch.
"""

import logging
import os
import time

import numpy as np
import torch
from transformers import ClapModel, ClapProcessor

from app.audio.clap import CLAP_SAMPLE_RATE

logger = logging.getLogger(__name__)

# If a revision only has a pickle .bin, transformers starts a background thread that
# downloads a safetensors copy from the Hub's converter-bot pull request (refs/pr/N,
# unmerged) "for next time": hundreds of MB we never use, in a non-daemon thread that
# keeps the process alive until it finishes. We load safetensors directly; keep it off.
os.environ.setdefault("DISABLE_SAFETENSORS_CONVERSION", "1")


class HFClapBackend:
    def __init__(
        self,
        model_id: str,
        revision: str,
        batch_size: int = 8,
        num_threads: int | None = None,
    ) -> None:
        if num_threads:
            torch.set_num_threads(num_threads)
        start = time.perf_counter()
        # revision = a commit hash: the weights can't change under us.
        # safetensors = raw tensors only: unlike a pickle .bin, loading can't run code.
        self.model = ClapModel.from_pretrained(
            model_id, revision=revision, use_safetensors=True
        ).eval()
        self.processor = ClapProcessor.from_pretrained(model_id, revision=revision)
        self.batch_size = batch_size
        logger.info(
            "clap_model_loaded",
            extra={
                "model_id": model_id,
                "revision": revision,
                "seconds": round(time.perf_counter() - start, 2),
            },
        )

    @property
    def logit_scale(self) -> float:
        # audio->text temperature learned during contrastive training: e^(logit_scale_a)
        return float(self.model.logit_scale_a.detach().exp())

    @torch.inference_mode()  # no autograd bookkeeping: less memory, faster
    def embed_audio(self, chunks: list[np.ndarray]) -> np.ndarray:
        out = []
        for i in range(0, len(chunks), self.batch_size):
            inputs = self.processor(
                audio=chunks[i : i + self.batch_size],
                sampling_rate=CLAP_SAMPLE_RATE,
                return_tensors="pt",
            )
            # Fusion models: when no clip in a batch exceeds 10 s, the feature extractor
            # flags a RANDOM clip as "longer" (a training trick) and sends it down the
            # fusion branch. Our chunks are never longer than 10 s, so all flags are False:
            # correct, and deterministic.
            if "is_longer" in inputs:
                inputs["is_longer"] = torch.zeros_like(inputs["is_longer"])
            out.append(self.model.get_audio_features(**inputs).pooler_output.numpy())
        return np.concatenate(out)

    @torch.inference_mode()
    def embed_text(self, texts: list[str]) -> np.ndarray:
        inputs = self.processor(text=texts, return_tensors="pt", padding=True)
        return self.model.get_text_features(**inputs).pooler_output.numpy()
