// Command provision_vm creates and starts an Ubuntu VM with VMware Workstation Pro.
package main

import (
	"bufio"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

const (
	isoDirectory         = `D:\ISO images`
	vmDirectory          = `D:\VMimages`
	defaultISO           = "ubuntu-24.04.5-live-server-amd64.iso"
	workstationDirectory = `C:\Program Files\VMware\VMware Workstation`
)

var invalidVMName = regexp.MustCompile(`[^A-Za-z0-9._-]+`)

func main() {
	if err := run(os.Stdin, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, "Error:", err)
		os.Exit(1)
	}
}

func run(input io.Reader, output io.Writer) error {
	diskTool, err := locateTool("vmware-vdiskmanager.exe")
	if err != nil {
		return err
	}
	vmrun, err := locateTool("vmrun.exe")
	if err != nil {
		return err
	}

	reader := bufio.NewReader(input)
	isoPath, err := selectISO(isoDirectory, reader, output)
	if err != nil {
		return err
	}

	nameDefault := defaultVMName(isoPath)
	fmt.Fprintf(output, "VM name [%s]: ", nameDefault)
	answer, err := readAnswer(reader)
	if err != nil {
		return fmt.Errorf("read VM name: %w", err)
	}
	if answer == "" {
		answer = nameDefault
	}
	vmName, err := safeVMName(answer)
	if err != nil {
		return err
	}

	memoryMB, err := promptPositiveInteger(reader, output, "Memory in MB")
	if err != nil {
		return err
	}
	if memoryMB < 512 {
		return errors.New("memory must be at least 512 MB")
	}
	diskGB, err := promptPositiveInteger(reader, output, "Virtual disk size in GB")
	if err != nil {
		return err
	}

	vmxPath, err := createVM(vmName, memoryMB, diskGB, isoPath, vmDirectory, diskTool, vmrun)
	if err != nil {
		return err
	}
	fmt.Fprintf(output, "VM created and started. Configuration: %s\n", vmxPath)
	return nil
}

func readAnswer(reader *bufio.Reader) (string, error) {
	answer, err := reader.ReadString('\n')
	if err != nil && !errors.Is(err, io.EOF) {
		return "", err
	}
	if errors.Is(err, io.EOF) && answer == "" {
		return "", errors.New("no input was provided")
	}
	return strings.TrimSpace(answer), nil
}

func promptPositiveInteger(reader *bufio.Reader, output io.Writer, label string) (int, error) {
	for {
		fmt.Fprintf(output, "%s: ", label)
		answer, err := readAnswer(reader)
		if err != nil {
			return 0, fmt.Errorf("read %s: %w", label, err)
		}
		value, parseErr := strconv.Atoi(answer)
		if parseErr == nil && value > 0 {
			return value, nil
		}
		fmt.Fprintln(output, "Enter a positive whole number.")
	}
}

func selectISO(directory string, reader *bufio.Reader, output io.Writer) (string, error) {
	entries, err := os.ReadDir(directory)
	if err != nil {
		return "", fmt.Errorf("read ISO directory %s: %w", directory, err)
	}

	var available []string
	for _, entry := range entries {
		if !entry.IsDir() && strings.EqualFold(filepath.Ext(entry.Name()), ".iso") {
			available = append(available, filepath.Join(directory, entry.Name()))
		}
	}
	sort.Slice(available, func(i, j int) bool {
		return strings.ToLower(filepath.Base(available[i])) < strings.ToLower(filepath.Base(available[j]))
	})
	if len(available) == 0 {
		return "", fmt.Errorf("no .iso files found in %s", directory)
	}

	defaultIndex := -1
	for index, path := range available {
		if strings.EqualFold(filepath.Base(path), defaultISO) {
			defaultIndex = index
			break
		}
	}
	fmt.Fprintf(output, "Available ISO files in %s\n", directory)
	for index, path := range available {
		marker := ""
		if index == defaultIndex {
			marker = " (default)"
		}
		fmt.Fprintf(output, "  %d. %s%s\n", index+1, filepath.Base(path), marker)
	}

	defaultChoice := ""
	if defaultIndex >= 0 {
		defaultChoice = strconv.Itoa(defaultIndex + 1)
	}
	for {
		if defaultChoice == "" {
			fmt.Fprint(output, "Select an ISO by number: ")
		} else {
			fmt.Fprintf(output, "Select an ISO by number [%s]: ", defaultChoice)
		}
		answer, err := readAnswer(reader)
		if err != nil {
			return "", fmt.Errorf("select ISO: %w", err)
		}
		if answer == "" && defaultIndex >= 0 {
			return available[defaultIndex], nil
		}
		choice, parseErr := strconv.Atoi(answer)
		if parseErr == nil && choice >= 1 && choice <= len(available) {
			return available[choice-1], nil
		}
		fmt.Fprintln(output, "Enter one of the listed numbers.")
	}
}

