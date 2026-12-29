# -*- coding: utf-8 -*-
"""SM-FTEO shared common package (Phase 0 preflight).

Experiments E0..E8 import from this package only; the core operator, bias
law, baselines, synthesis, metrics, framing/STFT and I/O live here.
"""

from . import smfteo_core, baselines, synth, metrics, io_utils  # noqa: F401
from .smfteo_core import (  # noqa: F401
    frame_params,
    frame_signal,
    stft,
)
