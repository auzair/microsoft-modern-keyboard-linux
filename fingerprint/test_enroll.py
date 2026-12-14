"""Test enrollment decisions without a reader, D-Bus or biometric data."""

import sys
import unittest
from unittest.mock import Mock, call, patch

with patch.dict(sys.modules, {
    "dbus": Mock(), "dbus.mainloop.glib": Mock(), "gi.repository": Mock(),
}):
    import enroll


class Enrollment(unittest.TestCase):
    finger = "left-thumb"

    def setUp(self):
        manager = Mock()
        manager.GetDevices.return_value = ["/reader"]
        props = Mock()
        props.Get.return_value = enroll.NAME
        self.reader = Mock()
        self.reader.ListEnrolledFingers.return_value = []
        interfaces = patch.object(enroll.dbus, "Interface", side_effect=[manager, props, self.reader])
        interfaces.start()
        self.addCleanup(interfaces.stop)
        perform = patch.object(enroll, "perform")
        self.perform = perform.start()
        self.addCleanup(perform.stop)

    def test_verify_never_enrolls(self):
        with self.assertRaisesRegex(SystemExit, "--enroll"):
            enroll.main(self.finger, verify_only=True)
        self.perform.assert_not_called()
        self.reader.Claim.assert_not_called()

    def test_new_enrollment_gets_fresh_scan(self):
        self.perform.side_effect = ["enroll-completed", "verify-match"]
        enroll.main(self.finger)
        self.assertEqual(self.perform.call_args_list, [
            call(self.reader, "Enroll", self.finger),
            call(self.reader, "Verify", self.finger),
        ])
        self.reader.Release.assert_called_once()

    def test_existing_finger_reused_and_released_after_mismatch(self):
        self.reader.ListEnrolledFingers.return_value = [self.finger]
        self.perform.return_value = "verify-no-match"
        with self.assertRaisesRegex(SystemExit, "--verify --finger left-thumb"):
            enroll.main(self.finger)
        self.perform.assert_called_once_with(self.reader, "Verify", self.finger)
        self.reader.Release.assert_called_once()
