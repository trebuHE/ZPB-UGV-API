from pathlib import Path
import sys

import yaml

DEFAULT_BASE_URL = "http://localhost:8000"
CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.yaml"


def load_config() -> str:
  """Loads the API base URL from config.yaml, falling back to localhost."""
  try:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
      data = yaml.safe_load(f) or {}
    base_url = (data.get("api") or {}).get("base_url")
    if isinstance(base_url, str) and base_url.strip():
      return base_url.strip()
    print(
      f"Warning: no api.base_url in {CONFIG_PATH}, using {DEFAULT_BASE_URL}",
      file=sys.stderr,
    )
  except FileNotFoundError:
    print(
      f"Warning: config file not found at {CONFIG_PATH}, using {DEFAULT_BASE_URL}",
      file=sys.stderr,
    )
  except Exception as e:
    print(
      f"Warning: failed to read {CONFIG_PATH} ({e}), using {DEFAULT_BASE_URL}",
      file=sys.stderr,
    )
  return DEFAULT_BASE_URL
