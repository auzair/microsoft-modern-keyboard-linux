#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'HELP'
Microsoft Modern Keyboard for Linux
Usage: ./install.sh [ACTION] [OPTIONS]

Run without arguments for a menu. Use your normal Linux desktop account.

  --pair-only         Pair over USB and check wireless reconnect.
  --full              Pair, install the fingerprint driver, enroll and verify.
  --paired [ADDRESS]  Skip USB pairing. Find the connected keyboard or use
                      its wireless address and install fingerprint support.
  --check             Show hardware and software status without making changes.
  --enroll            Enroll (or reuse) a finger and verify it. No rebuild.
  --verify            Test an existing enrollment without creating one.

  --index N           Pair using hciN (default 0).
  --finger NAME       Default right-index-finger. Examples: left-index-finger,
                      right-thumb. Use left/right and thumb, index-finger,
                      middle-finger, ring-finger or little-finger.
  --skip-packages     Skip distribution packages. Pairing still uses pip.
  -h, --help          Show this help.
HELP
}

die() { echo "Error: $*" >&2; exit 1; }
step() { printf '\n==> %s\n' "$*"; }
need() { command -v "$1" >/dev/null || die "Missing $1. $2"; }
repo=$(cd -- "$(dirname -- "$0")" && pwd)
# shellcheck source=scripts/setup.sh
source "$repo/scripts/setup.sh"

menu() {
    cat <<'MENU'
Microsoft Modern Keyboard for Linux  ·  USB 045e:0815

  1  Pair for wireless typing
  2  Pair and set up the fingerprint reader
  3  Set up fingerprints on an already paired keyboard
  4  Enroll a finger and test it
  5  Verify an enrolled finger
  6  Check hardware and software
  q  Quit
MENU
    local choice
    while true; do
        read -r -p "Choose 1–6 or q: " choice || die "No choice received. See ./install.sh --help."
        case "$choice" in
            1) action=pair ;;
            2) action=full ;;
            3) action=paired ;;
            4) action=enroll ;;
            5) action=verify ;;
            6) action=check ;;
            q|Q) exit 0 ;;
            *) echo "Enter a number from 1 to 6, or q to quit."; continue ;;
        esac
        break
    done
    if [[ $action =~ ^(full|paired|enroll|verify)$ ]]; then
        echo "Examples: right-index-finger, left-index-finger, left-thumb"
        while true; do
            read -r -p "Finger [right-index-finger]: " finger || die "No selection received."
            if [[ -z $finger || $finger =~ $finger_pattern ]]; then break; fi
            echo "Use left or right followed by thumb, index-finger, middle-finger, ring-finger or little-finger."
        done
    fi
}

diagnose() {
    local tool controller
    step "USB pairing"
    if command -v lsusb >/dev/null; then
        lsusb -d 045e:0815 || echo "No wired 045e:0815 found. Use a data cable for pairing only."
    else
        echo "Install usbutils to check the cable."
    fi
    for tool in python3 btmgmt bluetoothctl sudo; do
        command -v "$tool" || echo "Missing: $tool"
    done
    if command -v python3 >/dev/null; then
        python3 -B -c 'import sys; print(sys.version.split()[0]); sys.exit(sys.version_info < (3,11))' ||
            echo "Pairing requires Python 3.11 or newer."
    fi
    step "Bluetooth"
    for controller in /sys/class/bluetooth/hci*; do
        [[ -d $controller ]] && echo "Adapter: ${controller##*/}"
    done
    if command -v bluetoothctl >/dev/null; then
        timeout 5 bluetoothctl list || echo "Cannot list controllers. Check the Bluetooth service."
    fi
    step "Optional fingerprint reader"
    if [[ $(uname -m) != x86_64 || ! -d /run/systemd/system ]]; then
        echo "Driver installation needs x86-64 Linux with systemd. You can still use --pair-only."
        return
    fi
    if /usr/bin/python3 -IB -c 'import dbus' 2>/dev/null; then
        /usr/bin/python3 -IB "$repo/fingerprint/broker.py" --find ||
            echo "Unplug USB and tap Shift to check a paired reader."
    else
        echo "Install dbus-python for the system Python to check a paired reader."
    fi
    if systemctl is-active --quiet mskbd-fpc.socket; then
        echo "Fingerprint socket active."
    else
        echo "Fingerprint socket inactive or not installed."
    fi
}

