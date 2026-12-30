"""Export local inventory records as JSON to standard output."""

import argparse
import json
import sys

from inventory import Inventory


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", help="Path to the inventory JSON file")
    args = parser.parse_args()
    try:
        records = Inventory(args.inventory).list()
        print(json.dumps(records, indent=2))
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
