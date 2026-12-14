#!/usr/bin/env bash
# Sourced by install.sh. Keep package installation separate from the build.
install_packages() {
    local archive deps
    if command -v apt-get >/dev/null; then
        sudo apt-get update
        deps=(bluez usbutils python3)
        if [[ $1 == pair || $1 == full ]]; then deps+=(python3-venv); fi
        if [[ $1 == paired || $1 == full ]]; then deps+=(python3-dbus); fi
        if [[ $1 == fingerprint ]]; then
            archive=7zip
            apt-cache show "$archive" >/dev/null 2>&1 || archive=p7zip-full
            deps+=(git curl build-essential meson ninja-build pkg-config libglib2.0-dev
                libgusb-dev libgudev-1.0-dev libudev-dev libssl-dev libpixman-1-dev
                libcairo2-dev gobject-introspection libgirepository1.0-dev python3-gi
                fprintd libpam-fprintd python3-dbus podman "$archive")
        fi
        sudo apt-get install -y "${deps[@]}"
    elif command -v dnf >/dev/null; then
        deps=(bluez usbutils python3)
        if [[ $1 == pair || $1 == full ]]; then deps+=(python3-pip); fi
        if [[ $1 == paired || $1 == full ]]; then deps+=(python3-dbus); fi
        if [[ $1 == fingerprint ]]; then
            deps+=(git curl gcc gcc-c++ meson ninja-build pkgconf-pkg-config glib2-devel
                libgusb-devel libgudev-devel systemd-devel openssl-devel pixman-devel
                cairo-devel gobject-introspection-devel python3-gobject python3-cairo
                fprintd fprintd-pam libfprint python3-dbus podman 7zip policycoreutils-python-utils)
        fi
        sudo dnf install -y "${deps[@]}"
    elif command -v pacman >/dev/null; then
        deps=(bluez bluez-utils usbutils python)
        if [[ $1 == pair || $1 == full ]]; then deps+=(python-pip); fi
        if [[ $1 == paired || $1 == full ]]; then deps+=(dbus-python); fi
        if [[ $1 == fingerprint ]]; then
            deps+=(git curl base-devel meson ninja glib2-devel libgusb libgudev
                systemd openssl pixman cairo gobject-introspection python-gobject
                fprintd libfprint dbus-python podman 7zip)
        fi
        sudo pacman -S --needed "${deps[@]}"
    else
        die "Install the prerequisites in the pairing or fingerprint guide and retry with --skip-packages."
    fi
}

build_driver() {
    local url repo=$1 tmp=$2 address=$3
    step "Downloading and checking Microsoft’s keyboard installer"
    url=https://download.microsoft.com/download/5/c/0/5c026571-161e-4af1-be80-4d214e87fcd8/KeyboardwithFingerprintIDInstaller_64bit_ENG_1.0.162.exe
    curl --fail --location --retry 3 --output "$tmp/keyboard.exe" "$url"
    (cd "$tmp" && echo 'da541fd85bc2acf488828d1795522e858612ed09fc025a4770a1b6792935c453  keyboard.exe' | sha256sum -c -)
    step "Building the matching engine and driver (this can take several minutes)"
    sudo "$repo/fingerprint/build-engine.sh" "$tmp/keyboard.exe"
    git clone --quiet --depth 1 --branch v1.94.100 https://gitlab.freedesktop.org/libfprint/libfprint.git "$tmp/libfprint"
    [[ $(git -C "$tmp/libfprint" rev-parse HEAD) == 80a4b5ec612892c5c056c48dddaa561452cf37ec ]] || die "Unexpected libfprint revision."
    python3 "$repo/fingerprint/prepare-libfprint.py" "$tmp/libfprint"
    meson setup "$tmp/build" "$tmp/libfprint" -Ddoc=false -Dintrospection=true -Dinstalled-tests=false
    ninja -C "$tmp/build" libfprint/libfprint-2.so.2.0.0
    sudo "$repo/fingerprint/install.sh" "$address" "$tmp/build/libfprint/libfprint-2.so.2"
}
