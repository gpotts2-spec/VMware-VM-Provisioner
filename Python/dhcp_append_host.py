#!/usr/bin/env python3
"""Append MAC-to-static-IP host reservations (single or JSON batch) to dhcp.conf."""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

HOST_BLOCK_RE = re.compile(
    r"(?ms)^[ \t]*host[ \t]+(?P<name>[A-Za-z0-9_-]+)[ \t]*\{(?P<body>.*?)\}[ \t]*;?"
)
HOST_NAME_RE = re.compile(r"(?m)^\s*host\s+([A-Za-z0-9_-]+)\s*\{")
MAC_LINE_RE = re.compile(r"(?im)^\s*hardware\s+ethernet\s+([^;]+);")
IP_LINE_RE = re.compile(r"(?im)^\s*fixed-address\s+([^;]+);")

ENV_DHCP_CONF_VAR = "DHCP_CONF_FILE"
DEFAULT_CONFIG_PATHS = (
    Path("dhcp_append_host.toml"),
    Path.home() / ".config" / "dhcp_append_host" / "config.toml",
)


@dataclass(frozen=True)
class HostSpec:
    hostname: str
    mac: str
    ip: str


@dataclass(frozen=True)
class ConfigSettings:
    dhcp_conf: Path | None = None
    backup_dir: Path | None = None


@dataclass(frozen=True)
class AuditReport:
    target_file: Path
    exists: bool
    host_count: int
    hosts: list[dict[str, str | None]]
    duplicate_hostnames: list[str]
    duplicate_macs: list[str]
    malformed_macs: list[str]
    batch_conflicts: list[str]


def normalize_mac(mac: str) -> str:
    cleaned = mac.strip().lower().replace("-", ":")
    parts = cleaned.split(":")
    if len(parts) != 6 or not all(re.fullmatch(r"[0-9a-f]{2}", p) for p in parts):
        raise ValueError(f"Invalid MAC address: {mac!r}")
    return ":".join(parts)


def validate_ip(ip: str) -> str:
    return str(ipaddress.ip_address(ip.strip()))


def validate_hostname(hostname: str) -> str:
    cleaned = hostname.strip()
    if not cleaned or not re.fullmatch(r"[A-Za-z0-9_-]+", cleaned):
        raise ValueError(f"Invalid hostname: {hostname!r}")
    return cleaned


def load_config_settings(config_path: Path | None) -> ConfigSettings:
    """Read `dhcp_conf` and optional `backup_dir` from TOML config."""
    candidates = [config_path] if config_path is not None else list(DEFAULT_CONFIG_PATHS)

    for candidate in candidates:
        if not candidate.exists():
            if config_path is not None:
                raise FileNotFoundError(f"Config file not found: {candidate}")
            continue

        with candidate.open("rb") as handle:
            data = tomllib.load(handle)

        raw_conf = data.get("dhcp_conf")
        if raw_conf is None:
            if config_path is not None:
                raise ValueError(f"Config file {candidate} is missing 'dhcp_conf' key")
            continue

        if not isinstance(raw_conf, str) or not raw_conf.strip():
            raise ValueError(f"Invalid 'dhcp_conf' value in {candidate}: {raw_conf!r}")

        raw_backup = data.get("backup_dir")
        backup_dir: Path | None = None
        if raw_backup is not None:
            if not isinstance(raw_backup, str) or not raw_backup.strip():
                raise ValueError(f"Invalid 'backup_dir' value in {candidate}: {raw_backup!r}")
            backup_dir = Path(raw_backup.strip()).expanduser()

        return ConfigSettings(
            dhcp_conf=Path(raw_conf.strip()).expanduser(),
            backup_dir=backup_dir,
        )

    return ConfigSettings()


def resolve_target_file(cli_file: Path | None, config_path: Path | None) -> tuple[Path, Path | None]:
    settings = load_config_settings(config_path)
    if cli_file is not None:
        return cli_file, settings.backup_dir
    if settings.dhcp_conf is not None:
        return settings.dhcp_conf, settings.backup_dir
    env_path = os.environ.get(ENV_DHCP_CONF_VAR, "").strip()
    if env_path:
        return Path(env_path).expanduser(), settings.backup_dir
    raise ValueError(
        "No dhcp.conf path provided. Pass --file, set 'dhcp_conf' in "
        "dhcp_append_host.toml (or --config), or set DHCP_CONF_FILE."
    )


