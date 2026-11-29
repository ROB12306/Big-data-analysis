from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import DataConfig, RunConfig
from .analyze import analyze
from .data import load_dataset, prepare_dataset
from .runner import run
from .report import make_report


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann")
    sub = parser.add_subparsers(dest="command", required=True)

    prepare = sub.add_parser("prepare")
    prepare.add_argument("--dataset", choices=["sift", "glove"], required=True)
    prepare.add_argument("--root", default="data")
    prepare.add_argument("--initial", type=int, default=None)
    prepare.add_argument("--calibration", type=int, default=50_000)

    run_parser = sub.add_parser("run")
    run_parser.add_argument("--config", required=True)
    run_parser.add_argument("--limit-streams", type=int, default=None)
    run_parser.add_argument("--name", default=None)

    inspect_parser = sub.add_parser("inspect")
    inspect_parser.add_argument("--dataset", choices=["sift", "glove"], default="sift")
    inspect_parser.add_argument("--root", default="data")

    analyze_parser = sub.add_parser("analyze")
    analyze_parser.add_argument("--run", required=True)

    report_parser = sub.add_parser("report")
    report_parser.add_argument("--runs", nargs="+", required=True)
    report_parser.add_argument("--out", required=True)
    args = parser.parse_args()

    if args.command == "prepare":
        defaults = {"sift": 700_000, "glove": 850_000}
        initial = args.initial or defaults[args.dataset]
        data = prepare_dataset(
            DataConfig(
                name=args.dataset,
                root=args.root,
                calibration=args.calibration,
                initial=initial,
            )
        )
        print(
            json.dumps(
                {
                    "dataset": data.name,
                    "base": int(len(data.base)),
                    "queries": int(len(data.queries)),
                    "initial": int(len(data.initial)),
                    "future": int(len(data.future)),
                },
                indent=2,
            )
        )
    elif args.command == "run":
        config = RunConfig.load(args.config)
        if args.name:
            config.run_name = args.name
        out = run(config, limit_streams=args.limit_streams)
        print(out)
    elif args.command == "analyze":
        print(analyze(args.run))
    elif args.command == "report":
        print(make_report(args.runs, args.out))
    else:
        data = load_dataset(args.dataset, args.root)
        print(
            json.dumps(
                {
                    "base": list(data.base.shape),
                    "queries": list(data.queries.shape),
                    "initial": int(len(data.initial)),
                    "future": int(len(data.future)),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()

