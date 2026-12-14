# Use the Microsoft Modern Keyboard fingerprint reader over Bluetooth

This is an optional driver for the Microsoft Modern Keyboard with Fingerprint ID, USB ID `045e:0815`. It lets Plasma and other fprintd clients enroll a finger, save the template and compare a fresh wireless scan. Start with [keyboard pairing](../README.md), unplug the USB cable and confirm that you can type over Bluetooth.

**Tested on hardware:** Fedora 45 x86-64, BlueZ 5.88, libfprint 1.94.100, fprintd 1.94.5 and KDE Plasma. Both index fingers enrolled and verified with the cable unplugged. Plasma’s fingerprint PAM service also accepted a fresh right-index scan. The runtime uses systemd, BlueZ, a local Podman image and the x64 Fingerprint Cards engine from Microsoft’s driver package. Other x86-64 systemd distributions can build the source. ARM, non-systemd fingerprint installations, additional readers and other display managers have not been hardware-tested.

For [guided setup](../README.md#fingerprint-setup), run `./install.sh --paired` from the repository root with the cable unplugged. The installer looks for one connected keyboard with the Microsoft fingerprint service. If it finds more than one, use `./install.sh --paired ADDRESS` with the wireless address it reports.

Already installed? Run `./install.sh --enroll --finger left-index-finger` to add a finger or `./install.sh --verify --finger left-index-finger` to test it. Both commands select the keyboard reader by name. Jump to [desktop login](#6-enable-fingerprint-authentication-for-your-desktop) or [troubleshooting and removal](#troubleshooting-and-removal) as needed.

The numbered steps below cover manual installation.

## 1. Install host packages

Run commands from the **root of this repository**. Use the system Python for the fingerprint driver. The virtual environment in the pairing guide is only needed for pairing.

**Fedora**

```sh
sudo dnf install git gcc gcc-c++ meson ninja-build pkgconf-pkg-config glib2-devel \
  libgusb-devel libgudev-devel systemd-devel openssl-devel pixman-devel \
  cairo-devel gobject-introspection-devel python3-gobject python3-cairo \
  fprintd fprintd-pam libfprint bluez python3-dbus podman 7zip \
  policycoreutils-python-utils pamtester
```

**Debian, Ubuntu and derivatives** with OpenSSL 3, GLib 2.68+ and Meson 0.62+. On distributions that package the 7-Zip utility as `p7zip-full`, use that package in place of `7zip`.

```sh
sudo apt update
sudo apt install git build-essential meson ninja-build pkg-config libglib2.0-dev \
  libgusb-dev libgudev-1.0-dev libudev-dev libssl-dev libpixman-1-dev \
  libcairo2-dev gobject-introspection libgirepository1.0-dev python3-gi \
  fprintd libpam-fprintd bluez python3-dbus podman 7zip pamtester
```

On other distributions install the same development libraries, fprintd, its PAM module, system Python with dbus-python, rootful Podman and 7-Zip. Package names vary. On SELinux hosts the installer also needs `semodule`, `semanage`, `restorecon` and a policy defining `fprintd_t`. The supplied policy was tested with Fedora targeted policy.

## 2. Build the private matching engine

Download the **64-bit** installer, version **1.0.162**, from Microsoft. Provide the path to the downloaded EXE below. The script extracts one file, checks its SHA-256 digest and builds the local image used by the service. You may also pass the already extracted x64 Bluetooth DLL. The first build needs internet access for Alpine, Wine and MinGW. Runtime matching uses an unprivileged container with networking disabled. The proprietary DLL stays on your machine. [Microsoft download](https://www.microsoft.com/en-us/download/details.aspx?id=55482)

```sh
sudo ./fingerprint/build-engine.sh "$HOME/Downloads/KeyboardwithFingerprintIDInstaller_64bit_ENG_1.0.162.exe"
sudo podman image exists localhost/mskbd-fpc-engine:1
```

## 3. Build the libfprint adapter

The adapter uses libfprint’s internal driver API. Build against the version below in a separate directory under your home directory. Use the default driver list to retain upstream drivers. A distribution with additional vendor patches may need to apply this change to its corresponding source package.

```sh
src="$HOME/libfprint-mskbd-1.94.100"
git clone --depth 1 --branch v1.94.100 https://gitlab.freedesktop.org/libfprint/libfprint.git "$src"
git -C "$src" rev-parse HEAD
# Expected: 80a4b5ec612892c5c056c48dddaa561452cf37ec
python3 fingerprint/prepare-libfprint.py "$src"
meson setup "$src/build" "$src" -Ddoc=false -Dintrospection=true -Dinstalled-tests=false
ninja -C "$src/build" libfprint/libfprint-2.so.2.0.0
```

## 4. Select your paired keyboard and install

Use the **Wireless keyboard address** printed by the pairing tool. You can also find the connected keyboard using `bluetoothctl devices Connected`. Wake it with Shift. Substitute your own address below. The probe checks the paired device, resolved service and both characteristics through BlueZ without opening a scan.

```sh
read -r -p 'Wireless keyboard address: ' address
/usr/bin/python3 fingerprint/broker.py --probe "$address"
sudo ./fingerprint/install.sh "$address" "$src/build/libfprint/libfprint-2.so.2"
fprintd-list "$USER"
```

Look for **Microsoft Modern Keyboard fingerprint reader (Bluetooth, FPC)**. A new installation should report no enrolled fingers for this driver. The installer enables a root-only systemd socket and restarts fprintd. A systemd drop-in loads the custom library only inside fprintd. Your distribution’s library remains installed. Close any active enrollment first. Rebuild and reinstall after an incompatible fprintd/libfprint distribution upgrade. If the distribution changes its library filename, rerun the installer to update the bind mount.

## 5. Enroll and verify the same finger

In Plasma open **System Settings → Users → your account → Configure Fingerprint Authentication → Add → Right index finger**. Complete any authorization prompt. Lift fully between scans and vary placement slightly. Wait until the finger appears in the enrolled list, then close the enrollment dialog so verification can claim the reader.

For terminal enrollment, run these commands as the desktop user. Skip the first command if you have already enrolled in Plasma.

```sh
fprintd-enroll -f right-index-finger "$USER"
fprintd-list "$USER"
fprintd-verify -f right-index-finger "$USER"
```

A fresh scan should return **verify-match**. For the left index, use `left-index-finger` for both enrollment and verification. Templates from the generic image matcher use a different format. Enroll each finger once with the FPC driver. Raw scans pass through memory. fprintd manages the saved templates under its normal protected storage directory.

## 6. Enable fingerprint authentication for your desktop

Complete step 5 before changing login settings. Keep your desktop session open and retain a working password while testing. Fingerprint support depends on which PAM service your greeter or screen locker uses.

- **Fedora with authselect:** Run `authselect current` and `authselect check`. If the current profile is managed by authselect, supports `with-fingerprint`, and does not already list it, run `sudo authselect enable-feature with-fingerprint`. Keep your existing profile and other features. [authselect project and profile documentation](https://github.com/authselect/authselect)
- **Debian/Ubuntu:** With `libpam-fprintd` installed, run `sudo pam-auth-update` and enable **Fingerprint authentication** alongside **Unix authentication**. This applies to services that include the common PAM stack. A distribution-specific greeter can use its own fingerprint service. [Debian PAM profile documentation](https://manpages.debian.org/unstable/libpam-runtime/pam-auth-update.8.en.html)
- **Plasma:** On a system providing `/etc/pam.d/kde-fingerprint`, run `pamtester kde-fingerprint "$USER" authenticate` in your desktop session. This tests the fingerprint PAM path without logging out. Look for **successfully authenticated**. Then test screen unlock. A successful locker test establishes that path only. For initial login, check that your actual display manager enables fingerprint authentication and test the greeter with password access available.
- **Other desktops or distributions:** Use the distribution’s supported PAM configuration tool to enable `pam_fprintd.so` for the desired service, then test that service. Pre-boot disk unlock and password-encrypted keyrings may still request a password.

## Troubleshooting and removal

| Symptom | Check |
| --- | --- |
| Probe cannot find the keyboard | Unplug USB, wake with Shift and inspect `bluetoothctl info "$address"`. Check the wireless identity, pairing, connection and service resolution. Two BlueZ entries can belong to this one keyboard. |
| Device already claimed | Close Plasma’s fingerprint dialog and any running enrollment or verification client, then retry. |
| fprintd sees the reader but capture fails | Check `systemctl status mskbd-fpc.socket`, `sudo journalctl -b -u fprintd -u 'mskbd-fpc@*'`, and `sudo podman image exists localhost/mskbd-fpc-engine:1`. The socket must be root-only. On SELinux, check the audit log. On AppArmor systems review any denial against the distribution’s fprintd profile. |
| No match | Verify the exact finger name shown by `fprintd-list "$USER"`, check the driver name ends in **(Bluetooth, FPC)**, and retry with the enrolled finger. If needed, re-enroll that finger in Plasma. |
| CLI matches but greeter does not | Check the PAM configuration for that greeter, and whether the keyboard reconnects before sign-in. Test while retaining password access. |

To return to the packaged driver, close fingerprint dialogs and run:

```sh
sudo systemctl disable --now mskbd-fpc.socket
sudo rm -f /etc/systemd/system/fprintd.service.d/90-mskbd-fpc.conf
sudo systemctl daemon-reload
sudo systemctl restart fprintd
```

This leaves saved templates and the Bluetooth pairing in place. To remove the optional files as well, remove the two `mskbd-fpc` unit files from `/etc/systemd/system`, `/etc/mskbd-fpc.conf`, `/usr/local/libexec/mskbd-fpc/broker.py`, and `/usr/local/lib/mskbd-fpc/libfprint-2.so.2`, then run `sudo systemctl daemon-reload` and `sudo podman image rm localhost/mskbd-fpc-engine:1`. On SELinux installations remove the local file-context entry with `sudo semanage fcontext -d '/run/mskbd-fpc/engine\.sock'` before `sudo semodule -r mskbd_fpc`. Restore any PAM feature you enabled solely for this keyboard using the same distribution tool.

[Implementation, protocol traces, and primary references](REFERENCES.md)

## Live USB and Bluetooth ridge viewer

On x86-64 Linux install Python 3 with PyGObject, GTK 4, Pillow, PyUSB and dbus-python. Use the same Microsoft installer and Podman engine as above. Build the image as your **desktop user** for the viewer, or copy an updated root-built image into your own Podman storage. From the repository root:

```sh
sudo podman save localhost/mskbd-fpc-engine:1 | podman load
python3 fingerprint/viewer.py --address "$address"
```

Close other fingerprint applications first. The viewer checks for USB product 045e:0815 before each scan and otherwise connects to the paired wireless typing address. Plug or unplug between touches. Your account needs access to the USB device through the local seat or a device-specific udev rule. A touch produces one corrected grayscale image. Close the viewer before using fingerprint authentication. The application keeps pixels in memory only.

### Optional Plasma Login preview

**Experimental.** The installer leaves this preview disabled. A working greeter overlay has not been confirmed. This preview accompanies **Bluetooth** fprintd verification in KDE Plasma Login Manager. It is designed to show a touch prompt, then briefly display the corrected scan and match status. People looking at the sign-in display can see the ridges. The socket lives in the greeter account’s private runtime directory. Both ends check the peer account. Password authentication and the distribution's PAM configuration are independent of this display.

Install the current engine and broker using the fingerprint instructions above. Install the viewer dependencies system-wide so the greeter can load them. On systems with the `plasmalogin` account and `plasma-login-wayland.target`, run from the repository root:

```sh
sudo install -m 0644 fingerprint/viewer.py /usr/local/libexec/mskbd-fpc/viewer.py
sudo install -Dm 0644 fingerprint/mskbd-login-preview.service /etc/systemd/user/mskbd-login-preview.service
sudo systemctl --global enable mskbd-login-preview.service
```

The service starts in the next greeter session. Select your account and start fingerprint authentication. The existing broker supplies the verification image so the greeter does not make a second capture. Other greeters and the Plasma session locker need their own display integration. To remove the preview, run `sudo systemctl --global disable mskbd-login-preview.service` and remove the installed preview unit. Close the desktop viewer before testing login.
