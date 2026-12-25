"""Citation faithfulness study: cited answers scored against deterministic truth.

The metrics module is real and tested. The corpus builders, harness,
generator adapters, and checkers arrive in Stages 1-4 (SPEC section 9)
and are not stubbed here, so nothing in this package pretends to do work
it does not do.
"""

from citation_faithfulness.metrics import (
    citation_precision,
    claim_support_recall,
    detection_rate,
    false_alarm_rate,
    support_f1,
    wilson_interval,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "citation_precision",
    "claim_support_recall",
    "detection_rate",
    "false_alarm_rate",
    "support_f1",
    "wilson_interval",
]