scan() {
    if [[ $action == verify ]]; then
        step "Verify $finger for $(id -un)"
    else
        step "Enroll and verify $finger for $(id -un)"
    fi
    /usr/bin/python3 -I -c 'import dbus, gi' 2>/dev/null ||
        die "Fingerprint dependencies missing. Run ./install.sh --paired to set up the reader."
    echo "Unplug USB, tap Shift and close other fingerprint dialogs."
    local args=("$finger")
    if [[ $action == verify ]]; then args+=(--verify); fi
    /usr/bin/python3 -I "$repo/fingerprint/enroll.py" "${args[@]}"
    echo "Fingerprint matched. See fingerprint/README.md for optional desktop login settings."
}

start_bluetooth() {
    if [[ -d /run/systemd/system ]]; then
        sudo systemctl start bluetooth.service || die "Could not start Bluetooth. Check systemctl status bluetooth."
    fi
}

pair_usb() {
    step "Prepare for USB pairing on hci$index"
    echo "Switch on the keyboard and connect it with a USB data cable."
    echo "Pairing briefly disconnects other Bluetooth devices. Use a wired keyboard or SSH."
    read -r -p "Press Enter when ready, or Ctrl+C to cancel. " _ || die "Pairing needs an interactive prompt."
    if $packages; then install_packages "$action"; fi
    need python3 "Install Python 3.11 or newer."
    need lsusb "Install usbutils."
    need btmgmt "Install the BlueZ management tools."
    need bluetoothctl "Install BlueZ."
    python3 -c 'import sys; sys.exit(sys.version_info < (3,11))' || die "USB pairing needs Python 3.11 or newer."
    lsusb -d 045e:0815 >/dev/null || die "No wired 045e:0815 detected. Check the model, cable and USB port."
    start_bluetooth
    [[ -d /sys/class/bluetooth/hci$index ]] || die "No hci$index adapter. Run ./install.sh --check to list adapters."
    python3 -m venv "$tmp/venv" || die "Cannot create a Python environment. Check your python3-venv package."
    "$tmp/venv/bin/python" -m pip install --quiet -r "$repo/requirements.txt"
    step "Pairing over USB. Leave the cable connected"
    sudo "$tmp/venv/bin/python" "$repo/pair.py" --index "$index" | tee "$tmp/pair.log"
    address=$(sed -n 's/^Wireless keyboard address: //p' "$tmp/pair.log")
    [[ $address =~ $mac ]] || die "The pairing tool did not report a wireless address."
}

connected() {
    local info device
    if [[ $action == paired ]]; then
        /usr/bin/python3 -I "$repo/fingerprint/broker.py" --probe "$address" >"$tmp/discovery" 2>&1
        return
    fi
    # bluetoothctl info uses the default adapter. Prefer the exact BlueZ object
    # on systems with busctl when we know which controller performed the pairing.
    if [[ $action != reconnect ]] && command -v busctl >/dev/null; then
        device="/org/bluez/hci$index/dev_${address//:/_}"
        if info=$(busctl --system --timeout=5 get-property org.bluez "$device" org.bluez.Device1 Paired Connected 2>/dev/null); then
            [[ $info == $'b true\nb true' ]]
            return
        fi
    fi
    info=$(LC_ALL=C timeout 5 bluetoothctl info "$address" 2>/dev/null) &&
        [[ $info == *"Connected: yes"* && $info == *"Paired: yes"* ]]
}

wait_wireless() {
    step "Unplug the USB cable and tap Shift"
    echo "Waiting for the wireless keyboard (about 60 seconds) ..."
    local deadline=$((SECONDS + 60))
    while true; do
        if ! lsusb -d 045e:0815 >/dev/null; then
            if [[ -z $address ]]; then
                if address=$(/usr/bin/python3 -I "$repo/fingerprint/broker.py" --find 2>"$tmp/discovery"); then
                    [[ $address =~ $mac ]] || die "Unexpected Bluetooth address from discovery."
                    break
                elif [[ $? == 2 ]]; then
                    die "$(cat "$tmp/discovery")"
                fi
                address=
            elif connected; then
                break
            fi
        fi
        if ((SECONDS >= deadline)); then connection_error; fi
        sleep 1
    done
    echo "Wireless keyboard connected: $address"
    echo "Type in a text editor to confirm wireless input."
}

connection_error() {
    if [[ -s $tmp/discovery ]]; then cat "$tmp/discovery" >&2; fi
    if [[ -n $address ]]; then
        if [[ $action == pair || $action == reconnect ]]; then
            echo "Retry the connection without pairing again: ./install.sh --pair-only --paired $address" >&2
        else
            echo "Retry fingerprint setup: ./install.sh --paired $address --finger $finger" >&2
        fi
    fi
    die "No wireless connection. Check ./install.sh --check and bluetoothctl devices Connected."
}

