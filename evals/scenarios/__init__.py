"""The scenarios, by name, for the runner's command line."""

from .policy_question import POLICY_QUESTION
from .the_move import THE_MOVE

SCENARIOS = {s.name: s for s in (THE_MOVE, POLICY_QUESTION)}
