import io
import json
import os
import tempfile
import tomllib
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import dhcp_append_host as mod


class TestDhcpAppendHost(unittest.TestCase):
    def test_normalize_mac_and_validation(self) -> None:
        self.assertEqual(mod.normalize_mac("00-0C-29-12-34-56"), "00:0c:29:12:34:56")
        self.assertEqual(mod.validate_ip("192.168.221.10"), "192.168.221.10")
        with self.assertRaises(ValueError):
            mod.normalize_mac("not-a-mac")
        with self.assertRaises(ValueError):
            mod.validate_ip("999.999.1.1")
        with self.assertRaises(ValueError):
            mod.validate_hostname("bad host!")

    def test_load_json_specs_matches_requested_schema(self) -> None:
        payload = [
            {"hostname": "ubuntu01", "ip": "192.168.221.10", "mac": "00:0c:29:12:34:56"},
            {"hostname": "ubuntu02", "ip": "192.168.221.11", "mac": "00:0c:29:12:34:57"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "hosts.json"
            json_path.write_text(json.dumps(payload), encoding="utf-8")

            specs = mod.load_json_specs(json_path)
            self.assertEqual(len(specs), 2)
            self.assertEqual(specs[0].hostname, "ubuntu01")
            self.assertEqual(specs[0].ip, "192.168.221.10")
            self.assertEqual(specs[0].mac, "00:0c:29:12:34:56")

    def test_load_json_specs_malformed_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "bad.json"
            json_path.write_text('[{"hostname": "ubuntu01", "ip": "192.168.221.10"', encoding="utf-8")

            with self.assertRaises(json.JSONDecodeError):
                mod.load_json_specs(json_path)

            stderr_buf = io.StringIO()
            conf_path = Path(tmp) / "dhcp.conf"
            with redirect_stderr(stderr_buf):
                rc = mod.main(["--file", str(conf_path), "import-json", str(json_path)])
            self.assertEqual(rc, 1)
            self.assertIn("Error:", stderr_buf.getvalue())

    def test_load_json_specs_missing_required_keys(self) -> None:
        cases = [
            [{"ip": "192.168.221.10", "mac": "00:0c:29:12:34:56"}],
            [{"hostname": "ubuntu01", "mac": "00:0c:29:12:34:56"}],
            [{"hostname": "ubuntu01", "ip": "192.168.221.10"}],
            [{"hostname": "ubuntu01", "ip": "", "mac": "00:0c:29:12:34:56"}],
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for idx, payload in enumerate(cases):
                json_path = Path(tmp) / f"missing_{idx}.json"
                json_path.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(ValueError):
                    mod.load_json_specs(json_path)

    def test_config_file_takes_precedence_over_env_var(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            config_conf = tmp_path / "from_config.conf"
            env_conf = tmp_path / "from_env.conf"
            cli_conf = tmp_path / "from_cli.conf"
            config_path = tmp_path / "dhcp_append_host.toml"
            config_path.write_text(f'dhcp_conf = "{config_conf.as_posix()}"\n', encoding="utf-8")

            with patch.dict(os.environ, {"DHCP_CONF_FILE": str(env_conf)}, clear=False):
                resolved, _ = mod.resolve_target_file(cli_file=None, config_path=config_path)
                self.assertEqual(resolved, config_conf)

                resolved_cli, _ = mod.resolve_target_file(
                    cli_file=cli_conf, config_path=config_path
                )
                self.assertEqual(resolved_cli, cli_conf)

    def test_default_config_file_takes_precedence_over_env_var(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            default_conf = tmp_path / "default_dhcp.conf"
            env_conf = tmp_path / "env_dhcp.conf"
            default_toml = tmp_path / "dhcp_append_host.toml"
            missing_home_toml = tmp_path / "no_such_home_config.toml"
            default_toml.write_text(f'dhcp_conf = "{default_conf.as_posix()}"\n', encoding="utf-8")

            with (
                patch.object(mod, "DEFAULT_CONFIG_PATHS", (default_toml, missing_home_toml)),
                patch.dict(os.environ, {"DHCP_CONF_FILE": str(env_conf)}, clear=False),
            ):
                resolved, _ = mod.resolve_target_file(cli_file=None, config_path=None)
                self.assertEqual(resolved, default_conf)

    def test_fallback_to_env_var_when_no_config_file_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env_conf = tmp_path / "env_dhcp.conf"
            missing_local = tmp_path / "missing_local.toml"
            missing_user = tmp_path / "missing_user.toml"

            with (
                patch.object(mod, "DEFAULT_CONFIG_PATHS", (missing_local, missing_user)),
                patch.dict(os.environ, {"DHCP_CONF_FILE": str(env_conf)}, clear=False),
            ):
                resolved, _ = mod.resolve_target_file(cli_file=None, config_path=None)
                self.assertEqual(resolved, Path(str(env_conf)).expanduser())

    def test_resolve_target_file_raises_when_missing_config_and_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            missing_local = tmp_path / "missing_local.toml"
            missing_user = tmp_path / "missing_user.toml"

            with patch.object(mod, "DEFAULT_CONFIG_PATHS", (missing_local, missing_user)):
                env_without_var = {k: v for k, v in os.environ.items() if k != "DHCP_CONF_FILE"}
                with patch.dict(os.environ, env_without_var, clear=True):
                    with self.assertRaises(ValueError):
                        mod.resolve_target_file(cli_file=None, config_path=None)

                for blank in ("", "   ", "\t\n"):
                    with patch.dict(os.environ, {"DHCP_CONF_FILE": blank}, clear=False):
                        with self.assertRaises(ValueError):
                            mod.resolve_target_file(cli_file=None, config_path=None)

    def test_malformed_toml_config_returns_exit_code_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            bad_toml = tmp_path / "bad.toml"
            conf_path = tmp_path / "vmnetdhcp.conf"
            bad_toml.write_text('dhcp_conf = "C:/ProgramData/VMware/vmnetdhcp.conf\n', encoding="utf-8")
            conf_path.write_text('option domain-name "lab.local";\n', encoding="utf-8")

            with self.assertRaises(tomllib.TOMLDecodeError):
                mod.load_config_settings(bad_toml)

            stderr_buf = io.StringIO()
            with redirect_stderr(stderr_buf):
                rc = mod.main(["--config", str(bad_toml), "inspect"])

            self.assertEqual(rc, 1)
            self.assertIn("Error:", stderr_buf.getvalue())

    def test_inspect_without_and_with_line_numbers(self) -> None:
        sample = "# VMware DHCP\nsubnet 192.168.221.0 netmask 255.255.255.0 {\n}\n"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            conf_path = tmp_path / "vmnetdhcp.conf"
            conf_path.write_text(sample, encoding="utf-8")

            raw = mod.inspect_config(conf_path, line_numbers=False)
            self.assertEqual(raw, sample)

            numbered = mod.inspect_config(conf_path, line_numbers=True)
            self.assertEqual(
                numbered,
                "1: # VMware DHCP\n"
                "2: subnet 192.168.221.0 netmask 255.255.255.0 {\n"
                "3: }\n",
            )

            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = mod.main(["--file", str(conf_path), "inspect", "--line-numbers"])
            self.assertEqual(rc, 0)
            self.assertEqual(stdout_buf.getvalue(), numbered)
            self.assertEqual(list(tmp_path.glob("*.bak")), [])

    def test_inspect_missing_file_raises_and_returns_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing_path = Path(tmp) / "missing_dhcp.conf"

            with self.assertRaises(FileNotFoundError):
                mod.inspect_config(missing_path)

            stderr_buf = io.StringIO()
            with redirect_stderr(stderr_buf):
                rc = mod.main(["--file", str(missing_path), "inspect"])
            self.assertEqual(rc, 1)
            self.assertIn("Error:", stderr_buf.getvalue())

    def test_audit_detects_duplicates_and_batch_conflicts(self) -> None:
        conf_text = """
host ubuntu01 {
  hardware ethernet 00:0c:29:12:34:56;
  fixed-address 192.168.221.10;
  option host-name "ubuntu01";
};

host ubuntu01 {
  hardware ethernet 00:0c:29:12:34:57;
  fixed-address 192.168.221.11;
  option host-name "ubuntu01";
};

host ubuntu02 {
  hardware ethernet 00:0c:29:12:34:56;
  fixed-address 192.168.221.12;
  option host-name "ubuntu02";
};
"""
        batch_payload = [
            {"hostname": "ubuntu01", "ip": "192.168.221.20", "mac": "00:0c:29:12:34:99"},
            {"hostname": "ubuntu03", "ip": "192.168.221.21", "mac": "00:0c:29:12:34:56"},
            {"hostname": "ubuntu04", "ip": "192.168.221.22", "mac": "00:0c:29:12:34:58"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            conf_path = tmp_path / "vmnetdhcp.conf"
            json_path = tmp_path / "batch.json"
            conf_path.write_text(conf_text, encoding="utf-8")
            json_path.write_text(json.dumps(batch_payload), encoding="utf-8")

            batch_specs = mod.load_json_specs(json_path)
            report = mod.audit_config(conf_path, batch_specs=batch_specs)

            self.assertTrue(report.exists)
            self.assertEqual(report.host_count, 3)
            self.assertEqual(report.duplicate_hostnames, ["ubuntu01"])
            self.assertEqual(report.duplicate_macs, ["00:0c:29:12:34:56"])
            self.assertEqual(
                report.batch_conflicts,
                [
                    "hostname conflict: ubuntu01",
                    "MAC conflict: 00:0c:29:12:34:56",
                ],
            )

            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = mod.main(
                    [
                        "--file",
                        str(conf_path),
                        "--read-only",
                        "audit",
                        "--json",
                        str(json_path),
                        "--format-json",
                    ]
                )
            self.assertEqual(rc, 1)
            self.assertEqual(list(tmp_path.glob("*.bak")), [])

            parsed = json.loads(stdout_buf.getvalue())
            self.assertEqual(parsed["duplicate_hostnames"], ["ubuntu01"])
            self.assertEqual(parsed["duplicate_macs"], ["00:0c:29:12:34:56"])
            self.assertEqual(
                parsed["batch_conflicts"],
                [
                    "hostname conflict: ubuntu01",
                    "MAC conflict: 00:0c:29:12:34:56",
                ],
            )

    def test_audit_records_malformed_mac_and_returns_nonzero(self) -> None:
        conf_text = """
host ubuntu01 {
  hardware ethernet 00:0c:29:zz:34:56;
  fixed-address 192.168.221.10;
  option host-name "ubuntu01";
};

host ubuntu02 {
  hardware ethernet 00:0c:29:12:34:57;
  fixed-address 192.168.221.11;
  option host-name "ubuntu02";
};
"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            conf_path = tmp_path / "vmnetdhcp.conf"
            conf_path.write_text(conf_text, encoding="utf-8")

            report = mod.audit_config(conf_path)
            self.assertTrue(report.exists)
            self.assertEqual(report.host_count, 2)
            self.assertEqual(report.malformed_macs, ["00:0c:29:zz:34:56"])
            self.assertEqual(report.hosts[0]["mac"], None)
            self.assertEqual(report.hosts[1]["mac"], "00:0c:29:12:34:57")

            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = mod.main(["--file", str(conf_path), "--read-only", "audit"])

            self.assertNotEqual(rc, 0)
            self.assertIn("Malformed MACs: 00:0c:29:zz:34:56", stdout_buf.getvalue())
            self.assertEqual(list(tmp_path.glob("*.bak")), [])

    def test_backup_dir_writes_timestamped_backup_outside_target_dir(self) -> None:
        original = 'option domain-name "lab.local";\n'
        payload = [
            {"hostname": "ubuntu01", "ip": "192.168.221.10", "mac": "00:0c:29:12:34:56"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target_dir = tmp_path / "etc_dhcp"
            backup_dir = tmp_path / "backups" / "nested"
            target_dir.mkdir()

            conf_path = target_dir / "vmnetdhcp.conf"
            json_path = tmp_path / "hosts.json"
            conf_path.write_text(original, encoding="utf-8")
            json_path.write_text(json.dumps(payload), encoding="utf-8")

            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = mod.main(
                    [
                        "--file",
                        str(conf_path),
                        "--backup-dir",
                        str(backup_dir),
                        "import-json",
                        str(json_path),
                    ]
                )

            self.assertEqual(rc, 0)
            self.assertEqual(list(target_dir.glob("*.bak")), [])

            backups = list(backup_dir.glob("vmnetdhcp.conf.*.bak"))
            self.assertEqual(len(backups), 1)
            self.assertRegex(
                backups[0].name,
                r"^vmnetdhcp\.conf\.\d{8}T\d{6}Z\.bak$",
            )
            self.assertEqual(backups[0].read_text(encoding="utf-8"), original)

    def test_backup_dir_created_automatically_during_append(self) -> None:
        original = 'option domain-name "lab.local";\n'
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target_dir = tmp_path / "vmware_dhcp"
            nested_backup_dir = tmp_path / "does_not_exist" / "yet" / "backups"
            target_dir.mkdir()

            conf_path = target_dir / "vmnetdhcp.conf"
            conf_path.write_text(original, encoding="utf-8")
            self.assertFalse(nested_backup_dir.exists())

            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = mod.main(
                    [
                        "--file",
                        str(conf_path),
                        "--backup-dir",
                        str(nested_backup_dir),
                        "add",
                        "ubuntu06",
                        "--mac",
                        "00:0c:29:12:34:5b",
                        "--ip",
                        "192.168.221.16",
                    ]
                )

            self.assertEqual(rc, 0)
            self.assertTrue(nested_backup_dir.is_dir())
            self.assertEqual(list(target_dir.glob("*.bak")), [])

            backups = list(nested_backup_dir.glob("vmnetdhcp.conf.*.bak"))
            self.assertEqual(len(backups), 1)
            self.assertRegex(
                backups[0].name,
                r"^vmnetdhcp\.conf\.\d{8}T\d{6}Z\.bak$",
            )
            self.assertEqual(backups[0].read_text(encoding="utf-8"), original)
            self.assertIn("host ubuntu06 {", conf_path.read_text(encoding="utf-8"))

    def test_read_only_does_not_create_backup_dir(self) -> None:
        original = 'option domain-name "lab.local";\n'
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target_dir = tmp_path / "vmware_dhcp"
            missing_backup_dir = tmp_path / "missing_backups" / "nested"
            target_dir.mkdir()

            conf_path = target_dir / "vmnetdhcp.conf"
            conf_path.write_text(original, encoding="utf-8")
            self.assertFalse(missing_backup_dir.exists())

            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
                rc = mod.main(
                    [
                        "--file",
                        str(conf_path),
                        "--backup-dir",
                        str(missing_backup_dir),
                        "--read-only",
                        "add",
                        "ubuntu07",
                        "--mac",
                        "00:0c:29:12:34:5c",
                        "--ip",
                        "192.168.221.17",
                    ]
                )

            self.assertEqual(rc, 0)
            self.assertFalse(missing_backup_dir.exists())
            self.assertEqual(list(target_dir.glob("*.bak")), [])
            self.assertEqual(conf_path.read_text(encoding="utf-8"), original)
            self.assertIn("host ubuntu07 {", stdout_buf.getvalue())
            self.assertIn("Would append 1 host entry(s)", stderr_buf.getvalue())

    def test_toml_backup_dir_used_when_cli_backup_dir_omitted(self) -> None:
        original = 'option domain-name "lab.local";\n'
        payload = [
            {"hostname": "ubuntu01", "ip": "192.168.221.10", "mac": "00:0c:29:12:34:56"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target_dir = tmp_path / "vmware_dhcp"
            toml_backup_dir = tmp_path / "toml_backups"
            target_dir.mkdir()

            conf_path = target_dir / "vmnetdhcp.conf"
            json_path = tmp_path / "hosts.json"
            config_path = tmp_path / "dhcp_append_host.toml"

            conf_path.write_text(original, encoding="utf-8")
            json_path.write_text(json.dumps(payload), encoding="utf-8")
            config_path.write_text(
                f'dhcp_conf = "{conf_path.as_posix()}"\n'
                f'backup_dir = "{toml_backup_dir.as_posix()}"\n',
                encoding="utf-8",
            )

            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = mod.main(
                    [
                        "--config",
                        str(config_path),
                        "import-json",
                        str(json_path),
                    ]
                )

            self.assertEqual(rc, 0)
            self.assertEqual(list(target_dir.glob("*.bak")), [])

            backups = list(toml_backup_dir.glob("vmnetdhcp.conf.*.bak"))
            self.assertEqual(len(backups), 1)
            self.assertRegex(
                backups[0].name,
                r"^vmnetdhcp\.conf\.\d{8}T\d{6}Z\.bak$",
            )
            self.assertEqual(backups[0].read_text(encoding="utf-8"), original)

    def test_cli_backup_dir_overrides_toml_backup_dir(self) -> None:
        original = 'option domain-name "lab.local";\n'
        payload = [
            {"hostname": "ubuntu01", "ip": "192.168.221.10", "mac": "00:0c:29:12:34:56"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target_dir = tmp_path / "vmware_dhcp"
            toml_backup_dir = tmp_path / "toml_backups"
            cli_backup_dir = tmp_path / "cli_backups"
            target_dir.mkdir()

            conf_path = target_dir / "vmnetdhcp.conf"
            json_path = tmp_path / "hosts.json"
            config_path = tmp_path / "dhcp_append_host.toml"

            conf_path.write_text(original, encoding="utf-8")
            json_path.write_text(json.dumps(payload), encoding="utf-8")
            config_path.write_text(
                f'dhcp_conf = "{conf_path.as_posix()}"\n'
                f'backup_dir = "{toml_backup_dir.as_posix()}"\n',
                encoding="utf-8",
            )

            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = mod.main(
                    [
                        "--config",
                        str(config_path),
                        "--backup-dir",
                        str(cli_backup_dir),
                        "import-json",
                        str(json_path),
                    ]
                )

            self.assertEqual(rc, 0)
            self.assertEqual(list(target_dir.glob("*.bak")), [])
            self.assertEqual(list(toml_backup_dir.glob("*.bak")), [])

            backups = list(cli_backup_dir.glob("vmnetdhcp.conf.*.bak"))
            self.assertEqual(len(backups), 1)
            self.assertRegex(
                backups[0].name,
                r"^vmnetdhcp\.conf\.\d{8}T\d{6}Z\.bak$",
            )
            self.assertEqual(backups[0].read_text(encoding="utf-8"), original)

    def test_multiple_timestamped_backups_coexist_without_overwriting(self) -> None:
        initial = 'option domain-name "lab.local";\n'
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            conf_path = tmp_path / "vmnetdhcp.conf"
            backup_dir = tmp_path / "backups"
            conf_path.write_text(initial, encoding="utf-8")

            t1 = datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc)
            t2 = datetime(2026, 12, 30, 12, 0, 1, tzinfo=timezone.utc)

            class _FakeDatetime:
                _times = iter([t1, t2])

                @classmethod
                def now(cls, tz=None):
                    return next(cls._times)

            with patch.object(mod, "datetime", _FakeDatetime):
                added_1, backup_1 = mod.append_hosts(
                    conf_path,
                    [mod.HostSpec("ubuntu01", "00:0c:29:12:34:56", "192.168.221.10")],
                    backup_dir=backup_dir,
                )
                after_first_append = conf_path.read_text(encoding="utf-8")

                added_2, backup_2 = mod.append_hosts(
                    conf_path,
                    [mod.HostSpec("ubuntu02", "00:0c:29:12:34:57", "192.168.221.11")],
                    backup_dir=backup_dir,
                )

            self.assertEqual(added_1, 1)
            self.assertEqual(added_2, 1)
            self.assertIsNotNone(backup_1)
            self.assertIsNotNone(backup_2)
            assert backup_1 is not None and backup_2 is not None
            self.assertNotEqual(backup_1, backup_2)

            backups = sorted(backup_dir.glob("vmnetdhcp.conf.*.bak"))
            self.assertEqual(backups, sorted([backup_1, backup_2]))
            self.assertEqual(backup_1.read_text(encoding="utf-8"), initial)
            self.assertEqual(backup_2.read_text(encoding="utf-8"), after_first_append)
            self.assertIn("host ubuntu01 {", conf_path.read_text(encoding="utf-8"))
            self.assertIn("host ubuntu02 {", conf_path.read_text(encoding="utf-8"))

    def test_no_backup_appends_without_creating_backup_file(self) -> None:
        original = 'option domain-name "lab.local";\n'
        payload = [
            {"hostname": "ubuntu01", "ip": "192.168.221.10", "mac": "00:0c:29:12:34:56"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            conf_path = tmp_path / "vmnetdhcp.conf"
            json_path = tmp_path / "hosts.json"
            conf_path.write_text(original, encoding="utf-8")
            json_path.write_text(json.dumps(payload), encoding="utf-8")

            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = mod.main(
                    [
                        "--file",
                        str(conf_path),
                        "import-json",
                        str(json_path),
                        "--no-backup",
                    ]
                )

            self.assertEqual(rc, 0)
            self.assertEqual(list(tmp_path.glob("*.bak")), [])
            updated = conf_path.read_text(encoding="utf-8")
            self.assertTrue(updated.startswith(original))
            self.assertIn("host ubuntu01 {", updated)
            self.assertIn("Appended 1 host entry(s)", stdout_buf.getvalue())
            self.assertNotIn("(backup:", stdout_buf.getvalue())

    def test_add_no_backup_skips_backup_creation(self) -> None:
        original = 'option domain-name "lab.local";\n'
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            conf_path = tmp_path / "vmnetdhcp.conf"
            conf_path.write_text(original, encoding="utf-8")

            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = mod.main(
                    [
                        "--file",
                        str(conf_path),
                        "add",
                        "ubuntu05",
                        "--mac",
                        "00:0c:29:12:34:5a",
                        "--ip",
                        "192.168.221.15",
                        "--no-backup",
                    ]
                )

            self.assertEqual(rc, 0)
            self.assertEqual(list(tmp_path.glob("*.bak")), [])
            updated = conf_path.read_text(encoding="utf-8")
            self.assertTrue(updated.startswith(original))
            self.assertIn("host ubuntu05 {", updated)
            self.assertIn("hardware ethernet 00:0c:29:12:34:5a;", updated)
            self.assertIn("fixed-address 192.168.221.15;", updated)
            self.assertIn("Appended 1 host entry(s)", stdout_buf.getvalue())
            self.assertNotIn("(backup:", stdout_buf.getvalue())

    def test_append_preserves_existing_content_and_blocks_duplicates(self) -> None:
        original = "# Existing header\nsubnet 192.168.221.0 netmask 255.255.255.0 {\n}\n"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            conf_path = tmp_path / "dhcp.conf"
            conf_path.write_text(original, encoding="utf-8")

            specs = [
                mod.HostSpec(hostname="ubuntu01", ip="192.168.221.10", mac="00:0c:29:12:34:56"),
            ]
            added, backup_path = mod.append_hosts(conf_path, specs)
            self.assertEqual(added, 1)
            self.assertIsNotNone(backup_path)
            assert backup_path is not None
            self.assertTrue(backup_path.exists())
            self.assertEqual(backup_path.read_text(encoding="utf-8"), original)

            updated = conf_path.read_text(encoding="utf-8")
            self.assertTrue(updated.startswith(original))
            self.assertIn("host ubuntu01 {", updated)
            self.assertIn('option host-name "ubuntu01";', updated)

            with self.assertRaises(ValueError):
                mod.append_hosts(conf_path, specs)

            skipped, skip_backup = mod.append_hosts(conf_path, specs, skip_duplicates=True)
            self.assertEqual(skipped, 0)
            self.assertIsNone(skip_backup)

    def test_direct_append_preserves_inode_and_appends_host(self) -> None:
        original = 'option domain-name "lab.local";\n'
        payload = [
            {"hostname": "ubuntu01", "ip": "192.168.221.10", "mac": "00:0c:29:12:34:56"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            conf_path = Path(tmp) / "dhcp.conf"
            json_path = Path(tmp) / "hosts.json"
            conf_path.write_text(original, encoding="utf-8")
            json_path.write_text(json.dumps(payload), encoding="utf-8")

            inode_before = conf_path.stat().st_ino

            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = mod.main(
                    ["--file", str(conf_path), "import-json", str(json_path), "--direct-append"]
                )

            self.assertEqual(rc, 0)
            self.assertEqual(conf_path.stat().st_ino, inode_before)
            updated = conf_path.read_text(encoding="utf-8")
            self.assertTrue(updated.startswith(original))
            self.assertIn("host ubuntu01 {", updated)
            self.assertIn("Appended 1 host entry(s)", stdout_buf.getvalue())

    def test_cli_import_json_dry_run_uses_config_over_env_and_does_not_modify_file(self) -> None:
        original = 'option domain-name "lab.local";\n'
        payload = [
            {"hostname": "ubuntu01", "ip": "192.168.221.10", "mac": "00:0c:29:12:34:56"},
            {"hostname": "ubuntu02", "ip": "192.168.221.11", "mac": "00:0c:29:12:34:57"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            conf_path = tmp_path / "dhcp.conf"
            env_conf_path = tmp_path / "unused_env_dhcp.conf"
            json_path = tmp_path / "hosts.json"
            config_path = tmp_path / "dhcp_append_host.toml"

            conf_path.write_text(original, encoding="utf-8")
            env_conf_path.write_text("should not be used\n", encoding="utf-8")
            json_path.write_text(json.dumps(payload), encoding="utf-8")
            config_path.write_text(f'dhcp_conf = "{conf_path.as_posix()}"\n', encoding="utf-8")

            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            with (
                patch.dict(os.environ, {"DHCP_CONF_FILE": str(env_conf_path)}, clear=False),
                redirect_stdout(stdout_buf),
                redirect_stderr(stderr_buf),
            ):
                rc = mod.main(
                    ["--config", str(config_path), "import-json", str(json_path), "--dry-run"]
                )

            self.assertEqual(rc, 0)
            self.assertEqual(conf_path.read_text(encoding="utf-8"), original)
            self.assertEqual(env_conf_path.read_text(encoding="utf-8"), "should not be used\n")
            self.assertIn("host ubuntu01 {", stdout_buf.getvalue())
            self.assertIn("host ubuntu02 {", stdout_buf.getvalue())
            self.assertIn("Would append 2 host entry(s)", stderr_buf.getvalue())


if __name__ == "__main__":
    unittest.main()