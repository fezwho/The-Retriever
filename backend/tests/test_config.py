import re
from pathlib import Path

from app.config import Settings

EXAMPLE = Path(".env.example").read_text(encoding="utf-8")


def test_env_example_lists_every_setting():
    listed = {name.lower() for name in re.findall(r"^#? ?([A-Z_]+)=", EXAMPLE, re.MULTILINE)}
    assert listed == set(Settings.model_fields)


def test_env_example_holds_no_keys():
    assert re.findall(r"^#? ?\w*API_KEY=(.+)$", EXAMPLE, re.MULTILINE) == []
