#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (C) 2022-2023 Nathan Chancellor

import json
import re
import shutil
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
import lib.setup
import lib.utils

MIN_FEDORA_VERSION = 35
MAX_FEDORA_VERSION = 45

machine_is_apple_silicon = False
cpuinfo = Path('/proc/cpuinfo').read_text(encoding='utf-8')
if match := re.search(r"implementer\s+:\s+(\w+)", cpuinfo):
    # https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/arch/arm64/include/asm/cputype.h?h=v6.17-rc4#n62
    machine_is_apple_silicon = match.groups()[0] == '0x61'


def dnf_add_repo(repo_url: str) -> None:
    # config-manager does not support --add-repo with dnf5, which is the
    # default in Fedora 41 now.
    # https://github.com/rpm-software-management/dnf5/issues/1537
    # Done in an agnostic way because this is shared with AlmaLinux.
    if not (dnf_path := shutil.which('dnf')):
        msg = 'dnf not found in PATH?'
        raise RuntimeError(msg)
    if Path(dnf_path).resolve().name.endswith('5'):
        local_dst = Path('/etc/yum.repos.d', repo_url.rsplit('/', 1)[1])
        lib.utils.curl(repo_url, output=local_dst)
    else:
        lib.setup.dnf(['config-manager', '--add-repo', repo_url])


def dnf_install(install_args: lib.utils.PackageSequence) -> None:
    lib.setup.dnf(['install', '-y', *install_args])


def get_fedora_version() -> int:
    return int(lib.utils.get_os_rel_val('VERSION_ID'))


def machine_is_trusted() -> bool:
    return lib.utils.get_hostname() in {'aadp', 'honeycomb', 'mac-studio-m1-max'}


def prechecks() -> None:
    lib.utils.check_root()
    if (fedora_version := get_fedora_version()) not in range(
        MIN_FEDORA_VERSION, MAX_FEDORA_VERSION + 1
    ):
        msg = f"Fedora {fedora_version} is not tested with this script, add support for it if it works."
        raise RuntimeError(msg)


def resize_rootfs() -> None:
    for line in lib.utils.chronic(['df', '-T']).stdout.splitlines():
        if '/dev/mapper/' in line:
            lib.utils.print_green('[+] Ensuring rootfs consumes full space of drive')
            dev_mapper_path, dev_mapper_fs_type = line.split(' ')[0:2]

            # This can fail if it is already resized to max so don't bother
            # checking the return code.
            lib.utils.run(['lvextend', '-l', '+100%FREE', dev_mapper_path], check=False)

            if dev_mapper_fs_type == 'xfs':
                lib.utils.run(['xfs_growfs', dev_mapper_path])

            break


def install_initial_packages() -> None:
    lib.utils.print_green('[+] Updating system')
    lib.setup.dnf(['update', '-y'])

    lib.utils.print_green('[+] Installing initial packages')
    dnf_install(['dnf-plugins-core'])


def install_local_packages(package_names: lib.utils.PackageSequence) -> None:
    packages_dir = Path(lib.setup.get_env_root(), 'bin/packages')

    package_files: list[Path] = []
    for package in package_names:
        package_files += list(packages_dir.glob(f"{package}-*.rpm"))

    dnf_install(package_files)


def install_packages() -> None:
    fedora_version = get_fedora_version()
    packages: list[str] = [
        # administration
        'btop',
        'clean-rpm-gpg-pubkey',
        'ethtool',
        'fastfetch',
        'mosh',
        'opendoas',
        'remove-retired-packages',
        'rpmconf',
        'symlinks',
        'util-linux-user',

        # compression and decompression
        'unzip',
        'zstd',

        # email
        'cyrus-sasl-plain',
        'mutt',

        # env
        'curl',
        'fish',
        'fzf',
        'jq',
        'openssh',
        'python-pip',
        'rsync',
        'stow',
        'tmux',
        'vim',
        'zoxide',

        # git
        'gh',
        'git',
        'git-delta',
        'git-email',

        # mkosi / systemd-nspawn
        'distribution-gpg-keys',
        'patch',
        'polkit',
        'systemd-container',

        # nicer GNU utilities
        'duf',
        'ripgrep',

        # repo
        'python',
    ]  # fmt: off

    if fedora_version < 42:
        packages.append('eza')

    if not lib.setup.is_lxc():
        packages.append('podman')

    if machine_is_trusted():
        packages.append('tailscale')
        # libvirt is not supported on Apple Silicon right now:
        # https://github.com/AsahiLinux/docs/pull/206#issuecomment-3274648383
        if not machine_is_apple_silicon:
            packages.append('@virtualization')

    # Needed to occasionally upgrade the MMC firmware
    if lib.utils.get_hostname() == 'aadp':
        packages.append('ipmitool')

    lib.utils.print_green('[+] Installing packages from Fedora')
    dnf_install(packages)

    # Install local packages
    lib.utils.print_green('[+] Installing local packages')
    local_packages = ('modprobed-db',)
    install_local_packages(local_packages)


