# Local VMware Tool Notes

Observed on this Windows host on 2026-12-27.

- Workstation Pro reports version 26.0.1 build 25688693.
- Executables are in `C:\Program Files\VMware\VMware Workstation\`.
- `vmware-vdiskmanager.exe` help lists a create operation with disk capacity, type, and adapter options.
- `vmrun.exe` help lists operations including start and clone. It does not list a general create operation.
- The candidate provisioning flow is to validate input, create a VMDK, write a VMX file with the selected VM settings and ISO, then start the VM through `vmrun`.

Confirm the VMX settings and boot behavior using the selected guest OS before relying on this flow. Prefer the installed version’s documentation when available. [Workstation Pro documentation](https://techdocs.broadcom.com/us/en/vmware-cis/desktop-hypervisors/workstation-pro/26H1.html)
