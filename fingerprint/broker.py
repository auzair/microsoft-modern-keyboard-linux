import binascii
import os
import pwd
import secrets
import select
import socket
import struct
import subprocess
import sys
import time

import dbus

SERVICE_UUID = "d4e3e3eb-a4ae-4193-bbf8-c769980abfe0"
CONTROL_UUID = "a8f04cfb-db4e-42e9-aab1-930030bdc276"
IMAGE_UUID = "7d38d135-7dc3-4fb0-8ae8-32cee56cc1e9"


class MultipleKeyboards(RuntimeError):
    pass


def select_reader(objects, address=None):
    """Choose a connected, bonded device by its fingerprint service, never its alias."""
    devices = {
        path: str(device["Address"]).upper()
        for path, interfaces in objects.items()
        if (device := interfaces.get("org.bluez.Device1"))
        and (address is None or device["Address"].upper() == address.upper())
        and device.get("Connected")
        and device.get("Paired")
        and device.get("Bonded", True)
        and device.get("ServicesResolved")
    }
    if not devices:
        raise RuntimeError(
            "No paired keyboard with resolved services. Unplug USB, tap Shift and check the wireless address."
        )
    services = {
        path: devices[svc["Device"]]
        for path, interfaces in objects.items()
        if (svc := interfaces.get("org.bluez.GattService1"))
        and svc.get("Device") in devices
        and svc.get("UUID") == SERVICE_UUID
    }
    if not services:
        raise RuntimeError("No connected keyboard exposes the Microsoft fingerprint service.")
    if len(services) > 1:
        if address:
            raise MultipleKeyboards("Multiple services for this address. Disconnect the extra adapter.")
        raise MultipleKeyboards(
            "Multiple readers found. Run ./install.sh --paired ADDRESS with one of these addresses: "
            + ", ".join(sorted(services.values()))
        )
    service, wireless = next(iter(services.items()))

    def characteristic(uuid):
        paths = [
            path
            for path, interfaces in objects.items()
            if (c := interfaces.get("org.bluez.GattCharacteristic1"))
            and c.get("Service") == service
            and c.get("UUID") == uuid
        ]
        if len(paths) != 1:
            raise RuntimeError("Fingerprint characteristic unavailable: " + uuid)
        return paths[0]

    return wireless, characteristic(CONTROL_UUID), characteristic(IMAGE_UUID)


def reader_paths(bus, address=None):
    objects = dbus.Interface(
        bus.get_object("org.bluez", "/"), "org.freedesktop.DBus.ObjectManager"
    ).GetManagedObjects()
    return select_reader(objects, address)


def discover(address):
    bus = dbus.SystemBus()
    _, control, image = reader_paths(bus, address)
    return tuple(
        dbus.Interface(bus.get_object("org.bluez", path), "org.bluez.GattCharacteristic1")
        for path in (control, image)
    )


def send_command(control, opcode, session, sequence):
    header = struct.pack("<HHH", opcode, session, sequence)
    checksum = struct.pack("<H", binascii.crc_hqx(header, 0xFFFF))
    control.WriteValue(dbus.ByteArray((header + checksum).ljust(20, bytes(1))), {})


def scan(peer, control, data):
    session = secrets.randbelow(65534) + 1
    send_command(control, 1, session, 1)
    for _ in range(10):
        time.sleep(0.05)
        reply = bytes(control.ReadValue({}))
        if len(reply) >= 11 and struct.unpack_from("<5H", reply, 1) == (
            0x1001,
            0,
            0x0121,
            session,
            2,
        ):
            break
    else:
        raise RuntimeError("Keyboard did not acknowledge the fingerprint session")
    fd, _mtu = data.AcquireNotify({})
    with socket.socket(fileno=fd.take()) as notifications:
        send_command(control, 7, session, 3)
        try:
            return read_image(notifications, peer)
        finally:
            send_command(control, 8, session, 4)


def read_image(notifications, peer):
    header = struct.pack("<HHH", 0x1007, 0, 112 * 88)
    length = len(header) + 112 * 88
    frame = bytearray()
    previous = None
    while True:
        readable, _, _ = select.select([notifications, peer], [], [], 90)
        if peer in readable or not readable:
            raise EOFError("Capture cancelled or timed out")
        packet = notifications.recv(64)
        if len(packet) != 20:
            raise RuntimeError("Bluetooth transfer interrupted")
        kind, counter = packet[0] & 3, packet[0] >> 2
        if kind == 1:
            frame.clear()
            previous = None
            if not packet[1:].startswith(header):
                continue
        elif kind not in (2, 3):
            raise RuntimeError("Unexpected Bluetooth fragment type")
        elif not frame:
            continue
        if previous == counter:
            continue
        frame.extend(packet[1:])
        previous = counter
        if len(frame) > length + 18:
            raise RuntimeError("Oversized fingerprint frame")
        if kind == 3:
            if len(frame) < length:
                raise RuntimeError("Incomplete fingerprint frame")
            return bytes(frame[len(header) : length])


