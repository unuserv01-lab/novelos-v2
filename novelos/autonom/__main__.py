"""python -m novelos.autonom worker | serve

- worker: the background worker (job queue + mailbox poll). One iteration
  with --once.
- serve: the FastAPI backend on 127.0.0.1:8000 (token auth).
"""

from __future__ import annotations

import sys


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("worker", "serve"):
        print("usage: python -m novelos.autonom {worker|serve} [...]", file=sys.stderr)
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "worker":
        from novelos.autonom.worker import main as worker_main
        return worker_main(rest)
    import argparse

    from novelos.config import load_settings
    from novelos.db import init_db, make_engine, session_factory

    ap = argparse.ArgumentParser(prog="novelos-autonom-serve")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args(rest)
    settings = load_settings()
    engine = make_engine(settings.database_url)
    init_db(engine)
    from novelos.autonom.server import create_app

    import uvicorn

    uvicorn.run(create_app(session_factory(engine), settings),
                host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
