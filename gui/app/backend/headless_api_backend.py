"""
Fallback shim — delegates to the canonical srv location.
Exists so legacy_candidates resolution never falls through to a missing path.
"""
import runpy
import os

_SRV = os.path.join(os.path.dirname(__file__), "srv", "headless_api_backend.py")
runpy.run_path(_SRV, run_name="__main__")