func defaultVMName(isoPath string) string {
	base := filepath.Base(isoPath)
	name := strings.TrimSuffix(base, filepath.Ext(base))
	name = strings.TrimPrefix(name, "ubuntu-")
	name = strings.TrimSuffix(name, "-amd64")
	switch {
	case strings.HasSuffix(name, "-live-server"):
		name = strings.TrimSuffix(name, "-live-server") + "-Server"
	case strings.HasSuffix(name, "-server"):
		name = strings.TrimSuffix(name, "-server") + "-Server"
	case strings.HasSuffix(name, "-desktop"):
		name = strings.TrimSuffix(name, "-desktop") + "-Desktop"
	}
	return "Ubuntu-" + name
}

func safeVMName(value string) (string, error) {
	name := invalidVMName.ReplaceAllString(strings.TrimSpace(value), "-")
	name = strings.Trim(name, " .-")
	if name == "" {
		return "", errors.New("VM name must contain a letter or number")
	}
	return name, nil
}

func buildVMX(vmName string, memoryMB int, diskName, isoPath string) string {
	values := [][2]string{
		{".encoding", "UTF-8"},
		{"config.version", "8"},
		{"virtualHW.version", "22"},
		{"displayName", vmName},
		{"guestOS", "ubuntu-64"},
		{"memsize", strconv.Itoa(memoryMB)},
		{"numvcpus", "2"},
		{"bios.bootOrder", "cdrom,hdd"},
		{"scsi0.present", "TRUE"},
		{"scsi0.virtualDev", "lsilogic"},
		{"scsi0:0.present", "TRUE"},
		{"scsi0:0.fileName", diskName},
		{"scsi0:0.deviceType", "scsi-hardDisk"},
		{"sata0.present", "TRUE"},
		{"sata0:1.present", "TRUE"},
		{"sata0:1.deviceType", "cdrom-image"},
		{"sata0:1.fileName", isoPath},
		{"sata0:1.startConnected", "TRUE"},
		{"ethernet0.present", "TRUE"},
		{"ethernet0.connectionType", "nat"},
		{"ethernet0.virtualDev", "e1000"},
	}
	var builder strings.Builder
	for _, value := range values {
		fmt.Fprintf(&builder, "%s = %s\n", value[0], strconv.Quote(value[1]))
	}
	return builder.String()
}

func locateTool(name string) (string, error) {
	directory := os.Getenv("VMWARE_WORKSTATION_DIR")
	if directory == "" {
		directory = workstationDirectory
	}
	candidate := filepath.Join(directory, name)
	if info, err := os.Stat(candidate); err == nil && !info.IsDir() {
		return candidate, nil
	}
	if path, err := exec.LookPath(name); err == nil {
		return path, nil
	}
	return "", fmt.Errorf("cannot find %s; install VMware Workstation Pro or set VMWARE_WORKSTATION_DIR", name)
}

func createVM(vmName string, memoryMB, diskGB int, isoPath, root, diskTool, vmrun string) (string, error) {
	if err := os.MkdirAll(root, 0755); err != nil {
		return "", fmt.Errorf("create VM destination %s: %w", root, err)
	}
	vmPath := filepath.Join(root, vmName)
	if err := os.Mkdir(vmPath, 0755); err != nil {
		return "", fmt.Errorf("create VM folder %s: %w", vmPath, err)
	}
	diskName := vmName + ".vmdk"
	vmxPath := filepath.Join(vmPath, vmName+".vmx")
	command := exec.Command(diskTool, "-c", "-s", fmt.Sprintf("%dGB", diskGB), "-a", "lsilogic", "-t", "0", filepath.Join(vmPath, diskName))
	command.Stdout = os.Stdout
	command.Stderr = os.Stderr
	if err := command.Run(); err != nil {
		return "", fmt.Errorf("create virtual disk; any files already created remain in %s: %w", vmPath, err)
	}
	config, err := os.OpenFile(vmxPath, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0644)
	if err != nil {
		return "", fmt.Errorf("write VM configuration; VM files remain in %s: %w", vmPath, err)
	}
	_, writeErr := io.WriteString(config, buildVMX(vmName, memoryMB, diskName, isoPath))
	closeErr := config.Close()
	if writeErr != nil {
		return "", fmt.Errorf("write VM configuration; VM files remain in %s: %w", vmPath, writeErr)
	}
	if closeErr != nil {
		return "", fmt.Errorf("close VM configuration; VM files remain in %s: %w", vmPath, closeErr)
	}
	start := exec.Command(vmrun, "-T", "ws", "start", vmxPath, "gui")
	start.Stdout = os.Stdout
	start.Stderr = os.Stderr
	if err := start.Run(); err != nil {
		return "", fmt.Errorf("start VM; VM files remain in %s: %w", vmPath, err)
	}
	return vmxPath, nil
}
