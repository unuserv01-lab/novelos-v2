"""Autonomous backend (Fase 1): FastAPI + worker + SQLite job queue + BudgetGuard.

Top-level package on purpose: the import-rules test only restricts core,
libs and rooms. This package may import core/libs/rooms (it does not yet
import rooms — the novel room is Fase 2), and nothing in core/libs/rooms
imports it.
"""

from __future__ import annotations
