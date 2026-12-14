"""Synthetic regression tests for the BLE image parser. No hardware required."""

import itertools
import sys
import unittest
from unittest.mock import Mock, patch

with patch.dict(sys.modules, {"dbus": Mock()}):
    import broker


class ReaderDiscovery(unittest.TestCase):
    @staticmethod
    def reader(path, address):
        return {
            path: {"org.bluez.Device1": {
                "Address": address, "Connected": True, "Paired": True,
                "Bonded": True, "ServicesResolved": True,
            }},
            path + "/svc": {"org.bluez.GattService1": {
                "Device": path, "UUID": broker.SERVICE_UUID,
            }},
            path + "/control": {"org.bluez.GattCharacteristic1": {
                "Service": path + "/svc", "UUID": broker.CONTROL_UUID,
            }},
            path + "/image": {"org.bluez.GattCharacteristic1": {
                "Service": path + "/svc", "UUID": broker.IMAGE_UUID,
            }},
        }

    def setUp(self):
        self.address = "AA:BB:CC:DD:EE:FF"
        self.objects = self.reader("/one", self.address)

    def test_selects_reader_with_both_characteristics(self):
        self.assertEqual(broker.select_reader(self.objects),
                         (self.address, "/one/control", "/one/image"))
        del self.objects["/one/image"]
        with self.assertRaisesRegex(RuntimeError, "characteristic"):
            broker.select_reader(self.objects)

    def test_requires_active_bond_and_services(self):
        for flag in ("Connected", "Paired", "Bonded", "ServicesResolved"):
            with self.subTest(flag=flag):
                props = self.objects["/one"]["org.bluez.Device1"]
                with patch.dict(props, {flag: False}), self.assertRaises(RuntimeError):
                    broker.select_reader(self.objects)

    def test_ignores_other_services(self):
        self.objects["/one/svc"]["org.bluez.GattService1"]["UUID"] = "unrelated"
        with self.assertRaisesRegex(RuntimeError, "Microsoft fingerprint service"):
            broker.select_reader(self.objects)

    def test_ambiguous_devices_need_an_address(self):
        self.objects.update(self.reader("/two", "11:22:33:44:55:66"))
        with self.assertRaisesRegex(broker.MultipleKeyboards, "--paired"):
            broker.select_reader(self.objects)
        self.assertEqual(broker.select_reader(self.objects, self.address.lower())[0], self.address)
        with self.assertRaises(RuntimeError):
            broker.select_reader(self.objects, "00:00:00:00:00:00")


class ImageTransfer(unittest.TestCase):
    @staticmethod
    def packets():
        pixels = bytes(range(256)) * 38 + bytes(range(128))
        frame = bytes.fromhex("071000008026") + pixels
        chunks = [frame[i : i + 19] for i in range(0, len(frame), 19)]
        packets = [
            bytes(
                [((i % 64) << 2) | (1 if i == 0 else 3 if i == len(chunks) - 1 else 2)]
            )
            + chunk.ljust(19, b"\xad")
            for i, chunk in enumerate(chunks)
        ]
        return pixels, packets

    def read(self, packets):
        notifications = Mock()
        notifications.recv.side_effect = itertools.chain(packets, [b""])
        with patch.object(
            broker.select, "select", return_value=([notifications], [], [])
        ):
            return broker.read_image(notifications, object())

    def test_full_frame_with_final_padding_and_duplicate(self):
        pixels, packets = self.packets()
        self.assertEqual(self.read(packets[:10] + [packets[9]] + packets[10:]), pixels)

    def test_missing_fragment(self):
        _, packets = self.packets()
        with self.assertRaisesRegex(RuntimeError, "Incomplete"):
            self.read(packets[:10] + packets[11:])

    def test_extra_fragment(self):
        _, packets = self.packets()
        with self.assertRaisesRegex(RuntimeError, "Oversized"):
            self.read(packets[:-1] + [b"\xfe" + bytes(19), packets[-1]])


if __name__ == "__main__":
    unittest.main()
