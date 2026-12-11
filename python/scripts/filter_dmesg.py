#!/usr/bin/env python3

import re
import socket
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
import lib.utils

lib.utils.handle_help_arg('Filter dmesg for known warnings')


BT_LE_CODED_PHY = (
    r"Bluetooth: hci0: HCI LE Coded PHY feature bit is set, but its usage is not supported\."
)
AMDGPU_KVM_ERRORS = [
    r"amdgpu [0-9a-f:.]+ \[drm\] Failed to setup vendor infoframe on connector HDMI\-A\-1: \-22",
    r"amdgpu [0-9a-f:.]+ \[drm\] REG_WAIT timeout 1us \* 100000 tries \- optc\d+_disable_crtc line:\d+",
]
AMDGPU_DISCOVERY_ERROR = r"amdgpu [0-9a-f:.]+ invalid ip discovery table id \d+ specified"
SYSTEMD_BPF = [
    'System call bpf cannot be resolved as libseccomp is not available, ignoring: Operation not supported',
]
READ_ALL_WARNINGS = [
    r"ICMPv6: process `read_all' is using deprecated sysctl \(syscall\) net\.ipv6\.neigh\.default\.base_reachable_time \- use net\.ipv6\.neigh\.default\.base_reachable_time_ms instead",
    'NOTICE: Automounting of tracing to debugfs is deprecated and will be removed in 2030',
    'WARNING! power/level is deprecated; use power/control instead',
    r"block [a-z0-9]+: the capability attribute has been deprecated\.",
    r"bdi [0-9a-f:]+ the stable_pages_required attribute has been removed\. Use the stable_writes queue attribute instead\.",
    r"warning: `read_all' uses wireless extensions which will stop working for Wi\-Fi 7 hardware; use nl80211",
]
NVME_WARNINGS = [
    r"block nvme\dn\d: No UUID available providing old NGUID",
    r"nvme nvme\d: missing or invalid SUBNQN field\.",
    r"nvme nvme\d: using unchecked data buffer",
]
ALLOWLIST = {
    'common': [
        # Happens when using Arch's default configuration with LTO enabled
        # because Rust cannot currently be enabled with BTF debug information
        r"Unsupported value for CONFIG_DRM_PANIC_SCREEN \('qr_code'\), falling back to 'user'\.\.\.",
        # Seems benign
        r"s[a-z] [0-9:]+ Power-on or device reset occurred",
        # regulatory.db may not exist, whatever
        r"faux_driver regulatory: Direct firmware load for regulatory\.db failed with error \-2",
        # EFI partition does not get properly unmounted sometimes?
        r"FAT\-fs \([a-z0-9]+\): Volume was not properly unmounted\. Some data may be corrupt\. Please run fsck\.",
        # Expected on certain platforms that do not expose ASPM control via firmware
        r"r8169 [0-9a-f:.]+ can't disable ASPM; OS doesn't have ASPM control",
        # https://git.kernel.org/next/linux-next/c/105ac9873eed996b384f7546444536430b158481
        r"r8169 [0-9a-f:.]+ OS doesn't have ASPM control, disabling ASPM anyway",
        # Occasionally shows up under load
        r"hrtimer: interrupt took \d+ ns",
        # Firmware bug according to intel_epb_restore()?
        "ENERGY_PERF_BIAS: Set to 'normal', was 'performance'",
        # ?
        r'spi-nor spi\d\.\d: supply vcc not found, using dummy regulator',
        # Don't care, I don't use SGX
        r"x86/cpu: SGX disabled or unsupported by BIOS\.",
        # BIOS issue?
        r"hpet_acpi_(add|probe): no address or irqs in _CRS",
        # NVMe firmware issues?
        *NVME_WARNINGS,
        # Don't use IMA
        r"device\-mapper: core: CONFIG_IMA_DISABLE_HTABLE is disabled\. Duplicate IMA measurements will not be recorded in the IMA log\.",
        # Warnings that appear when using read_all to read /sys and /proc
        *READ_ALL_WARNINGS,
        # New warning after https://lore.kernel.org/20260214012702.2368778-12-seanjc@google.com/
        # but don't care because it is expected with all of my test machines
        'virt/tdx: TDX not supported by the host platform',
        # SELinux deprecation notice, nothing we can do
        # https://git.kernel.org/linus/644132a48f4e28a1d949d162160869286f3e75de
        r"wrote to checkreqprot\. This is no longer supported\.",
        # Known warning that occurs with amdgpu and ast
        'pixel format with alpha exposed but blend mode not setup',
    ],
    'aadp': [
        # Benign hardware warning?
        r"gpio-dwapb [A-Z0-9:]+ no IRQ for port0",
        # Expected given KPTI is on by default
        r'arm_spe_pmu arm,spe\-v1: profiling buffer inaccessible\. Try passing "kpti=off" on the kernel command line',
        r"arm_spe_pmu arm,spe\-v1: probe with driver arm_spe_pmu failed with error \-1",
        # BMC is accessed via ipmi_ssif
        r"ipmi_si: Unable to find any System Interface\(s\)",
        # Benign warnings as the drivers probe on another interface (OpenBMC related?)
        r"cdc_subset [0-9|\-|:|.]+ probe with driver cdc_subset failed with error -22",
        r"cdc_ether [0-9|\-|:|.]+ probe with driver cdc_ether failed with error -16",
        r"cdc_ether [0-9|\-|:|.]+ Second interface unclaimable",
        # BTF debug information is disabled because it takes extra time to build
        # and even if it were present, my configuration does not have support for it:
        # https://lore.kernel.org/20250610232418.GA3544567@ax162/
        *SYSTEMD_BPF,
        # PCIe on this machine is wildly unreliable :/
        r"nvme [0-9a-f:.]+ PCIe Bus Error: severity=Correctable(, type=Physical Layer, \(Receiver ID\))?",
        r"nvme [0-9a-f:.]+\s+device \[[0-9a-f:]+\] error status/mask=00000001/0000[0-9a-f]000",
        r"nvme [0-9a-f:.]+\s+\[ 0\] RxErr\s+",
        # Firmware bug, cannot care
        r"arch_timer: \[Firmware Bug\]: VHE\-capable CPU without EL2 virtual timer interrupt",
        # This system does not support ASPM but the PCI core honors r8169's
        # request to force disable it after
        # https://git.kernel.org/linus/2cbfd6c8dcfc9c5539d0ffca22b5609593f93c03
        r"pcieport 0005:00:01\.0: PCIe Bus Error: severity=Uncorrectable \(Non-Fatal\)",
        r"pcieport 0005:00:01\.0:   device \[1def:e111\] error status/mask=00100000/00400000",
        r"pcieport 0005:00:01\.0:   \[20\] UnsupReq          \| Receiver    \| Transaction Layer \(First\)",
        r"pcieport 0005:00:01\.0: AER:   TLP Header: 0x34000000 0x01000010 0x00000000 0x00000000",
    ],
    'ax162': [
        r"i2c_designware AMDI[0-9:]+ Unknown Synopsys component type: 0xf+",
        r"bnxt_en [0-9a-f.:]+ \(unnamed net_device\) \(uninitialized\): Device requests max timeout of \d+ seconds, may trigger hung task watchdog \(kernel default \d+s\)",
    ],
    'asus-intel-core-11700': [
        # This is not a shared client machine and I prefer having SMT on
        'MMIO Stale Data CPU bug present and SMT on, data leak possible',
        # Known early boot violation
        # https://lore.kernel.org/20260913-fixes-verify-rwx-v3-1-5e1d6a08bd02@kernel.org/
        r"CPA detected W\^X violation:",
    ],
    'beelink-amd-ryzen-8745HS': [
        # Happens when using a KVM
        *AMDGPU_KVM_ERRORS,
        # BIOS bugs more than likely, don't care
        r"ACPI BIOS Error \(bug\): Failure creating named object \[\\_SB\.PCI0\.GPP5\.RTL8\._S0W\], AE_ALREADY_EXISTS \(\d+/dswload2\-\d+\)",
        r"ACPI Error: AE_ALREADY_EXISTS, During name lookup/catalog \(\d+/psobject\-\d+\)",
        r"kvm_amd: \[Firmware Bug\]: Cannot enable x2AVIC, AVIC is unsupported",
        # Don't care, I don't use Bluetooth on this machine
        BT_LE_CODED_PHY,
        # Happens on multiple machines but driver probes fine
        AMDGPU_DISCOVERY_ERROR,
    ],
    'beelink-intel-n100': [
        # Holy BIOS issues Batman!
        r"ACPI BIOS Error \(bug\): Could not resolve symbol \[\\_SB\.PC00\.TXHC\.RHUB\.SS0\d\], AE_NOT_FOUND \(\d+/dswload2\-\d+\)",
        r"ACPI Error: AE_NOT_FOUND, During name lookup/catalog \(\d+/psobject\-\d+\)",
        r"ACPI: thermal: \[Firmware Bug\]: No valid trip points!",
        r"resource: resource sanity check: requesting \[mem 0x[0-9a-f]+\-0x[0-9a-f]+\], which spans more than INTC1023:00 \[mem 0x[0-9a-f]+\-0x[0-9a-f]+\]",
        r"resource: resource sanity check: requesting \[mem 0x[0-9a-f]+\-0x[0-9a-f]+\], which spans more than PNP0C02:02 \[mem 0x[0-9a-f]+\-0x[0-9a-f]+\]",
        r"caller (?:generic_core_init|get_primary_reg_base)\+[0-9a-f/x]+ \[intel_pmc_core\] mapping multiple BARs",
        r"caller igen6_probe\+[0-9a-f/x]+ \[igen6_edac\] mapping multiple BARs",
        r"ACPI Warning: \\_SB\.PC00\.CNVW\._DSM: Argument #4 type mismatch \- Found \[Buffer\], ACPI requires \[Package\] \(\d+/nsarguments\-\d+\)",
        r"ACPI Warning: \\_SB\.PC00\.XHCI\.RHUB\.HS10\._DSM: Argument #4 type mismatch \- Found \[Integer\], ACPI requires \[Package\] \(\d+/nsarguments\-\d+\)",
    ],
    'chromebox3': [
        # This machine is riddled with vulnerabilities because it is Kaby Lake, don't care
        r"MDS CPU bug present and SMT on, data leak possible\. See https://www\.kernel\.org/doc/html/latest/admin\-guide/hw\-vuln/mds\.html for more details\.",
        r"MMIO Stale Data CPU bug present and SMT on, data leak possible\. See https://www\.kernel\.org/doc/html/latest/admin\-guide/hw\-vuln/processor_mmio_stale_data\.html for more details\.",
        r"VMSCAPE: SMT on, STIBP is required for full protection\. See https://www\.kernel\.org/doc/html/latest/admin\-guide/hw\-vuln/vmscape\.html for more details\.",
        r"L1TF CPU bug present and SMT on, data leak possible\. See CVE\-2018\-3646 and https://www\.kernel\.org/doc/html/latest/admin\-guide/hw\-vuln/l1tf\.html for details\.",
        # Don't have any USB devices plugged into this machine on the regular
        'usb: port power management may be unreliable',
        # ?
        r"cros\-ec\-cec cros\-ec\-cec\.\d\.auto: CEC notifier not configured for this hardware",
        # Audio configuration problems but don't care because audio is not used on this machine
        r"rt5663 i2c-[0-9A-F:]+ supply (?:a|cp)vdd not found, using dummy regulator",
        r"rt5663 i2c-[0-9A-F:]+ sysclk < 384 x fs, disable i2s asrc",
        r"snd_soc_avs [0-9a-z:.]+ Direct firmware load for intel/avs/hda\-8086280b\-tplg\.bin failed with error \-2",
        r'snd_soc_avs [0-9a-z:.]+ request topology "intel/avs/hda\-8086280b\-tplg\.bin" failed: \-2',
        r"avs_(hdaudio|rt5663) avs_(hdaudio|rt5663)\.\d+\.auto: ASoC: Parent card not yet available, widget card binding deferred",
    ],
    'framework-amd-ryzen-maxplus-395': [
        # Happens when using a KVM
        *AMDGPU_KVM_ERRORS,
        # The Framework Desktop does not have a PS2 port
        "i8042: Can't read CTR while initializing i8042",
        'i8042 i8042: probe with driver i8042 failed with error -5',
        # Don't care, I don't use Bluetooth on this machine
        r"Bluetooth: hci0: HCI Enhanced Setup Synchronous Connection command is advertised, but not supported\.",
        r"btusb [0-9:.-]+: failed to enumerate endpoints",
        # This is expected: https://git.kernel.org/next/linux-next/c/36e258fc97772e1869c07b5f823061654288db51
        r"\[Firmware Bug\]: disabling VPD access \(can't determine size of non\-standard VPD format\)",
        # Happens on multiple machines but driver probes fine
        AMDGPU_DISCOVERY_ERROR,
    ],
    'honeycomb': [
        # Firmware problem?
        r"arm\-smmu arm\-smmu\.\d\.auto: Failed to disable prefetcher for errata workarounds, check SACR\.CACHE_LOCK",
        # ?
        r"fsl-mc dprc\.\d: DMA mask not set",
        # Should not matter for my usage of this machine
        r"ahci NXP[0-9:]+ supply (ahci|phy|target) not found, using dummy regulator",
        # Needs fix upstream from downstream driver?
        r"fsl_mc_dpio dpio\.\d+: unknown SoC version",
        # BTF debug information is disabled because it takes extra time to build
        # and even if it were present, my configuration does not have support for it:
        # https://lore.kernel.org/20250610232418.GA3544567@ax162/
        *SYSTEMD_BPF,
        # ?
        'driver: Idle state 1 target residency too low',
    ],
    'msi-intel-core-10210U': [
        # Older Intel chip vulnerability
        r"MMIO Stale Data CPU bug present and SMT on, data leak possible\. See https://www\.kernel\.org/doc/html/latest/admin\-guide/hw\-vuln/processor_mmio_stale_data\.html for more details\.",
        # Old firmware with no upgrade path likely
        r"msi_ec: Firmware version is not supported: '1551EMS1\.104'",
        # Don't care, I don't use Bluetooth on this machine
        BT_LE_CODED_PHY,
        # Firmware issues, cannot care
        r"ACPI BIOS Error \(bug\): Could not resolve symbol \[\^\^\^RP05\.PEGP\], AE_NOT_FOUND \(\d+/psargs\-\d+\)",
        r"ACPI Error: Aborting method \\_SB\.PCI0\.LPCB\.EC\._QD1 due to previous error \(AE_NOT_FOUND\) \(\d+/psparse\-\d+\)",
        r"ACPI Error: No handler for Region \[VRTC\] \([0-9a-f]+\) \[SystemCMOS\] \(\d+/evregion\-\d+\)",
        r"ACPI Error: Region SystemCMOS \(ID=5\) has no handler \(\d+/exfldio\-\d+\)",
        r"ACPI Error: Aborting method \\_SB\.PCI0\.LPCB\.EC\._Q9A due to previous error \(AE_NOT_EXIST\) \(\d+/psparse\-\d+\)",
        # Known early boot violation
        # https://lore.kernel.org/20260913-fixes-verify-rwx-v3-1-5e1d6a08bd02@kernel.org/
        r"CPA detected W\^X violation:",
    ],
    'thelio-3990X': [
        # ?
        'tsc: Unable to calibrate against PIT',
        'rndis_host [0-9:.-]+ ACM capabilities 06, not really RNDIS?',
        # Firmware issue, cannot care
        r"ACPI BIOS Error \(bug\): Failure creating named object \[\\_SB.I2C[A-Z].[A-Z0-9]+\], AE_ALREADY_EXISTS \(20260930/dswload2-327\)",
        r"ACPI Error: AE_ALREADY_EXISTS, During name lookup/catalog \(20260930/psobject-220\)",
        r"amd_pstate: min_freq\(0\) or max_freq\(0\) or nominal_freq\(0\) value is incorrect",
        r"amd_pstate: Failed to initialize CPU \d+: -22",
        'amd_pstate: failed to register with return -19',
        r"ACPI Warning: SystemIO range [x0-9A-F-]+ conflicts with OpRegion [x0-9A-F-]+ \(\\GSA1\.SMBI\) \(20260930/utaddress-204\)",
        r"snd_hda_intel [0-9a-f:.]+ no codecs found!",
        # Don't have any USB devices plugged into this machine on the regular
        'usb: port power management may be unreliable',
        # Happens on multiple machines but driver probes fine
        AMDGPU_DISCOVERY_ERROR,
        # Don't care, I don't use Bluetooth on this machine
        BT_LE_CODED_PHY,
    ],
}
ANSI_STRIP = re.compile(r'(?:\x1B[@-_]|[\x80-\x9F])[0-?]*[ -/]*[@-~]')

if __name__ == '__main__':
    dmesg_txt = None
    if not sys.stdin.isatty():
        dmesg_txt = sys.stdin.read()

    if (hostname := socket.gethostname()) not in ALLOWLIST:
        lib.utils.print_yellow(f"{hostname} not in ALLOWLIST, exiting...")
        if dmesg_txt:
            print(dmesg_txt, end='')
        sys.exit(0)

    if not dmesg_txt:
        lib.utils.request_root('accessing dmesg')
        dmesg_cmd = ['dmesg', '--color=always', '--level=warn+']
        dmesg_txt = lib.utils.run0(dmesg_cmd, capture_output=True).stdout

    allowlist = ALLOWLIST['common'] + ALLOWLIST[hostname]

    for dmesg_line in dmesg_txt.splitlines():
        escaped_line = ANSI_STRIP.sub('', dmesg_line)
        for regex in allowlist:
            if re.search(regex, escaped_line):
                break
        else:
            print(dmesg_line)
