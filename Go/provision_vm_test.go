package main

import (
	"bufio"
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestDefaultVMName(t *testing.T) {
	got := defaultVMName(filepath.Join(`D:\ISO images`, defaultISO))
	if got != "Ubuntu-24.04.5-Server" {
		t.Fatalf("defaultVMName() = %q, want Ubuntu-24.04.5-Server", got)
	}
}

func TestSafeVMName(t *testing.T) {
	got, err := safeVMName("Ubuntu: test?")
	if err != nil {
		t.Fatalf("safeVMName() returned error: %v", err)
	}
	if got != "Ubuntu-test" {
		t.Fatalf("safeVMName() = %q, want Ubuntu-test", got)
	}
}

func TestSelectISODefaultOnEnter(t *testing.T) {
	directory := t.TempDir()
	if err := os.WriteFile(filepath.Join(directory, defaultISO), nil, 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(directory, "other.iso"), nil, 0600); err != nil {
		t.Fatal(err)
	}
	var output bytes.Buffer
	got, err := selectISO(directory, bufio.NewReader(strings.NewReader("\n")), &output)
	if err != nil {
		t.Fatalf("selectISO() returned error: %v", err)
	}
	if filepath.Base(got) != defaultISO {
		t.Fatalf("selectISO() = %q, want default ISO", got)
	}
	if !strings.Contains(output.String(), defaultISO+" (default)") {
		t.Fatalf("picker output did not mark the default ISO: %s", output.String())
	}
}

func TestBuildVMX(t *testing.T) {
	config := buildVMX("Ubuntu-24.04.5-Server", 4096, "vm.vmdk", `D:\ISO images\`+defaultISO)
	for _, expected := range []string{
		`memsize = "4096"`,
		`bios.bootOrder = "cdrom,hdd"`,
		`scsi0:0.fileName = "vm.vmdk"`,
		`sata0:1.deviceType = "cdrom-image"`,
		defaultISO,
	} {
		if !strings.Contains(config, expected) {
			t.Errorf("VMX config missing %q", expected)
		}
	}
}
