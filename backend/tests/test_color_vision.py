"""The color lenses must match the published model, and the studio, server, and extension must agree."""
from __future__ import annotations

import io
import re
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.personas import COLOR_VISION_MATRICES, degrade_for_color_blind


def _see(color: tuple[int, int, int], mode: str) -> tuple[int, int, int]:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, format="JPEG", quality=100)
    return Image.open(io.BytesIO(degrade_for_color_blind(buf.getvalue(), 1.0, mode))).convert("RGB").getpixel((32, 32))


@pytest.mark.parametrize(
    ("color", "mode", "expected"),
    [
        ((0x16, 0xA3, 0x4A), "deuteranopia", (0x95, 0x89, 0x51)),
        ((0xDC, 0x26, 0x26), "deuteranopia", (0x8F, 0x80, 0x1B)),
        ((0xDC, 0xFC, 0xE7), "deuteranopia", (0xF6, 0xF3, 0xE8)),
        ((0xFE, 0xE2, 0xE2), "protanopia", (0xE7, 0xE5, 0xE2)),
    ],
)
def test_lens_matches_machado_2009(color, mode, expected):
    assert all(abs(a - b) <= 5 for a, b in zip(_see(color, mode), expected)), _see(color, mode)


@pytest.mark.parametrize("mode", sorted(COLOR_VISION_MATRICES))
def test_white_and_gray_stay_neutral(mode):
    for level in (255, 128):
        seen = _see((level, level, level), mode)
        assert all(abs(v - level) <= 3 for v in seen), seen


def test_studio_and_extension_use_the_same_values():
    studio = (ROOT / "frontend" / "src" / "utils" / "colorVision.ts").read_text(encoding="utf-8")
    extension = (ROOT / "extension" / "content" / "patcher.js").read_text(encoding="utf-8")
    for mode, matrix in COLOR_VISION_MATRICES.items():
        block = re.search(rf"{mode}: \[(.*?)\]", studio, re.S)[1]
        assert tuple(float(v) for v in re.findall(r"-?[\d.]+", block)) == matrix
        rows = "  ".join(" ".join(f"{v:g}" for v in matrix[i : i + 3]) + " 0 0" for i in (0, 3, 6))
        assert rows in extension


def test_extension_aid_moves_the_lost_difference_to_visible_channels():
    extension = (ROOT / "extension" / "content" / "patcher.js").read_text(encoding="utf-8")
    block = extension[extension.index("function mountDaltonizeSvg") :]
    move = ((0, 0, 0), (0.7, 1, 0), (0.7, 0, 1))
    for mode, s in COLOR_VISION_MATRICES.items():
        values = [float(v) for v in re.search(rf'{mode}: "([^"]+)"', block)[1].split()]
        aid = [values[row * 5 + col] for row in range(3) for col in range(3)]
        for row in range(3):
            for col in range(3):
                lost = sum(move[row][k] * ((k == col) - s[3 * k + col]) for k in range(3))
                assert aid[3 * row + col] == pytest.approx((row == col) + lost, abs=1e-3)