def receive(stream, count):
    data = bytearray()
    while len(data) < count:
        chunk = stream.read(count - len(data))
        if not chunk:
            raise EOFError("stream closed")
        data.extend(chunk)
    return bytes(data)


def engine_command():
    return [
        "/usr/bin/podman",
        "run",
        "--pull=never",
        "--rm",
        "--interactive",
        "--network=none",
        "--log-driver=none",
        "--env",
        "WINEDLLOVERRIDES=winemenubuilder.exe=d;winebus.sys=d;wineusb.sys=d;explorer.exe=d",
        "--cap-drop=all",
        "--security-opt=no-new-privileges",
        "--ulimit",
        "core=0:0",
        "--pids-limit=100",
        "--memory=768m",
        "localhost/mskbd-fpc-engine:1",
    ]


def greeter_display():
    display = socket.socket(socket.AF_UNIX)
    try:
        uid = pwd.getpwnam("plasmalogin").pw_uid
        bus = dbus.SystemBus()
        seat = bus.get_object("org.freedesktop.login1", "/org/freedesktop/login1/seat/seat0")
        _, session = seat.Get("org.freedesktop.login1.Seat", "ActiveSession",
                              dbus_interface="org.freedesktop.DBus.Properties")
        active = bus.get_object("org.freedesktop.login1", session)
        properties = active.GetAll("org.freedesktop.login1.Session",
                                   dbus_interface="org.freedesktop.DBus.Properties")
        if properties.get("Class") != "greeter" or properties["User"][0] != uid:
            display.close()
            return None
        display.settimeout(0.2)
        display.connect(f"/run/user/{uid}/mskbd-preview.sock")
        credentials = display.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        if struct.unpack("3i", credentials)[1] == uid:
            display.sendall(b"S")
            return display
    except (OSError, KeyError, dbus.DBusException):
        pass
    display.close()


def run():
    control, data = discover(os.environ["MSKBD_ADDRESS"])
    peer = socket.socket(fileno=os.dup(0))
    client = peer.makefile("rwb", buffering=0)
    op = receive(client, 1)
    if op not in (b"E", b"V"):
        raise ValueError("unknown operation")
    display = greeter_display() if op == b"V" else None
    process = subprocess.Popen(engine_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        process.stdin.write(b"G" if display else op)
        if op == b"V":
            n = receive(client, 4)
            length = int.from_bytes(n, "little")
            if not 0 < length <= 1048576:
                raise ValueError("invalid template size")
            process.stdin.write(n + receive(client, length))
        process.stdin.flush()
        if receive(process.stdout, 4) != bytes(4):
            raise RuntimeError("engine initialization failed")
        for attempt in range(60):
            process.stdin.write(scan(peer, control, data))
            process.stdin.flush()
            result = receive(process.stdout, 4)
            if op == b"V":
                if display:
                    try:
                        display.sendall(result + receive(process.stdout, 9856))
                        time.sleep(1)
                    except (OSError, EOFError):
                        pass
                peer.sendall(result)
                return
            peer.sendall(result)
            if int.from_bytes(result, "little") == 100:
                n = receive(process.stdout, 4)
                length = int.from_bytes(n, "little")
                if not 0 < length <= 1048576:
                    raise ValueError("invalid engine template size")
                peer.sendall(n + receive(process.stdout, length))
                return
            time.sleep(0.9)
        raise RuntimeError("enrollment did not finish")
    finally:
        if display:
            display.close()
        process.stdin.close()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        run()
    elif sys.argv[1:] == ["--find"] or (len(sys.argv) == 3 and sys.argv[1] == "--probe"):
        try:
            if sys.argv[1] == "--find":
                print(reader_paths(dbus.SystemBus())[0])
            else:
                discover(sys.argv[2])
                print("Found the bonded keyboard and both Bluetooth fingerprint characteristics.")
        except MultipleKeyboards as exc:
            print(exc, file=sys.stderr)
            sys.exit(2)
        except (RuntimeError, dbus.DBusException) as exc:
            sys.exit(f"Bluetooth: {exc}")
    else:
        sys.exit("Usage: broker.py --find | --probe WIRELESS_ADDRESS")
