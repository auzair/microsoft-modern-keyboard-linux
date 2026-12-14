# Manual Bluetooth pairing

Use this guide if you manage your own packages or Bluetooth service. For guided setup, see the [quick start](../README.md#quick-start).

## 1. Install the prerequisites

Use the command for your distribution. These commands assume that your account can run `sudo`. If you use a root shell instead, omit `sudo`. Run the later download and virtual environment steps as your ordinary user.

| Distribution | Setup command |
| --- | --- |
| Debian, Ubuntu, Linux Mint | `sudo apt update && sudo apt install git python3 python3-venv bluez usbutils` |
| Fedora | `sudo dnf install git python3 bluez usbutils` |
| Arch Linux, EndeavourOS | `sudo pacman -S --needed git python bluez bluez-utils usbutils` |
| openSUSE | `sudo zypper install git python3 python3-pip bluez usbutils` |

Run these checks before continuing:

```sh
python3 --version
command -v btmgmt
bluetoothctl list
```

Use Python 3.11 or newer. If your distribution installs it under a versioned command such as `python3.12`, use that command to create the virtual environment below. If `btmgmt` prints no path, install the package providing that BlueZ utility for your distribution. If no controller appears, enable the Bluetooth service and adapter first.

## 2. Connect the keyboard and create an environment

Switch on the keyboard and plug it directly into the Linux computer with a USB **data** cable. Check that this prints a Microsoft device:

```sh
lsusb -d 045e:0815
```

If it prints nothing, check the cable, port and keyboard model. If you already have the [repository](../README.md), run just the last two commands from its root.

```sh
git clone https://github.com/auzair/microsoft-modern-keyboard-linux.git
cd microsoft-modern-keyboard-linux
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## 3. Pair over the cable

Bluetooth devices on the computer briefly disconnect during pairing. Use SSH or a wired keyboard to run the command. Leave the Microsoft keyboard plugged in until the command finishes.

```sh
sudo .venv/bin/python pair.py
```

The default adapter is `hci0`. If you have several, run `sudo btmgmt info` to identify the one you want. For `hci1`, run `sudo .venv/bin/python pair.py --index 1`. The tool reads a temporary pairing key over USB and installs the authenticated bond for both addresses the keyboard reports. Some units use a different address for typing after the cable is removed. The tool preserves existing BlueZ service records and registers the keyboard’s HID service for reconnect.

**Other service managers.** The tool recognizes systemd, OpenRC, and a SysV service at `/etc/init.d/bluetooth`. For runit, s6, or a custom installation, stop `bluetoothd` using your service manager, run `sudo .venv/bin/python pair.py --manual-service`, restart the daemon, and run `bluetoothctl power on`. Restart the daemon even if pairing reports an error.

## 4. Unplug and verify

Unplug the cable, wait a few seconds, and tap Shift once. BlueZ should reconnect automatically. Type in a text editor to verify. To check the connection, replace `ADDRESS` with the value printed beside `Wireless keyboard address`.

```sh
bluetoothctl info ADDRESS
```

Look for `Paired: yes` and `Connected: yes`. Typing with USB unplugged confirms the wireless input works. You can wake a sleeping keyboard with Shift and use its saved pairing again.

## Refresh pairing or recover automatic reconnect

Use the same adapter that will handle wireless typing. Leave the keyboard switched on and plugged into a USB data port through the entire pairing command. Wait for **Bond received and authenticated=True** and the final unplug message. If the cable handshake times out, switch the keyboard off, pause briefly, turn it on with USB still connected, and rerun the pairing command. Once unplugged, wake it with Shift and check the **wireless keyboard address** printed by the tool. If your unit reports two different addresses, BlueZ can show two entries. Removing either as a duplicate can break the saved pairing or reconnection. To refresh the bond, repeat step 3 over USB. The tool updates both records when the addresses differ.

Windows identifies the pairing collection by vendor usage page `0xFF05` and usage `0x01`. The Linux tool exchanges reports `0x24` and `0x27` through hidraw. The cable setup includes the local adapter address. Ordinary Bluetooth discovery alone skips that exchange. [Pairing protocol, driver offsets, and primary sources](../fingerprint/REFERENCES.md)

Once typing works, you can [add fingerprint support](../README.md#fingerprint-setup) without repeating the cable exchange.
