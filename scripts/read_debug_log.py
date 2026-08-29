"""Prints the tail of the most recent bot log file."""

import argparse
import glob
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

parser = argparse.ArgumentParser(description="Read the most recent bot log file.")
parser.add_argument("--lines", type=int, default=300, help="Number of lines to print (default: 300).")
parser.add_argument(
    "--log-dir",
    type=str,
    default=str(PROJECT_ROOT / "logs"),
    help="Directory to search for .log files (default: <repo>/logs).",
)
args = parser.parse_args()

list_of_files = glob.glob(os.path.join(args.log_dir, "*.log"))
if not list_of_files:
    raise SystemExit(f"No .log files found in {args.log_dir}")

latest_file = max(list_of_files, key=os.path.getctime)
print(f"Reading: {latest_file}")

with open(latest_file, encoding="utf-8", errors="ignore") as f:
    for count, line in enumerate(f):
        if count >= args.lines:
            break
        print(line.strip())
