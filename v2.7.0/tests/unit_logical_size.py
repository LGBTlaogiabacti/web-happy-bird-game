#!/usr/bin/env python3
"""Unit test for the browser/display sizing rule in game/main.py.

Run with a Python that has pygame-ce installed (SDL dummy drivers are used):
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python tests/unit_logical_size.py
"""
import importlib.util
import os
from pathlib import Path

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

main_py = Path(__file__).resolve().parent.parent / 'game' / 'main.py'
spec = importlib.util.spec_from_file_location('hb_web_main', str(main_py))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
assert mod.IS_WEB is False
f = mod.Display.logical_size

cases = [((390, 844), (400, 866)), ((844, 390), (1298, 600)), ((375, 667), (400, 711)),
         ((412, 915), (412, 915)), ((900, 426), (1268, 600)), ((500, 346), (867, 600)),
         ((1280, 814), (1280, 814)), ((400, 600), (400, 600)), ((399, 600), (400, 602)),
         ((400, 599), (401, 600)), ((320, 480), (400, 600)), ((768, 1024), (768, 1024)),
         ((1366, 768), (1366, 768)), ((1000, 500), (1200, 600)), ((2560, 1440), (2560, 1440)),
         ((390, 500), (468, 600)), ((600, 400), (900, 600)), ((400, 300), (800, 600))]
for (rw, rh), exp in cases:
    got = f(rw, rh)
    aspect_ok = abs((got[0] / got[1]) - (rw / rh)) < 0.004
    print(f'{rw}x{rh} -> {got}  expected {exp}  aspect_ok={aspect_ok}')
    assert got == exp and aspect_ok

# Viewports below the native 400x600 minimum follow the Android SCALED rule on phone aspect ratios.
for rw, rh in [(390, 844), (844, 390), (375, 667), (360, 800), (800, 360), (320, 480), (600, 400)]:
    if rw < rh:
        exp = (400, max(600, round(400 * rh / rw)))
    else:
        exp = (max(400, round(600 * rw / rh)), 600)
    got = f(rw, rh)
    print(f'android-rule {rw}x{rh}: got {got}, expected {exp}')
    assert got == exp

# Viewports of at least 400x600 keep native desktop 1:1 pixels.
for rw, rh in [(400, 600), (412, 915), (500, 764), (700, 814), (1280, 814), (1366, 682), (2560, 1440)]:
    assert f(rw, rh) == (rw, rh)
    print(f'native 1:1 {rw}x{rh}: ok')

print('LOGICAL SIZE UNIT TEST OK')
