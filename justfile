set shell := ["bash", "-euo", "pipefail", "-c"]

# Start simulation, API container and GUI client, then clean up on exit
start-all:
    ./scripts/start-all.sh

# Start simulation and API container only (no GUI client), then clean up on exit
start-backend:
    ./scripts/start-all.sh --no-client

# Start only the GUI client (backend must already be running)
start-client:
    ./scripts/start-all.sh --client-only

# Run the mock measurement computer (API_URL or --api-url, default localhost:8000)
mock-measurement-computer *ARGS:
    python3 src/measurement-computer/mock_measurement_computer.py {{ARGS}}

# Stop the API and simulation containers
stop-all:
    docker compose -f src/ugv-api/compose.api-sim.yaml down
    cd src/panther-autonomy-pkg && docker compose -f compose.simulation.yaml down
