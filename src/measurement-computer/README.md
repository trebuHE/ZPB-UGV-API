# Mock Measurement Computer

A simple stand-in for the payload measurement computer. It polls `GET
/mission/status` and drives the waypoint handshake described in
[`docs/architecture.md`](../../docs/architecture.md): when the robot is
`waiting_at_waypoint`, it simulates taking the measurement described by the
waypoint's `measurement_script` and then calls `POST /mission/continue` so the
mission can proceed.

It uses only the Python standard library, so it runs on any machine with
`python3` and no virtual environment or extra packages.

## Usage

From the repository root:

```bash
# Local API
just mock-measurement-computer

# Remote API over the LAN (payload laptop -> robot PC)
API_URL=http://192.168.0.10:8000 just mock-measurement-computer

# Or pass the URL explicitly (overrides API_URL)
just mock-measurement-computer --api-url http://192.168.0.10:8000
```

The script can also be run directly:

```bash
python3 src/measurement-computer/mock_measurement_computer.py --api-url http://192.168.0.10:8000
```

## Options

| Flag | Default | Description |
|---|---|---|
| `--api-url` | `API_URL` env or `http://localhost:8000` | UGV API base URL |
| `--poll-interval` | `0.5` | Seconds between `/mission/status` polls |
| `--default-duration` | `3.0` | Mocked measurement seconds when no `duration_s` parameter |
| `--max-duration` | `30.0` | Upper bound on mocked measurement seconds (`<=0` disables) |
| `--scale` | `1.0` | Multiplier on the measurement duration (e.g. `0.1` for fast demos) |
| `--timeout` | `5.0` | HTTP request timeout in seconds |
| `--once` | off | Exit once the mission reaches a terminal state (default: poll forever) |
| `--verbose` | off | Log every poll and network retry |

`--api-url` takes precedence over the `API_URL` environment variable.

## Behaviour

- **Measurement duration** is read from the waypoint script's `duration_s`
  parameter, accepting either a bare number or a `{"value": N}` mapping (as used
  in `api/examples/measurement_definitions.yaml`). Falls back to
  `--default-duration`, is multiplied by `--scale`, and is clamped to
  `--max-duration`.
- **No measurement script:** a `wait: true` waypoint without a
  `measurement_script` still blocks the mission, so the mock logs that there is
  nothing to measure and continues anyway (otherwise the mission would stall).
- **One continue per stop:** the script tracks the current
  `(mission_name, waypoint_index, waypoint_id)` so it does not send duplicate
  `continue` requests while the backend is still transitioning out of
  `waiting_at_waypoint`.
- **Paused** missions are left alone (pause/resume is an operator action).
- **Network errors** are logged and retried; the script does not crash on a
  dropped poll.

## Measurement output

Measurements are mocked — results are written to the console only (script id,
name, parameters and the simulated duration).
