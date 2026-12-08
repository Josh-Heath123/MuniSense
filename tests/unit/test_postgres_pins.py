"""CI and local development run the same PostgreSQL image (W33).

The `postgres:17` image is pinned by digest in two files that were kept
identical by hand (#67, #68 reviews). A mismatch would make the local and CI
databases differ silently, so this test compares them.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN_FILES = (ROOT / ".github" / "workflows" / "ci.yml", ROOT / "docker-compose.yml")
IMAGE_LINE = re.compile(r"^\s*image:\s*(postgres:\S+)\s*$", re.MULTILINE)
PINNED_BY_DIGEST = re.compile(r"postgres:17@sha256:[0-9a-f]{64}")


def _postgres_images(path: Path) -> list[str]:
    return IMAGE_LINE.findall(path.read_text(encoding="utf-8"))


def test_each_file_names_one_postgres_image_pinned_by_digest() -> None:
    for path in PIN_FILES:
        images = _postgres_images(path)
        assert len(images) == 1, f"{path.name}: {images}"
        assert PINNED_BY_DIGEST.fullmatch(images[0]), f"{path.name}: {images[0]}"


def test_ci_and_docker_compose_pin_the_same_postgres_image() -> None:
    ci, compose = (_postgres_images(path) for path in PIN_FILES)
    assert ci, "ci.yml names no postgres image"
    assert ci == compose
