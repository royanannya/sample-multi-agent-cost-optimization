#!/usr/bin/env python3
"""Create the DynamoDB tables used by Horcrux Hunt (idempotent).

Run this once before your first game:

    PYTHONPATH=src python3 scripts/create_tables.py

Creates (pay-per-request billing, so no idle cost):
  * horcrux_game_state    -- one item per game
  * horcrux_token_metrics -- one item per real Bedrock call
  * horcrux_runs          -- one item per completed game, for the dashboard
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux.game_state import ensure_tables_exist  # noqa: E402


def main() -> None:
    created = ensure_tables_exist()
    if created:
        print("Created tables:", ", ".join(created))
    else:
        print("All tables already exist -- nothing to do.")


if __name__ == "__main__":
    main()
