# VMware VM Provisioner

A learning project that provisions an equivalent Ubuntu virtual machine from Windows using Python and Go. The target is local VMware Workstation Pro.

## Project status

Workstation Pro 26.0.1 is installed on this host. The interactive scripts will list ISO files from `D:\ISO images`, default to `ubuntu-24.04.5-live-server-amd64.iso`, and place new VM folders under `D:\VMimages`.

## Layout

- `Python/` contains the Python implementation.
- `Go/` contains the Go implementation.
- `docs/` contains the behavior specification and VMware tool notes.

See the [interactive walkthrough](docs/QUICKSTART.md) for a sample run and the generated VM settings.

Both implementations should accept the same inputs and produce equivalent results so their code can be compared side by side.

## Next step

Run both scripts with the same values, compare the generated VM configuration, and validate a small VM.
