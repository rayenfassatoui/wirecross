import argparse
from datetime import date
from pathlib import Path

from .experiment import run


def main():
    parser = argparse.ArgumentParser(description="Train on five editions, then play three unseen crosswords.")
    parser.add_argument("--news", type=Path, default=Path("news"), help="directory of eight daily JSON files")
    parser.add_argument("--out", type=Path, default=Path("build"), help="output directory (default: build)")
    parser.add_argument("--submit-on", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        help="require the final edition to be the day before this date")
    parser.add_argument("--robustness", type=int, default=0, metavar="SEEDS",
                        help="optional stability audit with SEEDS extra slates per final date")
    args = parser.parse_args()
    try:
        run(args.news, args.out, args.submit_on, args.robustness)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
