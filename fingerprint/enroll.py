"""Enroll and verify with the keyboard, including on hosts with another reader."""
import sys

import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

SERVICE = "net.reactivated.Fprint"
DEVICE = SERVICE + ".Device"
NAME = "Microsoft Modern Keyboard fingerprint reader (Bluetooth, FPC)"


def perform(reader, action, finger):
    loop = GLib.MainLoop()
    result = []

    def status(value, done):
        print(value, flush=True)
        if done:
            result.append(str(value))
            loop.quit()

    signal = reader.connect_to_signal(action + "Status", status)
    try:
        print(f"{action}: follow the reader prompt for {finger}.", flush=True)
        getattr(reader, action + "Start")(finger)
        try:
            loop.run()
        finally:
            getattr(reader, action + "Stop")()
    finally:
        signal.remove()
    return result[0]


def main(finger, verify_only=False):
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    manager = dbus.Interface(
        bus.get_object(SERVICE, "/net/reactivated/Fprint/Manager"), SERVICE + ".Manager"
    )
    for path in manager.GetDevices():
        obj = bus.get_object(SERVICE, path)
        props = dbus.Interface(obj, "org.freedesktop.DBus.Properties")
        if props.Get(DEVICE, "name") == NAME:
            break
    else:
        sys.exit("Keyboard fingerprint driver unavailable. Check the fprintd service log.")
    reader = dbus.Interface(obj, DEVICE)
    try:
        saved = reader.ListEnrolledFingers("")
    except dbus.DBusException as error:
        if error.get_dbus_name() != SERVICE + ".Error.NoEnrolledPrints":
            raise
        saved = []
    if verify_only and finger not in saved:
        sys.exit(f"No enrollment for {finger}. Run ./install.sh --enroll --finger {finger} first.")
    reader.Claim("")
    try:
        if finger not in saved:
            print("Lift fully between scans and vary placement slightly.", flush=True)
            if perform(reader, "Enroll", finger) != "enroll-completed":
                sys.exit("Enrollment did not complete.")
        else:
            print(f"Using your existing {finger} enrollment.")
        print("Lift your finger, then make a fresh verification scan.", flush=True)
        if perform(reader, "Verify", finger) != "verify-match":
            sys.exit(f"No match. Retry with ./install.sh --verify --finger {finger}")
    finally:
        reader.Release()


if __name__ == "__main__":
    if len(sys.argv) != 2 and not (len(sys.argv) == 3 and sys.argv[2] == "--verify"):
        sys.exit("Usage: enroll.py right-index-finger [--verify]")
    try:
        main(sys.argv[1], verify_only=len(sys.argv) == 3)
    except dbus.DBusException as exc:
        sys.exit(f"fprintd: {exc.get_dbus_message()}")
