"""Locate and load the YAML files in config/."""

import os
from pathlib import Path

import yaml


def config_dir() -> Path:
    return Path(os.environ.get("FANFORGE_CONFIG_DIR", str(Path(__file__).resolve().parents[2] / "config")))


def load(name: str) -> dict:
    with (config_dir() / name).open(encoding="utf-8") as stream:
        return yaml.safe_load(stream)