def existing_hosts_and_macs(content: str) -> tuple[set[str], set[str]]:
    names = set(HOST_NAME_RE.findall(content))
    macs: set[str] = set()
    for raw_mac in MAC_LINE_RE.findall(content):
        try:
            macs.add(normalize_mac(raw_mac))
        except ValueError:
            pass
    return names, macs


def inspect_config(path: Path, *, line_numbers: bool = False) -> str:
    """Read and return the full DHCP config file for read-only inspection."""
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    content = path.read_text(encoding="utf-8")
    if not line_numbers:
        return content

    lines = content.splitlines()
    width = len(str(len(lines))) if lines else 1
    suffix = "\n" if content.endswith("\n") else ""
    return "\n".join(f"{idx:>{width}}: {line}" for idx, line in enumerate(lines, start=1)) + suffix


def audit_config(path: Path, batch_specs: list[HostSpec] | None = None) -> AuditReport:
    """Audit an existing DHCP config file in place without modifying anything."""
    if not path.exists():
        return AuditReport(
            target_file=path,
            exists=False,
            host_count=0,
            hosts=[],
            duplicate_hostnames=[],
            duplicate_macs=[],
            malformed_macs=[],
            batch_conflicts=[],
        )

    content = path.read_text(encoding="utf-8")

    name_counts: dict[str, int] = {}
    mac_counts: dict[str, int] = {}
    malformed_macs: list[str] = []
    hosts: list[dict[str, str | None]] = []

    for match in HOST_BLOCK_RE.finditer(content):
        name = match.group("name")
        body = match.group("body")
        name_counts[name] = name_counts.get(name, 0) + 1

        mac_match = MAC_LINE_RE.search(body)
        ip_match = IP_LINE_RE.search(body)

        norm_mac: str | None = None
        if mac_match:
            raw_mac = mac_match.group(1).strip()
            try:
                norm_mac = normalize_mac(raw_mac)
                mac_counts[norm_mac] = mac_counts.get(norm_mac, 0) + 1
            except ValueError:
                malformed_macs.append(raw_mac)

        hosts.append(
            {
                "hostname": name,
                "mac": norm_mac,
                "ip": ip_match.group(1).strip() if ip_match else None,
            }
        )

    duplicate_hostnames = sorted(k for k, v in name_counts.items() if v > 1)
    duplicate_macs = sorted(k for k, v in mac_counts.items() if v > 1)

    seen_names = set(name_counts.keys())
    seen_macs = set(mac_counts.keys())
    batch_conflicts: list[str] = []
    for spec in batch_specs or []:
        if spec.hostname in seen_names:
            batch_conflicts.append(f"hostname conflict: {spec.hostname}")
        if spec.mac in seen_macs:
            batch_conflicts.append(f"MAC conflict: {spec.mac}")

    return AuditReport(
        target_file=path,
        exists=True,
        host_count=len(hosts),
        hosts=hosts,
        duplicate_hostnames=duplicate_hostnames,
        duplicate_macs=duplicate_macs,
        malformed_macs=malformed_macs,
        batch_conflicts=batch_conflicts,
    )


def create_backup(target_file: Path, backup_dir: Path | None = None) -> Path | None:
    """Create a timestamped backup copy of an existing target file."""
    if not target_file.exists():
        return None

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest_dir = backup_dir if backup_dir is not None else target_file.parent
    dest_dir.mkdir(parents=True, exist_ok=True)
    backup_path = dest_dir / f"{target_file.name}.{timestamp}.bak"
    shutil.copy2(target_file, backup_path)
    return backup_path


def format_host_block(spec: HostSpec) -> str:
    return "\n".join(
        [
            f"host {spec.hostname} {{",
            f"  hardware ethernet {spec.mac};",
            f"  fixed-address {spec.ip};",
            f'  option host-name "{spec.hostname}";',
            "};",
        ]
    )