def setup_doas(username: str) -> None:
    lib.utils.print_green('[+] Configuring doas')

    # Fedora provides a doas.conf already, just modify it to suit our needs
    doas_conf, conf_txt = lib.utils.path_and_text('/etc/doas.conf')
    if (persist := 'permit persist :wheel') not in conf_txt:
        conf_txt = conf_txt.replace('permit :wheel', persist)

        conf_txt += (
            '\n# Do not require root to put in a password (makes no sense)\npermit nopass root\n'
        )

        # OrbStack sets up passwordless sudo, carry it over to doas
        # If we created a user password, this file will not be set up
        # but we still want this behavior, so check for /mnt/mac as well.
        if Path('/etc/sudoers.d/orbstack').exists() or Path('/mnt/mac').is_dir():
            conf_txt += f'\n# passwordless doas for my user\npermit nopass {username}\n'
        else:
            conf_txt += (
                '\n'
                '# Allow me to update packages without a password (arguments are matched exactly)\n'
                f"permit nopass {username} as root cmd dnf args update\n"
                f"permit nopass {username} as root cmd dnf args update -y\n"
            )

        if lib.setup.is_virtual_machine():
            conf_txt += (
                '\n'
                '# Allow me to passwordlessly reboot and poweroff virtual machine\n'
                f"permit nopass {username} as root cmd poweroff\n"
                f"permit nopass {username} as root cmd systemctl args poweroff\n"
                f"permit nopass {username} as root cmd reboot\n"
                f"permit nopass {username} as root cmd systemctl args reboot\n"
            )

        lib.setup.write_doas_conf(doas_conf, conf_txt)

    # Apply umask value from /etc/login.defs to doas sessions, which mirrors
    # what sudo does
    doas_pam, doas_pam_txt = lib.utils.path_and_text('/etc/pam.d/doas')
    if (pam_umask := 'session    optional     pam_umask.so\n') not in doas_pam_txt:
        with doas_pam.open('a', encoding='utf-8') as file:
            file.write(pam_umask)

    # Remove sudo but set up a symlink for compatibility. Only do this if kdesu
    # is not installed, as it has a dependency on sudo.
    if not lib.setup.is_installed('kf6-kdesu'):
        Path('/etc/dnf/protected.d/sudo.conf').unlink(missing_ok=True)
        # https://src.fedoraproject.org/rpms/sudo/c/770b8e2647c61512b8508c61bb3a55318f31d9b1
        Path('/usr/share/dnf5/libdnf.conf.d/protect-sudo.conf').unlink(missing_ok=True)
        lib.setup.remove_if_installed('sudo')
        lib.setup.setup_sudo_symlink()


def setup_kernel_args() -> None:
    args: list[str]
    if lib.utils.get_hostname() == 'honeycomb':
        # Until firmware supports new IORT RMR patches
        args = ['arm-smmu.disable_bypass=0', 'iommu.passthrough=1']
    else:
        return

    lib.utils.print_green('[+] Setting up kernel command line')
    grubby_cmd = ['grubby', '--args', ' '.join(args), '--update-kernel', 'ALL']
    lib.utils.run(grubby_cmd)


def setup_libvirt(username: str) -> None:
    if not lib.setup.is_installed('virt-install'):
        return

    lib.setup.setup_libvirt(username)


