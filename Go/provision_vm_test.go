package main

import (
	"bufio"
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestReadVMMAC(t *testing.T) {
	path := filepath.Join(t.TempDir(), "sample.vmx")
	for _, tc := range []struct{ contents, want string }{
		{`ethernet0.generatedAddress = "00:0c:29:12:34:56"`, "00:0c:29:12:34:56"},
		{`ethernet0.address = "00:50:56:12:34:56"`, "00:50:56:12:34:56"},
		{`ethernet0.generatedAddress = "invalid"`, ""},
		{`displayName = "sample"`, ""},
	} {
		if err := os.WriteFile(path, []byte(tc.contents), 0600); err != nil {
			t.Fatal(err)
		}
		if got := readVMMAC(path); got != tc.want {
			t.Errorf("readVMMAC(%q) = %q, want %q", tc.contents, got, tc.want)
		}
	}
	if got := readVMMAC(path + ".missing"); got != "" {
		t.Errorf("missing file: got %q, want empty", got)
	}
}

func TestDefaultVMName(t *testing.T) {
	got := defaultVMName(filepath.Join(`D:\ISO images`, "ubuntu-24.04.5-live-server-amd64.iso"))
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

func TestMemoryPromptDefaultsToSixGBAndConvertsToMB(t *testing.T) {
	var output bytes.Buffer
	memoryGB, err := promptPositiveInteger(bufio.NewReader(strings.NewReader("\n")), &output, "Memory in GB", 6)
	if err != nil {
		t.Fatalf("promptPositiveInteger() returned error: %v", err)
	}
	if memoryGB != 6 || memoryGBToMB(memoryGB) != 6144 {
		t.Fatalf("memory conversion = %d GB and %d MB, want 6 GB and 6144 MB", memoryGB, memoryGBToMB(memoryGB))
	}
}

func TestDiskPromptDefaultsToTwentyGB(t *testing.T) {
	var output bytes.Buffer
	diskGB, err := promptPositiveInteger(bufio.NewReader(strings.NewReader("\n")), &output, "Virtual disk size in GB", 20)
	if err != nil {
		t.Fatalf("promptPositiveInteger() returned error: %v", err)
	}
	if diskGB != 20 {
		t.Fatalf("disk size = %d GB, want 20 GB", diskGB)
	}
}

func TestSelectISODefaultOnEnter(t *testing.T) {
	directory := t.TempDir()
	defaultISO := "ubuntu-24.04.5-live-server-amd64.iso"
	if err := os.WriteFile(filepath.Join(directory, defaultISO), nil, 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(directory, "other.iso"), nil, 0600); err != nil {
		t.Fatal(err)
	}
	var output bytes.Buffer
	got, err := selectISO(directory, defaultISO, bufio.NewReader(strings.NewReader("\n")), &output)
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

func TestReadConfigUsesSharedFieldNames(t *testing.T) {
	path := filepath.Join(t.TempDir(), "config.json")
	contents := `{"isoDirectory":"D:\\ISO images","vmDirectory":"D:\\VMimages","defaultISO":"ubuntu.iso","workstationDirectory":"C:\\VMware"}`
	if err := os.WriteFile(path, []byte(contents), 0600); err != nil {
		t.Fatal(err)
	}
	t.Setenv("VM_PROVISIONER_CONFIG", path)
	config, err := loadConfig()
	if err != nil {
		t.Fatalf("loadConfig() returned error: %v", err)
	}
	if config.ISODirectory != `D:\ISO images` || config.VMDirectory != `D:\VMimages` || config.DefaultISO != "ubuntu.iso" || config.WorkstationDirectory != `C:\VMware` {
		t.Fatalf("loadConfig() = %#v, unexpected values", config)
	}
}

func TestBuildVMX(t *testing.T) {
	config := buildVMX("Ubuntu-24.04.5-Server", 6144, "vm.vmdk", `D:\ISO images\ubuntu-24.04.5-live-server-amd64.iso`)
	for _, expected := range []string{
		`memsize = "6144"`,
		`bios.bootOrder = "cdrom,hdd"`,
		`scsi0:0.fileName = "vm.vmdk"`,
		`sata0:1.deviceType = "cdrom-image"`,
		"ubuntu-24.04.5-live-server-amd64.iso",
	} {
		if !strings.Contains(config, expected) {
			t.Errorf("VMX config missing %q", expected)
		}
	}
}
