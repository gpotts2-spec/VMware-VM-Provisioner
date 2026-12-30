# Local VM inventory

The Python and Go modules share a JSON array of records with `hostname`, `ip`, and `mac` strings. They operate only on the file path you provide. A missing file starts as an empty inventory.

## Python

With `Python` on the import path:

```python
from inventory import Inventory

store = Inventory("inventory.json")
store.create({"hostname": "ubuntu01", "ip": "192.168.221.10", "mac": "00:0c:29:12:34:56"})
record = store.read("ubuntu01")
records = store.list()
store.update("ubuntu01", {**record, "ip": "192.168.221.11"})
store.delete("ubuntu01")
```

## Go

Import `vmware-vm-provisioner/go/inventory` from the Go module:

```go
store := inventory.Inventory{Path: "inventory.json"}
record := inventory.Record{Hostname: "ubuntu01", IP: "192.168.221.10", MAC: "00:0c:29:12:34:56"}
err := store.Create(record) // Check err before continuing.
```

The other methods are `Read(hostname)`, `List()`, `Update(hostname, record)` and `Delete(hostname)`. Each returns an error, with `Read` and `List` also returning data.

Hostnames are matched case-insensitively. Records require nonempty fields. The modules do not verify address formats, detect duplicate IPs or MACs, or check actual address availability. Writes replace the local file. Avoid simultaneous writers and keep a backup.

## JSON export example

From the project root, run `python .\Python\export_inventory.py .\examples\inventory.json` to print the included sample inventory as JSON. The example does not change the inventory. A missing file produces an empty array. The sample records are fictional.

Example output

```json
[
  {
    "hostname": "ubuntu01",
    "ip": "192.168.221.10",
    "mac": "00:0c:29:12:34:56"
  },
  {
    "hostname": "ubuntu02",
    "ip": "192.168.221.11",
    "mac": "00:0c:29:12:34:57"
  }
]
```

The inventory is separate from provisioning and does not read or modify `DHCP.snipet.conf` or VMware settings. Any DHCP changes remain manual.

## Additional reference

- [Configuring VMware DHCP Server to provide static IP](https://community.broadcom.com/vmware-cloud-foundation/communities/community-home/digestviewer/viewthread?GroupId=7171&MessageKey=ce2cf7a9-2aed-47c0-81ed-c1c68005e331&CommunityKey=fb707ac3-9412-4fad-b7af-018f5da56d9f) — Broadcom Community discussion from 2015. This is a community reference, not current official product documentation.
