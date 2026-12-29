"""Select the next IPv4 address after the highest supplied address."""

from ipaddress import IPv4Address, IPv4Network
from typing import Iterable


def next_address(used: Iterable[str], subnet: str = "192.168.221.0/24") -> str:
    """Return the next host address, or raise ValueError if none remains."""
    network = IPv4Network(subnet, strict=False)
    if network.prefixlen > 30:
        raise ValueError("Subnet has no usable host addresses")
    addresses = [IPv4Address(value) for value in used]
    if any(address not in network for address in addresses):
        raise ValueError("Address outside subnet")
    first = int(network.network_address) + 1
    last = int(network.broadcast_address) - 1
    candidate = max((int(address) for address in addresses), default=first - 1) + 1
    candidate = max(first, candidate)
    if candidate > last:
        raise ValueError("No next host address available")
    return str(IPv4Address(candidate))
