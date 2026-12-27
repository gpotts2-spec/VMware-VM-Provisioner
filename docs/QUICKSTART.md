# Interactive Walkthrough

Run the Python version with `python provision_vm.py` from the `Python/` folder. Run the Go version with `go run .` from `Go/`. Both read the shared `config.json` in the project root and ask the same questions.

The current ISO folder contains several Ubuntu images. The default ISO appears with a marker. The selection number can change as files are added or removed.

```text
Available ISO files in D:\ISO images
  1. edubuntu-26.04-desktop-amd64.iso
  2. ubuntu-24.04.4-desktop-amd64.iso
  3. ubuntu-24.04.5-live-server-amd64.iso (default)
  ...
Select an ISO by number [3]:
VM name [Ubuntu-24.04.5-Server]:
Memory in GB [6]:
Virtual disk size in GB [20]:
```

Pressing Enter at the ISO prompt selects the default image. Pressing Enter at the VM name prompt uses the suggested name. The size prompts default to 6 GB of memory and 20 GB of virtual disk.

This example creates the VM folder at `D:\VMimages\Ubuntu-24.04.5-Server`. It uses two virtual CPUs, NAT networking, and a single growable 20 GB virtual disk. The destination folder must not already exist.

## How the settings map

- `memsize` stores memory in MB, so the default 6 GB becomes 6144 MB.
- `scsi0:0.fileName` points to the newly created virtual disk.
- `sata0:1.fileName` points to the selected ISO and `startConnected` attaches it at startup.
- `bios.bootOrder` puts the CD-ROM before the empty disk for installation startup.
- `vmrun -T ws start <VMX path> gui` opens and starts the new VM.

The unit tests check prompt behavior and VMX generation without creating a VM or running VMware commands. The first real VM should be treated as an integration check.
