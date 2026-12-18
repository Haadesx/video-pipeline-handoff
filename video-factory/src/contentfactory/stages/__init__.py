"""Content-factory production stages (narrate → captions → compose → render → verify).

Every stage is ``run(ctx: StageContext) -> StageResult`` and leaves its work on
disk; the pipeline owns retries and the SQLite ledger.
"""
