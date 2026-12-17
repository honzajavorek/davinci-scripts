"""Beat and downbeat detection with beat_this"""

from dataclasses import dataclass

import numpy as np
import torch
from beat_this.inference import Audio2Frames
from beat_this.model.postprocessor import Postprocessor

FRAME_RATE = 50.0


@dataclass(frozen=True)
class Detection:
    beats: np.ndarray  # seconds
    downbeats: np.ndarray  # seconds
    downbeat_activation: np.ndarray  # sigmoid of the downbeat logits per frame
    frame_rate: float


def _default_device() -> str:
    return "mps" if torch.backends.mps.is_available() else "cpu"


class Detector:
    """Loads the beat_this model once and runs it on audio"""

    def __init__(self, device: str | None = None):
        self.device = device or _default_device()
        self._frames = Audio2Frames(checkpoint_path="final0", device=self.device)
        self._postprocessor = Postprocessor(type="minimal", fps=int(FRAME_RATE))

    def __call__(self, signal: np.ndarray, sr: int) -> Detection:
        beat_logits, downbeat_logits = self._frames(signal, sr)
        beats, downbeats = self._postprocessor(beat_logits, downbeat_logits)
        activation = torch.sigmoid(downbeat_logits).cpu().numpy()
        return Detection(
            np.asarray(beats, dtype=float),
            np.asarray(downbeats, dtype=float),
            activation,
            FRAME_RATE,
        )
