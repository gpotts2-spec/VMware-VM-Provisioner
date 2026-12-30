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

## Optional utilities

See the [local inventory guide](docs/INVENTORY.md) for the Python and Go CRUD modules.

The provisioning scripts print the first adapter's MAC when it is recorded in the VM's `.vmx` file. VMware may write it after the script finishes.

To read it later, run `python .\Python\show_vm_mac.py "D:\VMimages\YourVM"` from the project root. The folder must contain exactly one `.vmx` file. This utility only reads the file.

The Python `next_address.next_address(used)` and Go `nextaddress.NextAddress(used, subnet)` helpers select the address after the highest supplied IPv4 address. Both default to `192.168.221.0/24` when the subnet is omitted in Python or empty in Go. They do not check actual address availability or modify DHCP settings.

The optional utilities are untested. Use them at your own risk and verify results manually before use.

## Next step

Run both scripts with the same values, compare the generated VM configuration, and validate a small VM.
