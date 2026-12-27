# VMware VM Provisioner

A learning project that provisions an equivalent Ubuntu virtual machine from Windows using Python and Go. The target is local VMware Workstation Pro.

## Project status

Workstation Pro 26.0.1 is installed on this host. The interactive scripts will list ISO files from `D:\ISO images`, default to `ubuntu-24.04.5-live-server-amd64.iso`, use 6 GB of memory and a 20 GB disk as defaults, and place new VM folders under `D:\VMimages`.

Both implementations read the shared settings from [`config.json`](config.json). Edit its four fields to match another Windows system.

See the [configuration guide](docs/CONFIGURATION.md) for what each field controls.

## Layout

- `Python/` contains the Python implementation.
- `Go/` contains the Go implementation.
- `docs/` contains the behavior specification and VMware tool notes.

See the [interactive walkthrough](docs/QUICKSTART.md) for a sample run and the generated VM settings.

Both implementations should accept the same inputs and produce equivalent results so their code can be compared side by side.

## Next step

Run both scripts with the same values, compare the generated VM configuration, and validate a small VM.
