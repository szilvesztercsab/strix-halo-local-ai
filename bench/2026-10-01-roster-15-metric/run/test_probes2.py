#!/usr/bin/env python3
"""Wrapper so the gate can be invoked from either directory. The real cases
live in probes/test_probes2.py, next to the battery they exercise."""
import pathlib, subprocess, sys
real = pathlib.Path(__file__).resolve().parent.parent / "probes" / "test_probes2.py"
sys.exit(subprocess.run([sys.executable, str(real)]).returncode)
