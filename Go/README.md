# Go Implementation

Run `go run .` from this folder. The script reads the shared `../config.json`, lists ISO files from its `isoDirectory`, and uses its `defaultISO`. It asks for a VM name and defaults memory to 6 GB and disk size to 20 GB. It then creates and starts the VM under the configured `vmDirectory`.

Run the local unit tests with `go test ./...`.