def load_json_specs(json_path: Path) -> list[HostSpec]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    raw_items = data["hosts"] if isinstance(data, dict) and "hosts" in data else data
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("JSON must contain a non-empty list of host objects (or {'hosts': [...]})")

    specs: list[HostSpec] = []
    for i, item in enumerate(raw_items):
        if not isinstance(item, dict):
            raise ValueError(f"JSON item {i} must be an object")
        for req in ("hostname", "ip", "mac"):
            if req not in item or not str(item[req]).strip():
                raise ValueError(f"JSON item {i} missing required field {req!r}")
        try:
            hostname = validate_hostname(str(item["hostname"]))
        except ValueError as exc:
            raise ValueError(f"Invalid hostname at item {i}: {item['hostname']!r}") from exc
        specs.append(
            HostSpec(
                hostname=hostname,
                mac=normalize_mac(str(item["mac"])),
                ip=validate_ip(str(item["ip"])),
            )
        )
    return specs


def build_blocks_to_append(
    path: Path,
    specs: list[HostSpec],
    *,
    skip_duplicates: bool = False,
) -> tuple[str, list[str]]:
    existing_text = path.read_text(encoding="utf-8") if path.exists() else ""
    seen_names, seen_macs = existing_hosts_and_macs(existing_text)

    blocks_to_add: list[str] = []
    for spec in specs:
        if spec.hostname in seen_names:
            if skip_duplicates:
                continue
            raise ValueError(f"Host {spec.hostname!r} already exists in {path} or batch")
        if spec.mac in seen_macs:
            if skip_duplicates:
                continue
            raise ValueError(f"MAC {spec.mac} already exists in {path} or batch")

        seen_names.add(spec.hostname)
        seen_macs.add(spec.mac)
        blocks_to_add.append(format_host_block(spec))

    if not blocks_to_add:
        return existing_text, []

    if not existing_text:
        prefix = ""
    elif existing_text.endswith("\n\n"):
        prefix = ""
    elif existing_text.endswith("\n"):
        prefix = "\n"
    else:
        prefix = "\n\n"

    addition = prefix + "\n\n".join(blocks_to_add) + "\n"
    return addition, blocks_to_add


