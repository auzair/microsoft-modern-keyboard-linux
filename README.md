# Microsoft Modern Keyboard for Linux

Pair the **Microsoft Modern Keyboard with Fingerprint ID** over a USB data cable, then unplug it and type over Bluetooth. You can also use the keyboard’s fingerprint reader with **fprintd** and KDE Plasma.

This project supports the rechargeable model with USB ID **`045e:0815`**. The keyboard exchanges pairing data over USB, so searching for it in Bluetooth settings alone skips a required step.

## Quick start

You need Linux, a Bluetooth Low Energy adapter, Git, internet access and a desktop account with `sudo`. Switch the keyboard on and connect it with a **USB data cable**. If you already type wirelessly, leave it unplugged.

```sh
git clone https://github.com/auzair/microsoft-modern-keyboard-linux.git
cd microsoft-modern-keyboard-linux
./install.sh
```

Run as your normal user. Choose a number from the menu or run a command directly. For fingerprint actions, press Enter to use your right index finger or enter another finger name.

| Goal | Menu | Command |
| --- | :---: | --- |
| Pair for wireless typing | 1 | `./install.sh --pair-only` |
| Pair and set up fingerprints | 2 | `./install.sh --full` |
| Add fingerprints to a paired keyboard | 3 | `./install.sh --paired` |
| Enroll another finger and test it | 4 | `./install.sh --enroll --finger left-index-finger` |
| Test an existing enrollment | 5 | `./install.sh --verify` |
| Check hardware and software without installing anything | 6 | `./install.sh --check` |

### Wireless typing

1. **Keep the USB cable attached.** Pairing briefly disconnects other Bluetooth devices. Use a wired keyboard or SSH to run the installer.
2. Press Enter when ready. Wait for the installer to print **Wireless keyboard address** and tell you to unplug.
3. **Unplug and tap Shift.** When you see **Wireless keyboard connected**, type in a text editor to confirm the keys work.

You can stop here with option 1. To use a second adapter, run `./install.sh --pair-only --index 1` for `hci1`. The default is `hci0`.

### Fingerprint setup

Use option 2 for a fresh setup or option 3 if wireless typing already works. With the cable unplugged, tap Shift to wake the keyboard. The installer checks the reader, downloads and verifies Microsoft’s x64 engine, builds a local Podman image and installs a custom libfprint for the fprintd service. The first build can take several minutes.

Close other enrollment windows. Touch the sensor with your **right index finger**, lifting fully and shifting position a little between touches. A final fresh scan should print **`verify-match`**. If that finger is already enrolled, the installer reuses it.

- To choose another finger, add `--finger left-index-finger` or `--finger right-thumb`. Use the same name when verifying.
- To retry a scan without rebuilding, run `./install.sh --verify`. If enrollment was interrupted, run `./install.sh --enroll`.
- To use fingerprints at sign-in, follow the [desktop login guide](fingerprint/README.md#6-enable-fingerprint-authentication-for-your-desktop). Keep password access available while testing. A successful scan confirms the reader works. Your desktop controls sign-in.

## Compatibility and system changes

| Feature | Requirements | What changes |
| --- | --- | --- |
| Wireless typing | Python 3.11+, BlueZ, hidraw and a BLE adapter with a public address | Pairs on the selected adapter and saves the bond in `/var/lib/bluetooth`. The pairing environment is temporary. |
| Fingerprints | x86-64 Linux with systemd, fprintd and Podman | Adds a systemd socket and an fprintd override. The packaged library stays in place. fprintd stores enrolled templates. |

The original hardware tests used Fedora 45 x86-64, BlueZ 5.88, an Intel Bluetooth controller and KDE Plasma. The installer includes package commands for Fedora, Debian/Ubuntu and Arch families. Other distributions and service managers have limited testing. Use `--skip-packages` with an action if you manage dependencies yourself. USB pairing still installs Bumble into a temporary Python environment.

## Troubleshooting

| What happened | What to try |
| --- | --- |
| Keyboard missing over USB | Run `lsusb -d 045e:0815`. If there’s no output, check the model, try another data cable and connect directly to the computer. |
| Pairing timed out | Keep USB attached, switch the keyboard off and on, then retry with the same adapter. |
| Two Bluetooth entries appeared | Keep both. Some keyboards report separate pairing and typing addresses. Use the **wireless** address for fingerprints. |
| No reconnect after unplugging | Tap Shift and run `bluetoothctl devices Connected`. Use `./install.sh --check` to inspect adapters and tools. |
| More than one keyboard detected | Run `./install.sh --paired ADDRESS`, replacing `ADDRESS` with the wireless address printed by the installer. |
| Driver build or enrollment failed | Wireless pairing is a separate step. Retry with `./install.sh --paired` after a build failure or `./install.sh --enroll` after a successful install. See [driver troubleshooting and removal](fingerprint/README.md#troubleshooting-and-removal). |

## Guides

- [Manual pairing, OpenRC, SysV and custom Bluetooth services](docs/pairing.md)
- [Manual fingerprint setup and desktop integration](fingerprint/README.md)
- [Optional live fingerprint viewer over USB or Bluetooth](fingerprint/README.md#live-usb-and-bluetooth-ridge-viewer)
- [Pairing protocol, driver implementation and hardware test notes](fingerprint/REFERENCES.md)
