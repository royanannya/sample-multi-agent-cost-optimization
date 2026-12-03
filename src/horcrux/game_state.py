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
    # Voldemort's board pieces
    decoys: Dict[str, int] = field(default_factory=dict)          # location -> active decoy count
    total_decoys_deployed: int = 0
    protected: List[str] = field(default_factory=list)            # blocks destruction during Harry's next phase
    curses: Dict[str, int] = field(default_factory=dict)          # location -> turn the curse expires on
    total_relocations: int = 0
    total_protects: int = 0
    relocated: List[str] = field(default_factory=list)            # each Horcrux may be moved once
    relocation_log: List[Dict[str, Any]] = field(default_factory=list)  # {turn, horcrux, source, target}
    # Turn budgets, cooldowns and tool usage
    harry_budget: int = config.HARRY_ACTION_BUDGET
    voldemort_budget: int = config.VOLDEMORT_ACTION_BUDGET_ODD
    harry_cooldowns: Dict[str, int] = field(default_factory=dict)
    voldemort_cooldowns: Dict[str, int] = field(default_factory=dict)
    voldemort_tool_usage: Dict[str, int] = field(default_factory=dict)
    invalid_this_turn: Dict[str, int] = field(default_factory=dict)  # agent -> invalid calls this turn
    signals: List[Dict[str, Any]] = field(default_factory=list)
    belief: Dict[str, float] = field(default_factory=dict)
    harry_history: List[Dict[str, str]] = field(default_factory=list)
    voldemort_history: List[Dict[str, str]] = field(default_factory=list)
    scratchpad: Dict[str, Any] = field(default_factory=dict)
    corrupted_beliefs: Dict[str, float] = field(default_factory=dict)
    log: List[Dict[str, Any]] = field(default_factory=list)
    abort_reason: Optional[str] = None
    required_kills: int = 0  # Horcruxes Harry must destroy to win; 0 = all of them
    created_at: float = field(default_factory=time.time)

    # -- construction ------------------------------------------------------

    @classmethod
    def new_game(cls, mode_label: str, max_turns: int = config.DEFAULT_MAX_TURNS, seed: Optional[int] = None) -> "GameState":
        rng = random.Random(seed)
        horcruxes = list(config.HORCRUX_NAMES)
        # Random placement, at most MAX_HORCRUXES_PER_LOCATION per location.
        horcrux_locations: Dict[str, str] = {}
        for h in horcruxes:
            counts = {loc: list(horcrux_locations.values()).count(loc) for loc in config.LOCATIONS}
            eligible = [loc for loc in config.LOCATIONS if counts[loc] < config.MAX_HORCRUXES_PER_LOCATION]
            horcrux_locations[h] = rng.choice(eligible)
        destroyed = {h: False for h in horcruxes}
        belief = {loc: 1.0 / len(config.LOCATIONS) for loc in config.LOCATIONS}
        return cls(
            game_id=str(uuid.uuid4())[:8],
            mode_label=mode_label,
            max_turns=max_turns,
            horcrux_locations=horcrux_locations,
            destroyed=destroyed,
            required_kills=config.required_kills(max_turns, len(horcruxes)),
            belief=belief,
        )

    # -- derived views -------------------------------------------------------

    def remaining_horcruxes(self) -> List[str]:
        return [h for h, dead in self.destroyed.items() if not dead]

    def begin_turn(self) -> None:
        """Start-of-turn housekeeping: expire curses, reset budgets, tick cooldowns."""
        self.curses = {loc: exp for loc, exp in self.curses.items() if exp > self.turn}
        self.harry_budget = config.HARRY_ACTION_BUDGET
        self.voldemort_budget = (
            config.VOLDEMORT_ACTION_BUDGET_EVEN if self.turn % 2 == 0 else config.VOLDEMORT_ACTION_BUDGET_ODD
        )
        self.invalid_this_turn = {}
        for cds in (self.harry_cooldowns, self.voldemort_cooldowns):
            for tool in list(cds):
                cds[tool] -= 1
                if cds[tool] <= 0:
                    del cds[tool]

    def end_harry_phase(self) -> None:
        """Protections only shield against the Harry phase that follows them."""
        self.protected = []

    def live_count(self, location: str) -> int:
        return len(self.horcruxes_at(location))

    def active_decoys(self) -> int:
        return sum(self.decoys.values())

    def kills(self) -> int:
        return sum(1 for dead in self.destroyed.values() if dead)

    def kills_needed(self) -> int:
        """Destroys still required for Harry to win (0 once the goal is met)."""
        target = self.required_kills or len(self.destroyed)
        return max(0, target - self.kills())

    def goal_met(self) -> bool:
        return self.kills_needed() == 0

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
