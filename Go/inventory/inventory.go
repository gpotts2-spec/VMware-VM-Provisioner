// Package inventory manages local JSON records without changing VMware settings.
package inventory

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

type Record struct {
	Hostname string `json:"hostname"`
	IP       string `json:"ip"`
	MAC      string `json:"mac"`
}

type Inventory struct{ Path string }

func validate(r Record) error {
	if strings.TrimSpace(r.Hostname) == "" || strings.TrimSpace(r.IP) == "" || strings.TrimSpace(r.MAC) == "" {
		return fmt.Errorf("record fields must be nonempty strings")
	}
	return nil
}

func (s Inventory) List() ([]Record, error) {
	data, err := os.ReadFile(s.Path)
	if os.IsNotExist(err) {
		return []Record{}, nil
	}
	if err != nil {
		return nil, err
	}
	var records []Record
	if err := json.Unmarshal(data, &records); err != nil {
		return nil, err
	}
	if records == nil {
		return nil, fmt.Errorf("inventory must be a JSON array")
	}
	for _, r := range records {
		if err := validate(r); err != nil {
			return nil, err
		}
	}
	return records, nil
}

func index(records []Record, hostname string) int {
	for i, r := range records {
		if strings.EqualFold(r.Hostname, hostname) {
			return i
		}
	}
	return -1
}

func (s Inventory) Read(hostname string) (Record, error) {
	records, err := s.List()
	if err != nil {
		return Record{}, err
	}
	i := index(records, hostname)
	if i < 0 {
		return Record{}, fmt.Errorf("hostname not found: %s", hostname)
	}
	return records[i], nil
}

func (s Inventory) Create(r Record) error {
	if err := validate(r); err != nil {
		return err
	}
	records, err := s.List()
	if err != nil {
		return err
	}
	if index(records, r.Hostname) >= 0 {
		return fmt.Errorf("hostname already exists")
	}
	return s.save(append(records, r))
}

func (s Inventory) Update(hostname string, r Record) error {
	if err := validate(r); err != nil {
		return err
	}
	records, err := s.List()
	if err != nil {
		return err
	}
	i := index(records, hostname)
	if i < 0 {
		return fmt.Errorf("hostname not found: %s", hostname)
	}
	if j := index(records, r.Hostname); j >= 0 && j != i {
		return fmt.Errorf("hostname already exists")
	}
	records[i] = r
	return s.save(records)
}

func (s Inventory) Delete(hostname string) error {
	records, err := s.List()
	if err != nil {
		return err
	}
	i := index(records, hostname)
	if i < 0 {
		return fmt.Errorf("hostname not found: %s", hostname)
	}
	return s.save(append(records[:i], records[i+1:]...))
}

func (s Inventory) save(records []Record) error {
	data, err := json.MarshalIndent(records, "", "  ")
	if err != nil {
		return err
	}
	f, err := os.CreateTemp(filepath.Dir(s.Path), ".inventory-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	_, err = f.Write(append(data, '\n'))
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	return os.Rename(f.Name(), s.Path)
}
