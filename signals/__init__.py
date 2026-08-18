"""signals/ — P5: actionable trigger logic + desktop push + daily orchestration.

rules.evaluate is pure (no I/O/LLM/net, SV-1); state reuses output/cache.py; notify is
the only shell caller; run wires the daily pipeline. See P5_GATE.md.
"""
