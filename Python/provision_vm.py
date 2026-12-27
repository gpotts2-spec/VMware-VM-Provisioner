"""Create and start an Ubuntu VM with VMware Workstation Pro on Windows."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TextIO

ISO_DIRECTORY = Path(r"D:\ISO images")
VM_DIRECTORY = Path(r"D:\VMimages")
DEFAULT_ISO = "ubuntu-24.04.5-live-server-amd64.iso"
WORKSTATION_DIRECTORY = Path(r"C:\Program Files\VMware\VMware Workstation")


def default_vm_name(iso_path: Path) -> str:
    name = iso_path.stem
    if name.startswith("ubuntu-"):
        name = "Ubuntu-" + name[len("ubuntu-") :]
    name = re.sub(r"-amd64$", "", name, flags=re.IGNORECASE)
    name = re.sub(r"-live-server$", "-Server", name, flags=re.IGNORECASE)
    name = re.sub(r"-desktop$", "-Desktop", name, flags=re.IGNORECASE)
    return name


def safe_vm_name(value: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip(" .-")
    if not name:
        raise ValueError("VM name must contain a letter or number.")
    return name


def select_iso(
    iso_directory: Path,
    input_stream: TextIO,
    output_stream: TextIO,
) -> Path:
    if not iso_directory.is_dir():
        raise FileNotFoundError(f"ISO directory does not exist: {iso_directory}")

    available = sorted(
        (path for path in iso_directory.iterdir() if path.is_file() and path.suffix.lower() == ".iso"),
        key=lambda path: path.name.casefold(),
    )
    if not available:
        raise FileNotFoundError(f"No .iso files found in {iso_directory}")

    default_index = next(
        (index for index, path in enumerate(available) if path.name.casefold() == DEFAULT_ISO.casefold()),
        None,
    )
    print(f"Available ISO files in {iso_directory}", file=output_stream)
    for index, path in enumerate(available, start=1):
        marker = " (default)" if default_index == index - 1 else ""
        print(f"  {index}. {path.name}{marker}", file=output_stream)

    default_choice = str(default_index + 1) if default_index is not None else ""
    while True:
        suffix = f" [{default_choice}]" if default_choice else ""
        print(f"Select an ISO by number{suffix}: ", end="", file=output_stream, flush=True)
        answer = input_stream.readline()
        if answer == "":
            raise ValueError("No ISO selection was provided.")
        answer = answer.strip()
        if not answer and default_index is not None:
            return available[default_index]
        if answer.isdigit() and 1 <= int(answer) <= len(available):
            return available[int(answer) - 1]
        print("Enter one of the listed numbers.", file=output_stream)


def prompt_positive_integer(label: str, input_stream: TextIO, output_stream: TextIO) -> int:
    while True:
        print(f"{label}: ", end="", file=output_stream, flush=True)
        answer = input_stream.readline()
        if answer == "":
            raise ValueError(f"No value was provided for {label}.")
        try:
            value = int(answer.strip())
        except ValueError:
            value = 0
        if value > 0:
            return value
        print("Enter a positive whole number.", file=output_stream)


def build_vmx(vm_name: str, memory_mb: int, disk_name: str, iso_path: Path) -> str:
    values = [
        (".encoding", "UTF-8"),
        ("config.version", "8"),
        ("virtualHW.version", "22"),
        ("displayName", vm_name),
        ("guestOS", "ubuntu-64"),
        ("memsize", str(memory_mb)),
        ("numvcpus", "2"),
        ("bios.bootOrder", "cdrom,hdd"),
        ("scsi0.present", "TRUE"),
        ("scsi0.virtualDev", "lsilogic"),
        ("scsi0:0.present", "TRUE"),
        ("scsi0:0.fileName", disk_name),
        ("scsi0:0.deviceType", "scsi-hardDisk"),
        ("sata0.present", "TRUE"),
        ("sata0:1.present", "TRUE"),
        ("sata0:1.deviceType", "cdrom-image"),
        ("sata0:1.fileName", str(iso_path.resolve())),
        ("sata0:1.startConnected", "TRUE"),
        ("ethernet0.present", "TRUE"),
        ("ethernet0.connectionType", "nat"),
        ("ethernet0.virtualDev", "e1000"),
    ]
    return "".join(f'{key} = "{value}"\n' for key, value in values)


def locate_tool(name: str) -> Path:
    override = Path(os.environ.get("VMWARE_WORKSTATION_DIR", str(WORKSTATION_DIRECTORY)))
    candidate = override / name
    if candidate.is_file():
        return candidate
    on_path = shutil.which(name)
    if on_path:
        return Path(on_path)
    raise FileNotFoundError(
        f"Cannot find {name}. Install VMware Workstation Pro or set VMWARE_WORKSTATION_DIR."
    )


def create_vm(
    vm_name: str,
    memory_mb: int,
    disk_gb: int,
    iso_path: Path,
    vm_directory: Path,
    disk_tool: Path,
    vmrun: Path,
) -> Path:
    vm_directory.mkdir(parents=True, exist_ok=True)
    vm_path = vm_directory / safe_vm_name(vm_name)
    vm_path.mkdir(exist_ok=False)

    disk_file = f"{vm_path.name}.vmdk"
    vmx_path = vm_path / f"{vm_path.name}.vmx"
    try:
        subprocess.run(
            [str(disk_tool), "-c", "-s", f"{disk_gb}GB", "-a", "lsilogic", "-t", "0", str(vm_path / disk_file)],
            check=True,
        )
        with vmx_path.open("x", encoding="utf-8", newline="\n") as config:
            config.write(build_vmx(vm_path.name, memory_mb, disk_file, iso_path))
        subprocess.run([str(vmrun), "-T", "ws", "start", str(vmx_path), "gui"], check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        raise RuntimeError(f"Provisioning failed. Any files already created remain in {vm_path}: {error}") from error
    return vmx_path


def main() -> int:
    try:
        disk_tool = locate_tool("vmware-vdiskmanager.exe")
        vmrun = locate_tool("vmrun.exe")
        iso_path = select_iso(ISO_DIRECTORY, sys.stdin, sys.stdout)

        suggested_name = default_vm_name(iso_path)
        print(f"VM name [{suggested_name}]: ", end="", flush=True)
        answer = sys.stdin.readline()
        if answer == "":
            raise ValueError("No VM name was provided.")
        vm_name = safe_vm_name(answer.strip() or suggested_name)
        memory_mb = prompt_positive_integer("Memory in MB", sys.stdin, sys.stdout)
        if memory_mb < 512:
            raise ValueError("Memory must be at least 512 MB.")
        disk_gb = prompt_positive_integer("Virtual disk size in GB", sys.stdin, sys.stdout)

        vmx_path = create_vm(vm_name, memory_mb, disk_gb, iso_path, VM_DIRECTORY, disk_tool, vmrun)
        print(f"VM created and started. Configuration: {vmx_path}")
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
