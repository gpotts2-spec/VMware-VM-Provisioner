# Configuration

Both implementations read the project-root `config.json` so you can set the paths once.

| Field | What to set |
| --- | --- |
| `isoDirectory` | Folder whose `.iso` files appear in the selection list. |
| `vmDirectory` | Parent folder for newly created VM folders. |
| `defaultISO` | ISO filename to highlight and select when you press Enter. It must be inside `isoDirectory`. |
| `workstationDirectory` | VMware Workstation folder containing `vmrun.exe` and `vmware-vdiskmanager.exe`. |

Edit the Windows paths for your system. In JSON, each backslash is written twice.

```json
{
  "isoDirectory": "D:\\ISO images",
  "vmDirectory": "D:\\VMimages",
  "defaultISO": "ubuntu-24.04.5-live-server-amd64.iso",
  "workstationDirectory": "C:\\Program Files\\VMware\\VMware Workstation"
}
```

By default, Python finds this file relative to its script. Go looks in the current folder and its parent, which covers the documented `go run .` command from `Go/`. To use a config file elsewhere, set `VM_PROVISIONER_CONFIG` to its path before launching either program.
