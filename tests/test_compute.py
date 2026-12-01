"""Exercise the real file-based computation process."""

import subprocess
import sys
from xml.etree import ElementTree

import pytest

SUCCESS = 0
INVALID = 2


@pytest.mark.parametrize(
    ("name", "code"),
    [("case_1.json", "5901234123457"), ("case_2.json", "4006381333931")],
)
def test_compute_emits_svg(name, code):
    """Both coursework examples produce actual SVG barcodes."""
    result = subprocess.run(
        [sys.executable, "-m", "practice3", "compute", f"examples/{name}"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == SUCCESS, result.stderr
    svg = ElementTree.fromstring(result.stdout)
    assert svg.tag.endswith("svg")
    assert code in result.stdout


@pytest.mark.parametrize(
    "payload",
    [
        '{"ean13":"5901234123450"}',
        '{"ean13":"123"}',
        '{"ean13":123456789012}',
        '{"ean13":"１２３４５６７８９０１２"}',
        '{"ean13":"590123412345","extra":true}',
        "[]",
        "{broken",
    ],
)
def test_compute_rejects_malformed_input(tmp_path, payload):
    """Invalid JSON or EAN-13 fails on stderr, never prints SVG."""
    source = tmp_path / "input.json"
    source.write_text(payload, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "practice3", "compute", str(source)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == INVALID
    assert not result.stdout
    assert result.stderr
    assert "Traceback" not in result.stderr
