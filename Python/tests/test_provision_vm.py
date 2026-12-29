import io
import json
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import provision_vm


class ProvisionVMTests(unittest.TestCase):
    def test_read_vm_mac(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.vmx"
            for contents, expected in (
                ('ethernet0.generatedAddress = "00:0c:29:12:34:56"\n', "00:0c:29:12:34:56"),
                ('ethernet0.address = "00:50:56:12:34:56"\n', "00:50:56:12:34:56"),
                ('ethernet0.generatedAddress = "invalid"\n', None),
                ('displayName = "sample"\n', None),
            ):
                with self.subTest(contents=contents):
                    path.write_text(contents, encoding="utf-8")
                    self.assertEqual(provision_vm.read_vm_mac(path), expected)

    def test_default_vm_name_for_ubuntu_server_iso(self) -> None:
        self.assertEqual(
            provision_vm.default_vm_name(Path("ubuntu-24.04.5-live-server-amd64.iso")),
            "Ubuntu-24.04.5-Server",
        )

    def test_safe_vm_name_removes_windows_invalid_characters(self) -> None:
        self.assertEqual(provision_vm.safe_vm_name("Ubuntu: test?"), "Ubuntu-test")

    def test_iso_picker_uses_default_when_enter_is_pressed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            iso_directory = Path(temporary_directory)
            default_iso = "ubuntu-24.04.5-live-server-amd64.iso"
            default_path = iso_directory / default_iso
            (iso_directory / "other.iso").touch()
            default_path.touch()
            output = io.StringIO()

            selected = provision_vm.select_iso(iso_directory, default_iso, io.StringIO("\n"), output)

            self.assertEqual(selected, default_path)
            self.assertIn(f"{default_iso} (default)", output.getvalue())

    def test_load_config_reads_the_shared_field_names(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "config.json"
            path.write_text(
                json.dumps(
                    {
                        "isoDirectory": "D:/ISO images",
                        "vmDirectory": "D:/VMimages",
                        "defaultISO": "ubuntu.iso",
                        "workstationDirectory": "C:/VMware",
                    }
                ),
                encoding="utf-8",
            )

            config = provision_vm.load_config(path)

            self.assertEqual(config.iso_directory, Path("D:/ISO images"))
            self.assertEqual(config.vm_directory, Path("D:/VMimages"))
            self.assertEqual(config.default_iso, "ubuntu.iso")
            self.assertEqual(config.workstation_directory, Path("C:/VMware"))

    def test_memory_prompt_defaults_to_six_gb_and_converts_to_mb(self) -> None:
        memory_gb = provision_vm.prompt_positive_integer(
            "Memory in GB", io.StringIO("\n"), io.StringIO(), default=6
        )

        self.assertEqual(memory_gb, 6)
        self.assertEqual(provision_vm.memory_gb_to_mb(memory_gb), 6144)

    def test_disk_prompt_defaults_to_twenty_gb(self) -> None:
        disk_gb = provision_vm.prompt_positive_integer(
            "Virtual disk size in GB", io.StringIO("\n"), io.StringIO(), default=20
        )

        self.assertEqual(disk_gb, 20)

    def test_vmx_has_requested_memory_disk_and_iso(self) -> None:
        config = provision_vm.build_vmx(
            "Ubuntu-24.04.5-Server",
            6144,
            "Ubuntu-24.04.5-Server.vmdk",
            Path("D:/ISO images/ubuntu-24.04.5-live-server-amd64.iso"),
        )

        self.assertIn('memsize = "6144"', config)
        self.assertIn('bios.bootOrder = "cdrom,hdd"', config)
        self.assertIn('scsi0:0.fileName = "Ubuntu-24.04.5-Server.vmdk"', config)
        self.assertIn('sata0:1.deviceType = "cdrom-image"', config)
        self.assertIn("ubuntu-24.04.5-live-server-amd64.iso", config)


if __name__ == "__main__":
    unittest.main()
