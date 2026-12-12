from dataclasses import dataclass


@dataclass(frozen=True)
class Tier:
    priority: int
    limit: int
    loan_days: int
    hold_hours: int


TIERS = {
    "guest": Tier(1, 1, 3, 6),
    "member": Tier(2, 3, 10, 24),
    "steward": Tier(3, 5, 14, 36),
}
HOUR = 3600
DAY = 86400
AGING = 2 * DAY


def lookup(name):
    return TIERS[name]


def queue_order(row, at):
    tier = lookup(row["tier"])
    age_class = min(2, max(0, at - row["entered"]) // AGING)
    return (-(tier.priority + age_class), row["entered"], row["id"])


def due(tier, at):
    return at + lookup(tier).loan_days * DAY


def expires(tier, at):
    return at + lookup(tier).hold_hours * HOUR
