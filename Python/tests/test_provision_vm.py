import io
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import provision_vm


class ProvisionVMTests(unittest.TestCase):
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
            default_path = iso_directory / provision_vm.DEFAULT_ISO
            (iso_directory / "other.iso").touch()
            default_path.touch()
            output = io.StringIO()

            selected = provision_vm.select_iso(iso_directory, io.StringIO("\n"), output)

            self.assertEqual(selected, default_path)
            self.assertIn(f"{provision_vm.DEFAULT_ISO} (default)", output.getvalue())

    def test_vmx_has_requested_memory_disk_and_iso(self) -> None:
        config = provision_vm.build_vmx(
            "Ubuntu-24.04.5-Server",
            4096,
            "Ubuntu-24.04.5-Server.vmdk",
            Path("D:/ISO images/ubuntu-24.04.5-live-server-amd64.iso"),
        )

        self.assertIn('memsize = "4096"', config)
        self.assertIn('bios.bootOrder = "cdrom,hdd"', config)
        self.assertIn('scsi0:0.fileName = "Ubuntu-24.04.5-Server.vmdk"', config)
        self.assertIn('sata0:1.deviceType = "cdrom-image"', config)
        self.assertIn("ubuntu-24.04.5-live-server-amd64.iso", config)


if __name__ == "__main__":
    unittest.main()
