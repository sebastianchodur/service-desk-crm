"""Command line: `crm seed` rebuilds the demo database, `crm serve` runs the app."""

from __future__ import annotations

import argparse


def main() -> None:
    p = argparse.ArgumentParser(prog="crm")
    sub = p.add_subparsers(dest="cmd", required=True)
    sd = sub.add_parser("seed", help="drop and re-create the demo data")
    sd.add_argument("--seed", type=int, default=7)
    sv = sub.add_parser("serve", help="run the API and web UI")
    sv.add_argument("--port", type=int, default=8020)
    sv.add_argument("--host", default="127.0.0.1")
    args = p.parse_args()
    if args.cmd == "seed":
        from crm.db import Database
        from crm.seed import seed

        db = Database()
        db.drop_all()
        db.create_all()
        with db.sessions() as s:
            seed(s, seed=args.seed)
        print("Demo data ready.")
    else:
        import uvicorn

        uvicorn.run("crm.app:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
