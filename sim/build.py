"""Compiles the rules engine with the C++ compiler of the project environment (ziglang)."""
import subprocess
import sys
from pathlib import Path

here = Path(__file__).parent
subprocess.run([sys.executable, "-m", "ziglang", "c++", "-std=c++17", "-O3", "-march=native",
                "-Wall", "-Wextra", "-Wno-unused-parameter", "-fno-sanitize=undefined",
                "-shared", "-fPIC", str(here / "engine.cpp"), "-o", str(here / "libveng.so")],
               check=True)
print("built", here / "libveng.so")
