"""Print the first network adapter's MAC from a VM folder's .vmx file."""

import argparse
import sys
from pathlib import Path

from provision_vm import read_vm_mac


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Folder containing the VM's .vmx file")
    args = parser.parse_args()
    try:
        if not args.folder.is_dir():
            raise ValueError(f"Folder does not exist: {args.folder}")
        files = [p for p in args.folder.iterdir() if p.is_file() and p.suffix.lower() == ".vmx"]
        if len(files) != 1:
            raise ValueError(f"Expected one .vmx file in {args.folder}, found {len(files)}")
        mac = read_vm_mac(files[0])
        if mac is None:
            raise ValueError("MAC address is not yet recorded in the VM configuration.")
        print(mac)
        return 0
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
