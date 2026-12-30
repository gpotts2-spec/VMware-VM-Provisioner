package inventory

import (
	"path/filepath"
	"testing"
)

func TestCRUD(t *testing.T) {
	store := Inventory{Path: filepath.Join(t.TempDir(), "inventory.json")}
	record := Record{Hostname: "vm1", IP: "192.168.221.10", MAC: "00:0c:29:12:34:56"}
	if err := store.Create(record); err != nil {
		t.Fatal(err)
	}
	if err := store.Create(record); err == nil {
		t.Fatal("expected duplicate hostname error")
	}
	if got, err := store.Read("VM1"); err != nil || got != record {
		t.Fatalf("Read = %#v, %v", got, err)
	}
	record.IP = "192.168.221.11"
	if err := store.Update("vm1", record); err != nil {
		t.Fatal(err)
	}
	if got, err := store.List(); err != nil || len(got) != 1 || got[0] != record {
		t.Fatalf("List = %#v, %v", got, err)
	}
	if err := store.Delete("vm1"); err != nil {
		t.Fatal(err)
	}
	if got, err := store.List(); err != nil || len(got) != 0 {
		t.Fatalf("List after delete = %#v, %v", got, err)
	}
}
