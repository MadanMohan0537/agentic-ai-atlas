"""Phase catalog for Agentic AI Atlas. Importing this package loads every project."""

from .p01_field_notes import PHASE as P1
from .p02_learning_machines import PHASE as P2
from .p03_transformer_workbench import PHASE as P3
from .p04_retrieval_studio import PHASE as P4
from .p05_agent_workshop import PHASE as P5
from .p06_proof_bench import PHASE as P6
from .p07_flowroom import PHASE as P7
from .p08_frontier_lab import PHASE as P8
from .p09_data_operations import PHASE as P9

PHASES = [P1, P2, P3, P4, P5, P6, P7, P8, P9]
