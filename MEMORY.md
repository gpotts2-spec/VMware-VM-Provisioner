# VMware VM Provisioner Memory

## Current Status
Created 2026-12-27. Matching interactive Python and Go scripts use a shared configuration file. Unit tests and Go vet pass. The scripts have not been run against VMware.

## Key Facts & Decisions
- Target is VMware Workstation Pro 26.0.1 on Windows.
- Root `config.json` controls `isoDirectory`, `vmDirectory`, `defaultISO`, and `workstationDirectory` for both implementations.
- Both implementations read `config.json` for `isoDirectory`, `vmDirectory`, `defaultISO`, and `workstationDirectory`.
- ISO picker scans `D:\ISO images`, marks `ubuntu-24.04.5-live-server-amd64.iso` as the default, and uses Enter to select it.
- New VM folders go under `D:\VMimages`; an existing VM folder is refused.
- Both implementations prompt for memory and disk size in GB, defaulting to 6 GB and 20 GB respectively. Memory is converted to 6144 MB in the VMX. They create a growable VMDK, use two virtual CPUs and NAT networking, and start the VM after writing its configuration.

## Next Steps
- Review a generated VM using a small test configuration.
- Run one real VM integration check and compare Python and Go output.
