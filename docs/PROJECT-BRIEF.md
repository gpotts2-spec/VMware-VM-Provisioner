# Project Brief

## Goal
Create matching Windows-run tools that provision and start an Ubuntu VM in local VMware Workstation Pro. Each asks for a VM name, disk size, and memory size, then lets the user choose an ISO from `D:\ISO images`. The picker defaults to `ubuntu-24.04.5-live-server-amd64.iso`. New VM folders go under `D:\VMimages`.

Both tools read the same project-root `config.json` for ISO folder, VM folder, default ISO filename, and Workstation installation folder.

## Initial behavior

The user supplies the VM name. Memory is entered in GB and defaults to 6 GB. Disk capacity is entered in GB and defaults to 20 GB. The tool validates settings and paths, creates a VM folder and virtual disk, writes the VMX configuration, starts the VM, and reports the resulting `.vmx` path or a clear error. The Python and Go versions use the same inputs and follow the same steps.

## VMware tools

The installed Workstation Pro version is 26.0.1 build 25688693. Local command help shows that `vmware-vdiskmanager.exe` can create a virtual disk and `vmrun.exe` can start and clone VMs. The `vmrun` command list does not include a general VM creation command. The candidate flow is to create the disk, write a VMX configuration, and start that configuration with `vmrun`. Existing Ubuntu VM files on this host use hardware version 22, `guestOS = "ubuntu-64"`, SCSI disks, and a SATA CD-ROM. Validate a newly generated VM before routine use.

## Initial choices

- VM destination root is `D:\VMimages`; each VM gets a separate folder.
- Disk capacity and memory are entered in GB. Defaults are 20 GB disk and 6 GB memory.
- Use 2 virtual CPUs, SCSI `lsilogic`, a SATA CD-ROM, and NAT networking for the first version.
- Create a single growable VMDK whose maximum capacity is the requested disk size.
- Refuse an existing VM folder to avoid overwriting files.

## Learning approach

Keep the two implementations structurally easy to compare. Explain the same operation in both languages and note language-specific differences in command execution, validation, errors, and tests.
