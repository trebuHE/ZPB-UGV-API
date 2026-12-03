#!/usr/bin/env python3
"""Mock measurement computer for the UGV API.

Polls /mission/status and completes the waypoint handshake: when the robot
waits at a waypoint, this script simulates taking a measurement (using the
measurement_script parameters reported by the API) and then calls
/mission/continue so the mission can proceed.

Runs on the payload computer (a separate machine on the LAN). Standard
library only, so no virtual environment or extra dependencies are required.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_API_URL = "http://localhost:8000"

TERMINAL_STATES = ("completed", "failed", "cancelled")


def log(message: str) -> None:
  print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def _get_json(url: str, timeout: float) -> dict:
  request = urllib.request.Request(url, method="GET")
  with urllib.request.urlopen(request, timeout=timeout) as response:
    return json.loads(response.read().decode("utf-8"))


def _post_json(url: str, timeout: float) -> dict:
  request = urllib.request.Request(url, method="POST")
  with urllib.request.urlopen(request, timeout=timeout) as response:
    return json.loads(response.read().decode("utf-8"))


def _status_key(status: dict) -> tuple:
  """Identifies a specific waypoint stop so the same stop is handled once."""
  return (
    status.get("mission_name"),
    status.get("current_waypoint_index"),
    status.get("current_waypoint_id"),
  )


def _extract_numeric(value) -> float | None:
  """Accepts a bare number or a {"value": N} mapping (as in measurement defs)."""
  if isinstance(value, bool):
    return None
  if isinstance(value, (int, float)):
    return float(value)
  if isinstance(value, dict):
    inner = value.get("value")
    if isinstance(inner, (int, float)) and not isinstance(inner, bool):
      return float(inner)
  return None


def measurement_duration(
  parameters: dict | None,
  default_duration: float,
  scale: float,
  max_duration: float,
) -> float:
  """Derives the mocked measurement time (seconds) from the script parameters."""
  duration = None
  if isinstance(parameters, dict):
    duration = _extract_numeric(parameters.get("duration_s"))
  if duration is None:
    duration = default_duration
  duration *= scale
  if duration < 0:
    duration = 0.0
  if max_duration > 0:
    duration = min(duration, max_duration)
  return duration


def simulate_measurement(script: dict | None, args: argparse.Namespace) -> None:
  """Pretends to run the measurement described by the waypoint script."""
  if not script:
    log("No measurement script for this waypoint, proceeding.")
    return

  script_id = script.get("id", "<unknown>")
  script_name = script.get("name", "<unnamed>")
  parameters = script.get("parameters") or {}
  duration = measurement_duration(
    parameters, args.default_duration, args.scale, args.max_duration
  )

  log(f"Measurement script: id='{script_id}' name='{script_name}'")
  log(f"Parameters: {json.dumps(parameters, sort_keys=True)}")
  log(f"Simulating measurement for {duration:.2f}s ...")
  time.sleep(duration)
  log(f"Measurement '{script_name}' complete.")


def continue_mission(api_url: str, waypoint_id: str | None, timeout: float) -> None:
  query = urllib.parse.urlencode({"waypoint_id": waypoint_id}) if waypoint_id else ""
  url = f"{api_url}/mission/continue"
  if query:
    url = f"{url}?{query}"
  result = _post_json(url, timeout)
  success = result.get("success")
  message = result.get("message", "")
  log(f"Continue response: success={success} message={message}")


def parse_args(argv: list[str]) -> argparse.Namespace:
  parser = argparse.ArgumentParser(
    description="Mock measurement computer that completes the UGV waypoint handshake.",
  )
  parser.add_argument(
    "--api-url",
    default=os.environ.get("API_URL", DEFAULT_API_URL),
    help=f"UGV API base URL (default: API_URL env or {DEFAULT_API_URL})",
  )
  parser.add_argument(
    "--poll-interval",
    type=float,
    default=0.5,
    help="Seconds between /mission/status polls (default: 0.5)",
  )
  parser.add_argument(
    "--default-duration",
    type=float,
    default=3.0,
    help="Mocked measurement seconds when no duration_s parameter (default: 3)",
  )
  parser.add_argument(
    "--max-duration",
    type=float,
    default=30.0,
    help="Upper bound on mocked measurement seconds, <=0 disables (default: 30)",
  )
  parser.add_argument(
    "--scale",
    type=float,
    default=1.0,
    help="Multiplier applied to the measurement duration, e.g. 0.1 for demos (default: 1)",
  )
  parser.add_argument(
    "--timeout",
    type=float,
    default=5.0,
    help="HTTP request timeout in seconds (default: 5)",
  )
  parser.add_argument(
    "--once",
    action="store_true",
    help="Exit after the mission reaches a terminal state (default: poll forever)",
  )
  parser.add_argument(
    "--verbose",
    action="store_true",
    help="Log every poll and network retry",
  )
  return parser.parse_args(argv)


def run(args: argparse.Namespace) -> int:
  api_url = args.api_url.rstrip("/")
  status_url = f"{api_url}/mission/status"
  handled_key = None
  last_error = None

  log(f"Mock measurement computer polling {status_url}")

  while True:
    try:
      status = _get_json(status_url, args.timeout)
      last_error = None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as e:
      error = f"{type(e).__name__}: {e}"
      if error != last_error:
        log(f"Status poll failed ({error}); retrying ...")
        last_error = error
      time.sleep(args.poll_interval)
      continue

    state = str(status.get("state", "idle")).strip().lower()

    if args.verbose:
      log(f"State: {state}")

    if state == "waiting_at_waypoint":
      key = _status_key(status)
      if key == handled_key:
        time.sleep(args.poll_interval)
        continue

      waypoint_id = status.get("current_waypoint_id")
      index = status.get("current_waypoint_index")
      total = status.get("total_waypoints")
      log(
        f"Waiting at waypoint '{waypoint_id}' "
        f"({index}/{total}) of mission '{status.get('mission_name')}'"
      )

      try:
        simulate_measurement(status.get("measurement_script"), args)
        continue_mission(api_url, waypoint_id, args.timeout)
        handled_key = key
      except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as e:
        log(f"Failed to continue mission ({type(e).__name__}: {e}); will retry ...")
    else:
      handled_key = None
      if state in TERMINAL_STATES:
        log(
          f"Mission '{status.get('mission_name')}' finished with state '{state}'"
          + (f": {status.get('error_message')}" if status.get("error_message") else "")
        )
        if args.once:
          return 0

    time.sleep(args.poll_interval)


def main(argv: list[str] | None = None) -> int:
  args = parse_args(argv if argv is not None else sys.argv[1:])
  try:
    return run(args)
  except KeyboardInterrupt:
    log("Interrupted, exiting.")
    return 0


if __name__ == "__main__":
  raise SystemExit(main())
