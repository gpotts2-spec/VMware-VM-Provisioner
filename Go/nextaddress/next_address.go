// Package nextaddress selects the next IPv4 host address from supplied values.
package nextaddress

import (
	"encoding/binary"
	"fmt"
	"net/netip"
)

const DefaultSubnet = "192.168.221.0/24"

// NextAddress returns the host address following the highest supplied address.
func NextAddress(used []string, subnet string) (string, error) {
	if subnet == "" {
		subnet = DefaultSubnet
	}
	network, err := netip.ParsePrefix(subnet)
	if err != nil || !network.Addr().Is4() {
		return "", fmt.Errorf("invalid IPv4 subnet: %s", subnet)
	}
	network = network.Masked()
	baseBytes := network.Addr().As4()
	base := uint64(binary.BigEndian.Uint32(baseBytes[:]))
	size := uint64(1) << (32 - network.Bits())
	if size < 4 {
		return "", fmt.Errorf("subnet has no usable host addresses")
	}
	candidate := base + 1
	for _, value := range used {
		address, parseErr := netip.ParseAddr(value)
		if parseErr != nil || !address.Is4() || !network.Contains(address) {
			return "", fmt.Errorf("invalid address for subnet: %s", value)
		}
		bytes := address.As4()
		next := uint64(binary.BigEndian.Uint32(bytes[:])) + 1
		if next > candidate {
			candidate = next
		}
	}
	if candidate >= base+size-1 {
		return "", fmt.Errorf("no next host address available")
	}
	var bytes [4]byte
	binary.BigEndian.PutUint32(bytes[:], uint32(candidate))
	return netip.AddrFrom4(bytes).String(), nil
}
