#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
apply_v15.py — 在 itlwm 源码中应用 V15 隐藏 SSID 修复补丁

原理：
  AirportItlwm 通过 WCL (Wireless Control Layer) 与 macOS 原生 Wi-Fi 菜单对接。
  隐式/自动关联过程中，macOS 发起的 scan 可能带有空的 wcl_scan_ssid，
  导致 ItlIwx.cpp 的 scanActive 分支不带目标 SSID 做定向探测 (Directed Probe)，
  隐藏网络因不广播 SSID 而无法被发现。

  本补丁在 iwx_umac_scan / _v12 / _v14 三处，当检测到：
    - 前台扫描 (!bgscan)
    - 存在未被满足的 Join 请求 (ic_wcl_join_requested)
    - 目标 SSID 非空 (ic_des_esslen != 0)
    - 当前扫描的 SSID 为空或当前为被动扫描
  时，回退到 ic_des_essid 并强制主动定向探测。
  不触碰 DFS / 受限被动信道规则，不升级后台扫描。

用法：
  python3 apply_v15.py <源码根目录>       应用补丁
  python3 apply_v15.py <源码根目录> --check  仅检查，不修改
"""

import sys
from pathlib import Path

TARGET = Path("itlwm/hal_iwx/ItlIwx.cpp")

OLD = """#ifdef AIRPORT_WCL
    scanActive = AirportWCL::scanUsesProbes(ic->ic_wcl_scan_requested,
        ic->ic_wcl_scan_active);
    if (ic->ic_wcl_scan_requested) {
        scanSSIDLength = ic->ic_wcl_scan_ssid_length;
        scanSSID = ic->ic_wcl_scan_ssid;
    }
#endif
"""

NEW = """#ifdef AIRPORT_WCL
    scanActive = AirportWCL::scanUsesProbes(ic->ic_wcl_scan_requested,
        ic->ic_wcl_scan_active);
    if (ic->ic_wcl_scan_requested) {
        scanSSIDLength = ic->ic_wcl_scan_ssid_length;
        scanSSID = ic->ic_wcl_scan_ssid;
    }
    /* V15 hidden-SSID fix: an in-flight WCL join to a hidden network must
     * still issue a directed probe with the desired SSID.  macOS may issue
     * the scan with wcl_scan_requested and an empty ssid while joining; in
     * that case fall back to ic_des_essid (set by joinNetwork) and force an
     * active directed scan.  Restricted / DFS / passive channels are left
     * untouched, and background scans are never upgraded. */
    if (!bgscan && ic->ic_wcl_join_requested && ic->ic_des_esslen != 0 &&
        (scanSSIDLength == 0 || !scanActive)) {
        scanSSIDLength = ic->ic_des_esslen;
        scanSSID = ic->ic_des_essid;
        scanActive = true;
    }
#endif
"""

MARKER = "V15 hidden-SSID fix"


def main():
    if len(sys.argv) < 2:
        print("用法: python3 apply_v15.py <源码根目录> [--check]")
        return 2

    root = Path(sys.argv[1])
    check_only = "--check" in sys.argv
    path = root / TARGET

    if not path.exists():
        print(f"错误: 找不到 {path}")
        return 1

    text = path.read_text(encoding="utf-8", errors="replace")

    already = text.count(MARKER)
    if already:
        print(f"补丁已应用过（找到 {already} 处标记），跳过。")
        return 0

    count = text.count(OLD)
    print(f"找到 {count} 处待补丁代码块（预期 3 处: umac_scan / v12 / v14）")

    if count != 3:
        print("错误: 代码块数量不是 3，源码版本可能不匹配，中止以免改坏文件。")
        return 1

    if check_only:
        print("--check 模式: 不修改文件。")
        return 0

    new_text = text.replace(OLD, NEW)
    path.write_text(new_text, encoding="utf-8")

    verify = path.read_text(encoding="utf-8", errors="replace")
    assert verify.count(MARKER) == 3, "写入后校验失败"
    print("✅ 补丁已应用到 3 处，写入后校验通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