def append_hosts(
    path: Path,
    specs: list[HostSpec],
    *,
    atomic: bool = True,
    skip_duplicates: bool = False,
    dry_run: bool = False,
    read_only: bool = False,
    backup: bool = True,
    backup_dir: Path | None = None,
) -> tuple[int, Path | None]:
    addition, blocks_to_add = build_blocks_to_append(
        path,
        specs,
        skip_duplicates=skip_duplicates,
    )
    if not blocks_to_add:
        return 0, None

    if read_only or dry_run:
        print(addition.lstrip("\n"), end="")
        return len(blocks_to_add), None

    backup_path = create_backup(path, backup_dir=backup_dir) if backup else None

    path.parent.mkdir(parents=True, exist_ok=True)
    if not atomic:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(addition)
        return len(blocks_to_add), backup_path

    fd, tmp_name = tempfile.mkstemp(prefix=".dhcp_append_", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as out:
            if path.exists():
                with path.open("rb") as src:
                    while chunk := src.read(65536):
                        out.write(chunk)
            out.write(addition.encode("utf-8"))
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise

    return len(blocks_to_add), backup_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Append static host mappings to dhcp.conf")
    parser.add_argument(
        "-f",
        "--file",
        type=Path,
        help="Path to dhcp.conf file (overrides config file and env var)",
    )
    parser.add_argument(
        "-c",
        "--config",
        type=Path,
        help='Path to TOML config file containing dhcp_conf = "..."',
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        help="Directory for timestamped backups (defaults to target file directory)",
    )
    parser.add_argument(
        "--read-only",
        action="store_true",
        help="Audit or preview in place without modifying files or creating backups",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser(
        "inspect",
        help="Print the entire DHCP config file in read-only mode for inspection",
    )
    p_inspect.add_argument(
        "-n",
        "--line-numbers",
        action="store_true",
        help="Prefix each line with its 1-based line number",
    )

    p_audit = sub.add_parser("audit", help="Audit an existing DHCP config file in place")
    p_audit.add_argument("--json", type=Path, help="Optional JSON batch file to check for conflicts")
    p_audit.add_argument("--format-json", action="store_true", help="Print audit report as JSON")

    p_add = sub.add_parser("add", help="Append a single host entry")
    p_add.add_argument("hostname", help="DHCP host declaration name and option host-name")
    p_add.add_argument("--mac", required=True, help="MAC address")
    p_add.add_argument("--ip", required=True, help="Static IPv4/IPv6 address")

    p_imp = sub.add_parser("import-json", help="Append hosts from a JSON file")
    p_imp.add_argument("json_file", type=Path, help="Path to JSON input file")
    p_imp.add_argument(
        "--skip-duplicates",
        action="store_true",
        help="Skip entries whose hostname or MAC already exists",
    )

    for p in (p_add, p_imp):
        p.add_argument(
            "--direct-append",
            action="store_true",
            help="Append directly with O_APPEND instead of copy-and-replace",
        )
        p.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate and print host stanzas to be appended without modifying the file",
        )
        p.add_argument(
            "--no-backup",
            action="store_true",
            help="Skip creating a timestamped backup before appending",
        )

    args = parser.parse_args(argv)

    try:
        target_file, cfg_backup_dir = resolve_target_file(args.file, args.config)
        effective_backup_dir = args.backup_dir or cfg_backup_dir

        if args.command == "inspect":
            text = inspect_config(target_file, line_numbers=args.line_numbers)
            sys.stdout.write(text)
            if text and not text.endswith("\n"):
                sys.stdout.write("\n")
            return 0

        if args.command == "audit":
            batch_specs = load_json_specs(args.json) if args.json else None
            report = audit_config(target_file, batch_specs=batch_specs)
            if args.format_json:
                print(
                    json.dumps(
                        {
                            "target_file": str(report.target_file),
                            "exists": report.exists,
                            "host_count": report.host_count,
                            "hosts": report.hosts,
                            "duplicate_hostnames": report.duplicate_hostnames,
                            "duplicate_macs": report.duplicate_macs,
                            "malformed_macs": report.malformed_macs,
                            "batch_conflicts": report.batch_conflicts,
                        },
                        indent=2,
                    )
                )
            else:
                print(f"File: {report.target_file} (exists={report.exists})")
                print(f"Hosts: {report.host_count}")
                if report.duplicate_hostnames:
                    print(f"Duplicate hostnames: {', '.join(report.duplicate_hostnames)}")
                if report.duplicate_macs:
                    print(f"Duplicate MACs: {', '.join(report.duplicate_macs)}")
                if report.malformed_macs:
                    print(f"Malformed MACs: {', '.join(report.malformed_macs)}")
                if report.batch_conflicts:
                    print(f"Batch conflicts: {', '.join(report.batch_conflicts)}")
            has_issues = bool(
                report.duplicate_hostnames or report.duplicate_macs or report.malformed_macs
            )
            return 1 if has_issues else 0

        if args.command == "add":
            specs = [
                HostSpec(
                    hostname=validate_hostname(args.hostname),
                    mac=normalize_mac(args.mac),
                    ip=validate_ip(args.ip),
                )
            ]
            skip_dups = False
            no_backup = args.no_backup
        else:
            specs = load_json_specs(args.json_file)
            skip_dups = args.skip_duplicates
            no_backup = args.no_backup

        preview_only = args.dry_run or args.read_only
        added, backup_path = append_hosts(
            target_file,
            specs,
            atomic=not args.direct_append,
            skip_duplicates=skip_dups,
            dry_run=args.dry_run,
            read_only=args.read_only,
            backup=not no_backup,
            backup_dir=effective_backup_dir,
        )
        summary_stream = sys.stderr if preview_only else sys.stdout
        prefix = "Would append" if preview_only else "Appended"
        backup_note = f" (backup: {backup_path})" if backup_path else ""
        print(
            f"{prefix} {added} host entry(s) to {target_file}{backup_note}.",
            file=summary_stream,
        )
    except (ValueError, KeyError, json.JSONDecodeError, tomllib.TOMLDecodeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())