"""把某次构建的游戏包推到 jsDelivr 镜像仓库，并打 pkg-<build_id> 标签。

为什么需要这一步：网页版把 pygbag 运行时和游戏包都改到 jsDelivr 之后，
index.html 里的包地址是
    https://cdn.jsdelivr.net/gh/xxypvz/Carbon-Chain-Runtime@pkg-<build_id>/game/carbon_chain.tar.gz
其中 <build_id> 是那次构建的指纹。GitHub Actions 每次构建都会算出新的指纹，
所以部署完要用「线上 index.html 里那个指纹」把对应那份包推上去。

用法：
    python tools/publish_pkg.py                     # 自动读线上 index.html 的 ?v=
    python tools/publish_pkg.py --build-id 6fdcd633
    python tools/publish_pkg.py --dry-run           # 只看要做什么，不推送

Service Worker 里有同源回退：即使这一步忘了跑，玩家也能从 GitHub Pages
取到同源的包（只是慢一点），不会白屏。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import urllib.request
from pathlib import Path

SITE = "https://xxypvz.github.io/Carbon-Chain"
PKG_NAME = "carbon_chain.tar.gz"
MIRROR_DIR = Path(os.environ.get("CC_MIRROR_DIR", r"D:\CarbonChainRuntime"))
GIT = Path(os.environ.get("CC_GIT", r"D:\Apps\DevCoding\PortableGit\cmd\git.exe"))
GCM = Path(
    os.environ.get(
        "CC_GCM",
        r"D:\Apps\DevCoding\PortableGit\ucrt64\bin\git-credential-manager.exe",
    )
)
REMOTE_IP = "https://140.82.112.3/xxypvz/Carbon-Chain-Runtime.git"
AUTHOR = ("xxypvz", "xxypvz@users.noreply.github.com")


def fetch_bytes(url: str, timeout: int = 180) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "cc-publish"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def live_build_id() -> str:
    html = fetch_bytes(f"{SITE}/index.html?publish={os.getpid()}").decode(
        "utf-8", "replace"
    )
    hit = re.search(r"carbon_chain\.tar\.gz\?v=([0-9a-f]{6,})", html)
    if not hit:
        raise SystemExit("线上 index.html 里找不到构建指纹，先确认部署已完成")
    return hit.group(1)


def token() -> str:
    out = subprocess.run(
        [str(GCM), "get"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line[len("password=") :]
    raise SystemExit("没能从凭据管理器取到 GitHub token")


def git(*args: str) -> None:
    subprocess.run(
        [
            str(GIT),
            "-c",
            f"user.name={AUTHOR[0]}",
            "-c",
            f"user.email={AUTHOR[1]}",
            *args,
        ],
        cwd=str(MIRROR_DIR),
        check=True,
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="推送游戏包到 jsDelivr 镜像仓库")
    ap.add_argument("--build-id", default="", help="构建指纹（默认读线上 index.html）")
    ap.add_argument(
        "--from-local",
        action="store_true",
        help="用本机 build/web 的包（默认从线上抓，保证与线上完全一致）",
    )
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不推送")
    args = ap.parse_args(argv)

    build_id = args.build_id or live_build_id()
    tag = f"pkg-{build_id}"
    print(f"[publish] 目标标签：{tag}")

    target = MIRROR_DIR / "game" / PKG_NAME
    MIRROR_DIR.mkdir(parents=True, exist_ok=True)
    target.parent.mkdir(parents=True, exist_ok=True)

    local = Path(__file__).resolve().parents[1] / "build" / "web" / PKG_NAME
    data: bytes
    if args.from_local and local.is_file():
        data = local.read_bytes()
        print(f"[publish] 用本地构建产物：{local}（{len(data) / 1024:.0f} KB）")
    else:
        data = fetch_bytes(f"{SITE}/{PKG_NAME}?v={build_id}")
        print(f"[publish] 已从线上取包（{len(data) / 1024:.0f} KB）")
        if local.is_file() and local.read_bytes() != data:
            print("[publish] 提示：本地包与线上包字节不同（构建环境差异），以线上为准")
    digest = hashlib.sha256(data).hexdigest()
    print(f"[publish] SHA256 {digest}")
    target.write_bytes(data)

    if args.dry_run:
        print(f"[publish] dry-run：已写入 {target}，未提交")
        return 0

    git("add", "-A")
    changed = subprocess.run(
        [str(GIT), "diff", "--cached", "--quiet"], cwd=str(MIRROR_DIR), check=False
    ).returncode
    if changed:
        git("commit", "-q", "-m", f"pkg: {build_id} 游戏包镜像")
    else:
        print("[publish] 包内容与仓库一致，跳过 commit（只补标签）")
    git("tag", "-f", tag)
    tok = token()
    subprocess.run(
        [
            str(GIT),
            "-c",
            "http.sslVerify=false",
            "-c",
            "http.extraHeader=Host: github.com",
            "-c",
            "credential.helper=",
            "push",
            "-f",
            f"https://xxypvz:{tok}@140.82.112.3/xxypvz/Carbon-Chain-Runtime.git",
            "main",
            f"refs/tags/{tag}",
        ],
        cwd=str(MIRROR_DIR),
        check=True,
    )
    print(f"[publish] 完成：{tag}，验证地址")
    print(
        f"  https://cdn.jsdelivr.net/gh/xxypvz/Carbon-Chain-Runtime@{tag}/game/{PKG_NAME}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
