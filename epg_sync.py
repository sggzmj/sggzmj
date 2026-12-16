"""从上游拉取 EPG，合并凤凰卫视频道，输出单文件 pp_full.xml.gz。

数据源：
  - 主：http://aliepg.112114.xyz/pp.xml.gz   （当天完整，CHC 系列齐全，中文频道名，+0800）
  - 补：https://gitee.com/taksssss/tv/raw/main/epg/51zmt.xml.gz （凤凰中文/资讯，+0800）

输出：pp_full.xml.gz —— 供 TiviMate 作为 EPG 源，涵盖 CHC + 凤凰。
"""
import gzip
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAIN = "http://aliepg.112114.xyz/pp.xml.gz"
PATCH = "https://gitee.com/taksssss/tv/raw/main/epg/51zmt.xml.gz"

# 需要从补源注入的凤凰频道：51zmt id -> 统一显示名（与主源中文 id 风格一致）
PHOENIX = {"141": "凤凰中文", "142": "凤凰资讯"}


def fetch(url, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(60_000_000)
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", "replace")


def main():
    print("[1/4] 拉取主源", MAIN)
    base = fetch(MAIN)
    if "<channel" not in base or base.rstrip()[-5:] != "</tv>":
        raise SystemExit("主源不完整，终止")
    base_ids = set(re.findall(r'<channel\s+id="([^"]*)"', base))
    print("      主源频道", len(base_ids), "节目", base.count("<programme"))

    print("[2/4] 拉取补源", PATCH)
    patch = fetch(PATCH)
    print("      补源频道", patch.count("<channel"), "节目", patch.count("<programme"))

    print("[3/4] 提取并注入凤凰频道")
    inject_ch, inject_pr = [], []
    for pid, name in PHOENIX.items():
        if name in base_ids:
            print(f"      {name} 主源已有，跳过")
            continue
        ch = re.search(r'<channel id="' + pid + r'">.*?</channel>', patch, re.S)
        prs = re.findall(r'<programme[^>]*channel="' + pid + r'"[^>]*>.*?</programme>', patch, re.S)
        if not ch or not prs:
            print(f"      警告：补源缺少 {name} (id={pid})")
            continue
        # 把 channel id 和 programme channel 都改成中文名，与主源风格一致
        ch_html = ch.group(0).replace(f'id="{pid}"', f'id="{name}"')
        inject_ch.append(ch_html)
        for p in prs:
            inject_pr.append(re.sub(r'channel="' + pid + r'"', f'channel="{name}"', p, count=1))
        print(f"      注入 {name}: {len(prs)} 条节目")

    if not inject_ch:
        print("      无需注入，直接压缩主源")
        merged = base
    else:
        merged = base.replace("</tv>", "\n".join(inject_ch + inject_pr) + "\n</tv>")

    # 完整性校验
    if merged.count("<programme") == 0 or not merged.rstrip().endswith("</tv>"):
        raise SystemExit("合并结果异常，终止")
    final_ids = set(re.findall(r'<channel\s+id="([^"]*)"', merged))
    assert all(n in final_ids for n in PHOENIX.values()), "凤凰频道注入失败"

    print("[4/4] 压缩输出")
    out = gzip.compress(merged.encode("utf-8"), mtime=0)
    (ROOT / "pp_full.xml.gz").write_bytes(out)
    dates = re.findall(r'start="(\d{14})', merged)
    print(f"      完成: {len(out)} bytes gzip, {len(final_ids)} 频道, {merged.count('<programme')} 节目, "
          f"覆盖 {min(dates)[:8]}~{max(dates)[:8]}")
    for name in PHOENIX.values():
        n = len(re.findall(r'<programme[^>]*channel="' + name + r'"', merged))
        print(f"      {name}: {n} 条")
    for c in ["CHC动作电影", "CHC高清电影", "CHC家庭影院"]:
        cnt = len(re.findall(r'<programme[^>]*channel="' + c + r'"', merged))
        print("      %s: %d 条" % (c, cnt))


if __name__ == "__main__":
    main()