def setup_rpm_mirror(recreate=False) -> None:
    if lib.utils.local_mirror_is_available():
        lib.utils.print_green('[+] Using local mirror')
        mirror_url = f"http://{lib.utils.LOCAL_MIRROR_IP}:50002/linux"
        base_repo = '00-hetzner-mirror.repo'
    elif lib.utils.address_is_reachable('mirror.hetzner.com'):
        lib.utils.print_green('[+] Using internal Hetzner mirror')
        mirror_url = 'https://mirror.hetzner.com/fedora'
        base_repo = '00-hetzner-mirror.repo'
    else:
        lib.utils.print_yellow('[-] No special mirror available, skipping override creation...')
        return

    if (override_repo := Path('/etc/dnf/repos.override.d', base_repo)).exists():
        if recreate:
            override_repo.unlink()
        else:
            lib.utils.print_yellow(f"[+] {override_repo} already exists, skipping...")
            return

    repoinfo_json = json.loads(
        lib.utils.chronic(['dnf', '-qy', 'repoinfo', '--json', 'fedora*']).stdout
    )
    repos = [
        item['id'] for item in repoinfo_json if 'cisco' not in item['id'] and not item['base_url']
    ]

    repo_urls = {
        'fedora': 'releases/$releasever/Everything/$basearch/os',
        'rawhide': 'development/rawhide/Everything/$basearch/os',
        'updates': 'updates/$releasever/Everything/$basearch',
    }

    override_parts = []
    for repo in repos:
        if not (baseurl := repo_urls.get(repo)):
            msg = f"Cannot handle mirroring repository ('{repo}')!"
            raise RuntimeError(msg)
        override_parts.append(f"""\
[{repo}]
baseurl={mirror_url}/{baseurl}/
metalink=""")

    override_repo.parent.mkdir(exist_ok=True, parents=True)
    override_repo.write_text('\n'.join(override_parts) + '\n', encoding='utf-8')


def setup_modprobe_d() -> None:
    if not machine_is_apple_silicon:
        return

    # Disable Wi-Fi driver on Mac Studio because it spams dmesg and I only use
    # the ethernet port on it
    lib.utils.print_green('[+] Disabling Wi-Fi driver')
    (no_wifi_conf := Path('/etc/modprobe.d/nathan-no-wifi.conf')).parent.mkdir(exist_ok=True)
    no_wifi_conf.write_text('blacklist brcmfmac\n', encoding='utf-8')


def setup_mosh() -> None:
    if not shutil.which('firewall-cmd'):
        return

    lib.utils.print_green('[+] Adjusting firewall for mosh')
    lib.utils.run(['firewall-cmd', '--add-port=60000-61000/udp', '--permanent'])
    lib.utils.run(['firewall-cmd', '--reload'])


def setup_repos() -> None:
    lib.utils.print_green('[+] Setting up gh repo')
    dnf_add_repo('https://cli.github.com/packages/rpm/gh-cli.repo')

    if machine_is_trusted():
        lib.utils.print_green('[+] Setting up tailscale repo')
        dnf_add_repo('https://pkgs.tailscale.com/stable/fedora/tailscale.repo')


if __name__ == '__main__':
    user = lib.setup.get_user()

    prechecks()
    resize_rootfs()
    setup_rpm_mirror()
    install_initial_packages()
    setup_repos()
    install_packages()
    setup_doas(user)
    setup_kernel_args()
    setup_libvirt(user)
    setup_modprobe_d()
    setup_mosh()
    # My Mac Studio is run headlessly but uses a desktop version of Asahi
    # Fedora Remix for easier management. Disable suspend so it is always
    # accessible.
    if machine_is_apple_silicon:
        lib.setup.disable_suspend()
    elif machine_is_trusted():
        # These machines test upstream kernels, which cause abrtd to fail
        lib.utils.run(['systemctl', 'mask', 'abrtd.service'])
    lib.setup.configure_trusted_networking()
    lib.setup.enable_tailscale()
    lib.setup.chsh_fish(user)
    lib.setup.clone_env(user)
    lib.setup.setup_initial_fish_config(user)
    lib.setup.setup_ssh_agent(user)
    lib.setup.setup_ssh_authorized_keys(user)
    lib.setup.setup_sshd()
    lib.setup.setup_virtiofs_automount()
