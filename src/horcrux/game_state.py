"""Game state: the single source of truth for one Horcrux Hunt game.

State lives in DynamoDB (Pattern 3 -- Shared Scratchpad Architecture). Agents
never "remember" the board by re-reading narrative text; they read/write this
object, which is persisted as one item per game_id.
"""

from __future__ import annotations

import random
import time
import uuid
from dataclasses import dataclass, field, asdict
from decimal import Decimal
from typing import Any, Dict, List, Optional

import boto3

from . import config


def _ddb_resource():
    return boto3.resource("dynamodb", region_name=config.AWS_REGION)


def _to_decimal(obj: Any) -> Any:
    """DynamoDB's resource API rejects native Python floats -- it wants
    Decimal. This walks the (possibly nested) game-state dict and converts
    every float in place, without changing any actual value."""
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: _to_decimal(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_decimal(v) for v in obj]
    return obj


def _from_decimal(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: _from_decimal(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_from_decimal(v) for v in obj]
    return obj


@dataclass
class GameState:
    game_id: str
    mode_label: str
    max_turns: int
    turn: int = 0
    status: str = "in_progress"  # in_progress | harry_won | voldemort_won | aborted
    horcrux_locations: Dict[str, str] = field(default_factory=dict)
    destroyed: Dict[str, bool] = field(default_factory=dict)
    decoys: Dict[str, bool] = field(default_factory=dict)
    cooldowns: Dict[str, int] = field(default_factory=dict)
    usage_count: Dict[str, int] = field(default_factory=dict)
    signals: List[Dict[str, Any]] = field(default_factory=list)
    belief: Dict[str, float] = field(default_factory=dict)
    ally_charges: int = config.DEFAULT_ALLY_CHARGES
    harry_history: List[Dict[str, str]] = field(default_factory=list)
    voldemort_history: List[Dict[str, str]] = field(default_factory=list)
    scratchpad: Dict[str, Any] = field(default_factory=dict)
    corrupted_beliefs: Dict[str, float] = field(default_factory=dict)
    log: List[Dict[str, Any]] = field(default_factory=list)
    abort_reason: Optional[str] = None
    created_at: float = field(default_factory=time.time)

    # -- construction ------------------------------------------------------

    @classmethod
    def new_game(cls, mode_label: str, max_turns: int = config.DEFAULT_MAX_TURNS, seed: Optional[int] = None) -> "GameState":
        rng = random.Random(seed)
        locations = list(config.LOCATIONS)
        horcruxes = list(config.HORCRUX_NAMES)
        rng.shuffle(locations)
        horcrux_locations = {h: locations[i % len(locations)] for i, h in enumerate(horcruxes)}
        destroyed = {h: False for h in horcruxes}
        cooldowns = {loc: 0 for loc in config.LOCATIONS}
        usage_count = {loc: 0 for loc in config.LOCATIONS}
        belief = {loc: 1.0 / len(config.LOCATIONS) for loc in config.LOCATIONS}
        return cls(
            game_id=str(uuid.uuid4())[:8],
            mode_label=mode_label,
            max_turns=max_turns,
            horcrux_locations=horcrux_locations,
            destroyed=destroyed,
            cooldowns=cooldowns,
            usage_count=usage_count,
            belief=belief,
        )

    # -- derived views -------------------------------------------------------

    def remaining_horcruxes(self) -> List[str]:
        return [h for h, dead in self.destroyed.items() if not dead]

    def is_over(self) -> bool:
        return self.status != "in_progress"

    def horcruxes_at(self, location: str) -> List[str]:
        return [h for h, loc in self.horcrux_locations.items() if loc == location and not self.destroyed.get(h)]

    # -- persistence ---------------------------------------------------------

    def to_item(self) -> dict:
        item = asdict(self)
        return item

    @classmethod
    def from_item(cls, item: dict) -> "GameState":
        item = dict(item)
        return cls(**item)

    def save(self) -> None:
        table = _ddb_resource().Table(config.TABLE_GAME_STATE)
        table.put_item(Item=_to_decimal(self.to_item()))

    @classmethod
    def load(cls, game_id: str) -> "GameState":
        table = _ddb_resource().Table(config.TABLE_GAME_STATE)
        resp = table.get_item(Key={"game_id": game_id})
        if "Item" not in resp:
            raise KeyError(f"No game found for game_id={game_id}")
        return cls.from_item(_from_decimal(resp["Item"]))


def ensure_tables_exist() -> List[str]:
    """Create the DynamoDB tables used by the game if they don't exist yet.

    Idempotent -- safe to call on every app start. Returns the list of table
    names that were just created (empty if everything already existed).
    """
    ddb = boto3.client("dynamodb", region_name=config.AWS_REGION)
    existing = set(ddb.list_tables().get("TableNames", []))
    created = []

    specs = [
        (config.TABLE_GAME_STATE, "game_id"),
        (config.TABLE_TOKEN_METRICS, "game_id", "seq"),
        (config.TABLE_RUNS, "run_id"),
    ]
    for spec in specs:
        name = spec[0]
        if name in existing:
            continue
        key_schema = [{"AttributeName": spec[1], "KeyType": "HASH"}]
        attr_defs = [{"AttributeName": spec[1], "AttributeType": "S"}]
        if len(spec) == 3:
            key_schema.append({"AttributeName": spec[2], "KeyType": "RANGE"})
            attr_defs.append({"AttributeName": spec[2], "AttributeType": "N"})
        ddb.create_table(
            TableName=name,
            KeySchema=key_schema,
            AttributeDefinitions=attr_defs,
            BillingMode="PAY_PER_REQUEST",
        )
        created.append(name)

    for name in created:
        ddb.get_waiter("table_exists").wait(TableName=name)
    return created
