"""Local integration defaults; recipient addresses and credentials are never stored here."""
from pathlib import Path

SIMULATION_DIR = Path.home() / "software/thea_gaia/workspace/simulations/denton_2026/reconstruction/runs/production_collision_cold400k_v1"
SIMULATION_CONTAINER = "collision_cold400k_v1"
LLAMA_COMPOSE = Path.home() / "stacks/ollama/docker-compose.yaml"
THEA_MAIL_HELPER = Path.home() / "software/thea_gaia/garage/status_report.py"