action=
address=
index=
finger=
packages=true
finger_pattern='^(left|right)-(thumb|(index|middle|ring|little)-finger)$'
mac='^([0-9A-F]{2}:){5}[0-9A-F]{2}$'
while (($#)); do
    case "$1" in
        --help|-h) usage; exit 0 ;;
        --paired|--full|--pair-only|--enroll|--verify|--check)
            mode=${1#--}
            if [[ $mode == pair-only ]]; then mode=pair; fi
            if [[ $mode == paired && $# -gt 1 && $2 != -* ]]; then
                address=$(printf '%s' "$2" | tr 'a-f' 'A-F')
                [[ $address =~ $mac ]] || die "Invalid Bluetooth address. Example: AA:BB:CC:DD:EE:FF"
                shift
            fi
            # Preserve the original combination for checking an existing connection.
            case "$action/$mode" in
                pair/paired|paired/pair) [[ -n $address ]] || die "Supply an address with --paired and --pair-only."; action=reconnect ;;
                /*) action=$mode ;;
                *) die "Choose one action. See ./install.sh --help." ;;
            esac ;;
        --index|--finger)
            (($# >= 2)) || die "$1 needs a value."
            if [[ $1 == --index ]]; then
                index=$2
                [[ $index =~ ^(0|[1-9][0-9]*)$ ]] || die "Use a controller number, e.g. --index 1 for hci1."
            else
                finger=$2
                [[ $finger =~ $finger_pattern ]] || die "Invalid finger. Example: left-index-finger"
            fi
            shift ;;
        --skip-packages) packages=false ;;
        *) die "Unknown option: $1 (use --help)" ;;
    esac
    shift
done

if [[ -z $action ]]; then
    if [[ -n $index || -n $finger ]] || ! $packages; then action=full; else menu; fi
fi
[[ -z $index || $action == pair || $action == full ]] || die "--index is for USB pairing only."
[[ -z $finger || $action =~ ^(full|paired|enroll|verify)$ ]] || die "--finger requires a fingerprint action."
index=${index:-0}
finger=${finger:-right-index-finger}
[[ $(uname -s) == Linux ]] || die "Run on the Linux computer that will use the keyboard."
if [[ $action == check ]]; then diagnose; exit 0; fi
((EUID != 0)) || die "Run as your normal desktop user. The installer calls sudo when needed."
if [[ $action != pair && $action != reconnect ]]; then
    [[ $(uname -m) == x86_64 && -d /run/systemd/system ]] ||
        die "Fingerprint support requires x86-64 Linux with systemd. Use --pair-only for wireless typing."
fi
if [[ $action == enroll || $action == verify ]]; then scan; exit 0; fi

need sudo "Run from a desktop account with sudo access."
tmp=$(mktemp -d)
trap 'rm -r -- "$tmp"' EXIT
if [[ $action == full || $action == paired ]]; then
    echo "Fingerprint setup installs a local Podman image, a systemd socket and a driver for fprintd."
    echo "It downloads Microsoft's x64 engine and libfprint, then enrolls and verifies $finger."
fi
if [[ $action == pair || $action == full ]]; then
    pair_usb
else
    if $packages; then install_packages "$action"; fi
    need lsusb "Install usbutils."
    need bluetoothctl "Install BlueZ."
    start_bluetooth
fi
if [[ $action == paired ]]; then
    /usr/bin/python3 -I -c 'import dbus' || die "Install dbus-python for the system Python."
fi
wait_wireless
if [[ $action == pair || $action == reconnect ]]; then
    echo "For optional fingerprints later, run ./install.sh --paired $address"
    exit 0
fi

echo "To resume without pairing again, run ./install.sh --paired $address --finger $finger"
if [[ $action == full ]]; then
    step "Checking the fingerprint reader"
    for ((i=0; i<10; i++)); do
        if /usr/bin/python3 -I "$repo/fingerprint/broker.py" --probe "$address" >"$tmp/probe" 2>&1; then
            cat "$tmp/probe"
            break
        fi
        sleep 1
    done
    if ((i == 10)); then cat "$tmp/probe" >&2; die "Wake the keyboard with Shift and retry."; fi
fi
if $packages; then install_packages fingerprint; fi
for tool in git curl sha256sum podman meson ninja; do
    need "$tool" "Install the dependencies in fingerprint/README.md."
done
/usr/bin/python3 -I -c 'import dbus, gi' || die "Install dbus-python and PyGObject for the system Python."
build_driver "$repo" "$tmp" "$address"
action=enroll
scan
