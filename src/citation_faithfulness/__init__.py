"""Citation faithfulness study: cited answers scored against deterministic truth.

The metrics module and the Stage 1 corpus builder, support decider,
and leak scan are real and tested. The harness, generator adapters,
and remaining checkers arrive in Stages 2-4 (SPEC section 9)
and are not stubbed here, so nothing in this package pretends to do work
it does not do.
"""

from citation_faithfulness.decider import (
    ClaimVerdict,
    SupportLabel,
    Triple,
    label_claim,
    label_pair,
)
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
    "ClaimVerdict",
    "SupportLabel",
    "Triple",
    "label_claim",
    "label_pair",
    "citation_precision",
    "claim_support_recall",
    "detection_rate",
    "false_alarm_rate",
    "support_f1",
    "wilson_interval",
]
