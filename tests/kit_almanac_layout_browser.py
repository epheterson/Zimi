"""Shared by the modules that build on almanac layout browser: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from browser_slots import WEBGL_ARGS
GL_ARGS = (
    []
    if sys.platform == "darwin"
    else WEBGL_ARGS + ['--disable-accelerated-2d-canvas']
)
PLACE = {"lat": 37.7749, "lon": -122.4194, "name": "San Francisco"}
POLL_MS = 100
