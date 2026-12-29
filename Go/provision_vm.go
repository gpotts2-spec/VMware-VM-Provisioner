// Command provision_vm creates and starts an Ubuntu VM with VMware Workstation Pro.
package main

import (
	"bufio"
	"encoding/json"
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
	configFileName = "config.json"
)

var invalidVMName = regexp.MustCompile(`[^A-Za-z0-9._-]+`)

type provisionerConfig struct {
	ISODirectory         string `json:"isoDirectory"`
	VMDirectory          string `json:"vmDirectory"`
	DefaultISO           string `json:"defaultISO"`
	WorkstationDirectory string `json:"workstationDirectory"`
}

func main() {
	if err := run(os.Stdin, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, "Error:", err)
		os.Exit(1)
	}
}

func run(input io.Reader, output io.Writer) error {
	config, err := loadConfig()
	if err != nil {
		return err
	}
	diskTool, err := locateTool("vmware-vdiskmanager.exe", config.WorkstationDirectory)
	if err != nil {
		return err
	}
	vmrun, err := locateTool("vmrun.exe", config.WorkstationDirectory)
	if err != nil {
		return err
	}

	reader := bufio.NewReader(input)
	isoPath, err := selectISO(config.ISODirectory, config.DefaultISO, reader, output)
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

	memoryGB, err := promptPositiveInteger(reader, output, "Memory in GB", 6)
	if err != nil {
		return err
	}
	memoryMB := memoryGBToMB(memoryGB)
	diskGB, err := promptPositiveInteger(reader, output, "Virtual disk size in GB", 20)
	if err != nil {
		return err
	}

	vmxPath, err := createVM(vmName, memoryMB, diskGB, isoPath, config.VMDirectory, diskTool, vmrun)
	if err != nil {
		return err
	}
	fmt.Fprintf(output, "VM created and started. Configuration: %s\n", vmxPath)
	if mac := readVMMAC(vmxPath); mac != "" {
		fmt.Fprintf(output, "MAC address: %s\n", mac)
	} else {
		fmt.Fprintln(output, "MAC address: Unavailable in VM configuration")
	}
	return nil
}

func readVMMAC(vmxPath string) string {
	contents, err := os.ReadFile(vmxPath)
	if err != nil {
		return ""
	}
	for _, key := range []string{"ethernet0.address", "ethernet0.generatedAddress"} {
		pattern := regexp.MustCompile(`(?im)^\s*` + regexp.QuoteMeta(key) + `\s*=\s*"([0-9a-f]{2}(?::[0-9a-f]{2}){5})"`)
		if match := pattern.FindSubmatch(contents); len(match) > 1 {
			return string(match[1])
		}
	}
	return ""
}

func loadConfig() (provisionerConfig, error) {
	if path := os.Getenv("VM_PROVISIONER_CONFIG"); path != "" {
		return readConfig(path)
	}
	cwd, err := os.Getwd()
	if err != nil {
		return provisionerConfig{}, fmt.Errorf("find config.json: %w", err)
	}
	candidates := []string{
		filepath.Join(cwd, configFileName),
		filepath.Join(cwd, "..", configFileName),
	}
	for _, path := range candidates {
		if info, statErr := os.Stat(path); statErr == nil && !info.IsDir() {
			return readConfig(path)
		}
	}
	return provisionerConfig{}, fmt.Errorf("config.json not found in %s or its parent; set VM_PROVISIONER_CONFIG to a config file path", cwd)
}

func readConfig(path string) (provisionerConfig, error) {
	contents, err := os.ReadFile(path)
	if err != nil {
		return provisionerConfig{}, fmt.Errorf("read config file %s: %w", path, err)
	}
	var config provisionerConfig
	if err := json.Unmarshal(contents, &config); err != nil {
		return provisionerConfig{}, fmt.Errorf("parse config file %s: %w", path, err)
	}
	missing := make([]string, 0, 4)
	if strings.TrimSpace(config.ISODirectory) == "" {
		missing = append(missing, "isoDirectory")
	}
	if strings.TrimSpace(config.VMDirectory) == "" {
		missing = append(missing, "vmDirectory")
	}
	if strings.TrimSpace(config.DefaultISO) == "" {
		missing = append(missing, "defaultISO")
	}
	if strings.TrimSpace(config.WorkstationDirectory) == "" {
		missing = append(missing, "workstationDirectory")
	}
	if len(missing) > 0 {
		return provisionerConfig{}, fmt.Errorf("config file needs non-empty values for: %s", strings.Join(missing, ", "))
	}
	return config, nil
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

func promptPositiveInteger(reader *bufio.Reader, output io.Writer, label string, defaultValue int) (int, error) {
	for {
		if defaultValue > 0 {
			fmt.Fprintf(output, "%s [%d]: ", label, defaultValue)
		} else {
			fmt.Fprintf(output, "%s: ", label)
		}
		answer, err := readAnswer(reader)
		if err != nil {
			return 0, fmt.Errorf("read %s: %w", label, err)
		}
		if answer == "" && defaultValue > 0 {
			return defaultValue, nil
		}
		value, parseErr := strconv.Atoi(answer)
		if parseErr == nil && value > 0 {
			return value, nil
		}
		fmt.Fprintln(output, "Enter a positive whole number.")
	}
}

func memoryGBToMB(memoryGB int) int {
	return memoryGB * 1024
}

func selectISO(directory, defaultISO string, reader *bufio.Reader, output io.Writer) (string, error) {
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

func locateTool(name, workstationDirectory string) (string, error) {
	candidate := filepath.Join(workstationDirectory, name)
	if info, err := os.Stat(candidate); err == nil && !info.IsDir() {
		return candidate, nil
	}
	if path, err := exec.LookPath(name); err == nil {
		return path, nil
	}
	return "", fmt.Errorf("cannot find %s in %s or on PATH; check workstationDirectory in config.json", name, workstationDirectory)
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
