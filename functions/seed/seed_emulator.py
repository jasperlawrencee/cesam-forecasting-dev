"""Load fake data into the Firestore EMULATOR.

    export FIRESTORE_EMULATOR_HOST=127.0.0.1:8080
    python -m seed.seed_emulator --days 120

Refuses to run against anything that isn't the emulator with a `demo-` project,
so it can never write into a real CeSam POS database.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date, timedelta

from .generate import generate_dataset

DEFAULT_PROJECT = "demo-cesam"


def check_safe(env: dict[str, str], project: str) -> None:
    if not env.get("FIRESTORE_EMULATOR_HOST"):
        raise SystemExit("FIRESTORE_EMULATOR_HOST is not set. Refusing to seed a real database.")
    if not project.startswith("demo-"):
        raise SystemExit(f"Project '{project}' must start with 'demo-' (emulator-only).")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=120)
    p.add_argument("--end", type=date.fromisoformat, default=date.today() - timedelta(days=1),
                   help="last day of history (default: yesterday)")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--project", default=DEFAULT_PROJECT)
    a = p.parse_args(argv)
    check_safe(dict(os.environ), a.project)

    from google.cloud import firestore  # imported late so unit tests don't need it

    client = firestore.Client(project=a.project)
    data = generate_dataset(a.end - timedelta(days=a.days - 1), a.days, a.seed)
    for coll, docs in data.items():
        batch, n = client.batch(), 0
        for doc_id, body in docs:
            batch.set(client.collection(coll).document(doc_id), body)
            n += 1
            if n % 400 == 0:
                batch.commit()
                batch = client.batch()
        batch.commit()
        print(f"{coll:<20} {len(docs):>6} docs", file=sys.stderr)


if __name__ == "__main__":
    main()
