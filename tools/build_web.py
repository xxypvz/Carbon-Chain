"""《碳链》网页版构建脚本：字体子集化 → pygbag 打包 → 自托管 CDN → 后处理 index.html。

用法（在项目根目录）：
    python tools/build_web.py                 # 可用 .venv 里的 python.exe 运行
    python tools/build_web.py --relay-url wss://relay.example.com/ws
    python tools/build_web.py --no-self-host-cdn   # 回退到远程 CDN 运行时

产物输出到 build/web/（index.html、favicon.png、carbon_chain.apk/.tar.gz、
cc_net.js、cc_input_v2.js、cdn/、.nojekyll），可直接交给 GitHub Pages 或任意静态服务器。
自托管 CDN（build/web/cdn/，约 5 MB）由本脚本下载并缓存到 build/cdn-cache/，
首次加载无需再访问外网 GitHub Pages；下载失败时自动回退远程 CDN。
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
ASSETS_DIR = ROOT / "assets"
FONT_DIR = ASSETS_DIR / "fonts"
BUILD_ROOT = ROOT / "build"
STAGE_DIR = BUILD_ROOT / "carbon_chain"
OUT_DIR = BUILD_ROOT / "web"
ICON_PATH = BUILD_ROOT / "favicon.png"
APP_NAME = "carbon_chain"
APP_TITLE = "《碳链》Carbon Chain"
# 免服务器的公共 MQTT 中继（cc_net.js 见到 /mqtt 路径即切 MQTT 传输）
DEFAULT_MQTT_RELAY = "wss://broker.emqx.io:8084/mqtt"
FONT_NAMES = ("NotoSansSC-Regular.otf", "NotoSansSC-Bold.otf")

EXTRA_CHARS = (
    "，。、：；！？（）《》【】“”‘’…—·～＋－×÷°±→←↑↓↔⇌●○◆◇★☆✓✗⚠▲▼◀▶" "①②③④⑤⑥⑦⑧⑨⑩℃№"
)

# 自托管 CDN：镜像 pygbag 0.9.3 运行时与 pep0723 的 pygame-ce 轮子到 build/web/cdn/
CDN_BASE = "https://pygame-web.github.io/cdn/"
PYGBAG_VERSION = "0.9.3"
PY_ABI = "cp312"
PY_API = "wasm32_bi_emscripten"
CDN_MIRROR_FILES = (
    f"{PYGBAG_VERSION}/pythons.js",
    f"{PYGBAG_VERSION}/cpythonrc.py",
    f"{PYGBAG_VERSION}/cpython312/main.js",
    f"{PYGBAG_VERSION}/cpython312/main.data",
    f"{PYGBAG_VERSION}/cpython312/main.wasm",
    f"{PYGBAG_VERSION}/empty.ogg",
    f"{PYGBAG_VERSION}/empty.html",
    f"index-{PYGBAG_VERSION}-{PY_ABI}.json",
)
CDN_CACHE_DIR = BUILD_ROOT / "cdn-cache"

# jsDelivr 镜像基址（末尾带 /）：把 pygbag 运行时改到国内访问速度稳定的公共 CDN，
# 手机/公网首访不再从 GitHub Pages 跨境慢速下载（实测 30 KB/s → 0.8~1.1 MB/s）。
# 必须用 tag 或 commit 引用：jsDelivr 对 @main 分支实测 404，只有 sha/tag 可靠。
# 传空串则回到同源 cdn/（镜像不可用时用 --cdn-base "" 重建即可回退）。
# 主域名用国内 jsDelivr 镜像 cdn.jsdmirror.com：实测同一份 main.js（830 KB）
# 1162 KB/s，onmicrosoft 416、fastly 281、testingcf 141，而 cdn.jsdelivr.net
# 在国内校园网被 SSL 阻断（0/3，ERR_CONNECTION_RESET）——会出现"停在 0% 不动"。
CDN_MIRROR_BASE = (
    "https://cdn.jsdmirror.com/gh/xxypvz/Carbon-Chain-Runtime@v0.9.3-r1/cdn/"
)

# 备用域名（同路径）：pythons.js 加载失败时按顺序重载，全挂了回同源 cdn/。
# 顺序按国内实测吞吐排；cdn.jsdelivr.net 留在最后（海外网络下它本身最快）。
CDN_FALLBACK_HOSTS = (
    "jsd.onmicrosoft.cn",
    "fastly.jsdelivr.net",
    "testingcf.jsdelivr.net",
    "cdn.jsdelivr.net",
)

# 游戏包镜像：每次构建的包各不相同，所以路径里带构建指纹、按 tag 精确命中
# （tag 不可变，jsDelivr 不会返回上一版；@branch 有缓存延迟，不能用来发新包）。
# 每次部署后要把该指纹的包推到镜像仓库并打 pkg-<指纹> 标签，见 tools/publish_pkg.py。
# 镜像暂时取不到时，Service Worker 会回退到同源 carbon_chain.tar.gz。
PKG_MIRROR_BASE = (
    "https://cdn.jsdmirror.com/gh/xxypvz/Carbon-Chain-Runtime@pkg-{build_id}/game/"
)

VIEWPORT_META = (
    '<meta name="viewport" content="width=device-width, initial-scale=1.0, '
    'maximum-scale=1.0, user-scalable=no, viewport-fit=cover">'
)


def web_version() -> str:
    """带缓存戳的静态资源版本号：改脚本后手机不会继续用旧缓存。"""
    digest = hashlib.sha1()
    for name in ("cc_net.js", "cc_input_v2.js", "sw.js"):
        path = WEB_DIR / name
        try:
            digest.update(path.read_bytes())
        except OSError:
            continue
    return digest.hexdigest()[:8]


def build_version(pygbag_out: Path) -> str:
    """构建指纹：网页脚本或游戏包任一变化都会换号。

    游戏包 URL 带上它（carbon_chain.tar.gz?v=xxxx），Service Worker 的
    缓存键随之失效，玩家更新后不会读到上一版的旧包。
    """
    digest = hashlib.sha1()
    digest.update(web_version().encode("ascii"))
    for name in ("carbon_chain.apk", "carbon_chain.tar.gz"):
        path = pygbag_out / name
        try:
            digest.update(path.read_bytes())
        except OSError:
            digest.update(name.encode("ascii"))
    return digest.hexdigest()[:8]


WEB_STYLE = """<style id="cc-web-style">
html, body { margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden;
  /* 画布按比例居中，两侧多出来的边用游戏同款暗紫 + 星点，避免"黑框"割裂感 */
  background-color: #120f1b !important;
  background-image:
    radial-gradient(circle at 18% 22%, #78aaff29 0 1.2px, #0000 2px),
    radial-gradient(circle at 68% 38%, #8cd2e621 0 1px, #0000 2px),
    radial-gradient(circle at 34% 74%, #96beff1f 0 1.3px, #0000 2px),
    radial-gradient(circle at 82% 82%, #beaaff1c 0 1px, #0000 2px),
    radial-gradient(circle at 50% 45%, #241d33 0%, #120f1b 68%) !important;
  background-size: 220px 220px, 300px 300px, 260px 260px, 340px 340px,
    100% 100% !important;
  background-repeat: repeat, repeat, repeat, repeat, no-repeat !important;
  overscroll-behavior: none; touch-action: none;
  -webkit-user-select: none; user-select: none;
  -webkit-tap-highlight-color: transparent; }
body { position: fixed; inset: 0; }
canvas.emscripten { touch-action: none; display: block !important;
  margin: 0 !important; }
/* 真正出画的是 #canvas（SDL 的 2D 渲染画布）。pygbag 每帧会重写它的内联样式，
   所以不跟它抢：把画布塞进 #cc-stage 这个我们自己的容器里，缩放容器而不是画布。 */
#cc-stage { position: fixed !important; left: 50% !important; top: 50% !important;
  transform-origin: center center !important; overflow: hidden !important;
  z-index: 3 !important; background: transparent !important;
  visibility: hidden !important; }
#cc-stage canvas { position: static !important; inset: auto !important;
  left: auto !important; top: auto !important; margin: 0 !important;
  width: 100% !important; height: 100% !important; max-width: none !important;
  max-height: none !important; transform: none !important;
  visibility: visible !important; }
#canvas3d { display: none !important; }
body.cc-running { display: flex; align-items: center; justify-content: center; }
#infobox { background: rgba(10, 18, 32, 0.94) !important; color: #e8f2ff !important;
  border: 1px solid #3d7ab8; border-radius: 14px; max-width: 86vw; text-align: center;
  font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif; }
#cc-splash { position: fixed; inset: 0; z-index: 1000000; display: flex;
  flex-direction: column; align-items: center; justify-content: center; gap: 14px;
  background: radial-gradient(circle at 50% 35%, #16283f 0%, #0a1220 72%);
  color: #e8f2ff; transition: opacity 0.35s ease; pointer-events: none;
  font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif; }
#cc-splash.cc-hide { opacity: 0; pointer-events: none; }
#cc-splash .cc-logo { font-size: clamp(34px, 8vw, 64px); font-weight: 800;
  letter-spacing: 0.08em; color: #7fd8ff;
  text-shadow: 0 0 24px rgba(96, 196, 255, 0.45); }
#cc-splash .cc-sub { font-size: clamp(13px, 3vw, 18px); color: #9fb6cf;
  letter-spacing: 0.14em; }
#cc-splash .cc-bar { width: min(280px, 62vw); height: 8px; border-radius: 4px;
  background: #16283f; overflow: hidden; }
#cc-splash .cc-bar i { display: block; height: 100%; width: 0%;
  background: linear-gradient(90deg, #3fa6ff, #8be6c0); transition: width 0.2s ease; }
#cc-splash .cc-status { font-size: clamp(12px, 2.8vw, 15px); color: #c6d8ec;
  min-height: 1.4em; text-align: center; padding: 0 18px; }
#cc-splash.cc-ready .cc-status { color: #ffe08a; font-weight: 700; }
#cc-splash .cc-hint { font-size: clamp(11px, 2.4vw, 13px); color: #8fa6c0;
  text-align: center; padding: 0 22px; max-width: 640px; }
#cc-splash .cc-pct { font-size: clamp(11px, 2.2vw, 12px); color: #7d93ad;
  min-height: 1.2em; text-align: center; }
#cc-splash.cc-starting .cc-bar i { animation: ccFlow 1.05s ease-in-out infinite; }
#cc-splash.cc-starting .cc-logo { animation: ccPulse 1.6s ease-in-out infinite; }
@keyframes ccFlow { 0%, 100% { opacity: 0.4; } 50% { opacity: 1; } }
@keyframes ccPulse { 0%, 100% { opacity: 0.82; } 50% { opacity: 1; } }
/* 下载已完成、正在编译 WASM 时的底部轻提示：不挡画面、不吃点击 */
#cc-bootnote { position: fixed; left: 50%; transform: translateX(-50%);
  bottom: calc(14px + env(safe-area-inset-bottom)); z-index: 1000001; display: none;
  padding: 8px 16px; border-radius: 18px; background: rgba(10, 18, 32, 0.88);
  border: 1px solid #3d7ab8; color: #cfe4ff; pointer-events: none;
  font-size: clamp(11px, 2.6vw, 13px); max-width: 92vw; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis;
  font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif; }
#cc-tap { position: fixed; left: 50%; top: 50%; transform: translate(-50%, -50%);
  z-index: 1000001; display: none; padding: 14px 26px; border-radius: 28px;
  background: rgba(10, 18, 32, 0.9); border: 1px solid #3d7ab8; color: #ffe08a;
  font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif;
  font-size: clamp(15px, 4vw, 20px); font-weight: 700; pointer-events: none;
  white-space: nowrap; }
#cc-rotate { position: fixed; left: 50%; bottom: 18px; transform: translateX(-50%);
  z-index: 1000001; display: none; padding: 10px 18px; border-radius: 22px;
  background: rgba(10, 18, 32, 0.92); border: 1px solid #3d7ab8; color: #e8f2ff;
  font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif;
  font-size: 14px; pointer-events: none; white-space: nowrap; }
@media (orientation: portrait) and (max-width: 900px) { #cc-rotate { display: block; } }
#cc-fullscreen { position: fixed; top: calc(8px + env(safe-area-inset-top));
  right: calc(8px + env(safe-area-inset-right)); z-index: 1000002; padding: 5px 11px;
  border-radius: 15px; background: rgba(10, 18, 32, 0.55);
  border: 1px solid rgba(140, 196, 246, 0.42); color: #dcecff; display: none;
  font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif;
  font-size: 12px; cursor: pointer; opacity: 0.92;
  transition: opacity 0.3s ease, background 0.2s ease; }
#cc-fullscreen { display: none; }
/* 静止 2.6 秒后自动变淡：对局右上角有温度条，按钮常亮会挡住读数 */
#cc-fullscreen.cc-faded { opacity: 0.14; }
#cc-fullscreen:hover, #cc-fullscreen:focus, #cc-fullscreen.cc-faded:hover {
  opacity: 1; background: rgba(10, 18, 32, 0.85); }
</style>"""

BODY_HTML = """<div id="cc-splash">
  <div class="cc-logo">碳链</div>
  <div class="cc-sub">CARBON CHAIN · 化学主题贪吃蛇</div>
  <div class="cc-bar"><i id="cc-bar-fill"></i></div>
  <div class="cc-status" id="cc-status-text">正在初始化…</div>
  <div class="cc-pct" id="cc-pct-text"></div>
  <div class="cc-hint" id="cc-hint-text">
    首次进入要下载运行环境（约 11 MB，手机约 30–60 秒），下完就留在本机，之后几秒即开
  </div>
</div>
<div id="cc-rotate">建议横屏游玩：旋转手机可获得更宽视野</div>
<div id="cc-tap">点击屏幕进入游戏</div>
<div id="cc-bootnote"></div>
<button id="cc-fullscreen" type="button">全屏</button>"""

BODY_SCRIPT = """<script id="cc-web-boot">
(function () {
  "use strict";
  var splash = document.getElementById("cc-splash");
  var statusEl = document.getElementById("cc-status-text");
  var barEl = document.getElementById("cc-bar-fill");
  var pctEl = document.getElementById("cc-pct-text");
  var hintEl = document.getElementById("cc-hint-text");
  var fsBtn = document.getElementById("cc-fullscreen");
  var noteEl = document.getElementById("cc-bootnote");
  var started = false;
  var seenBox = false;
  var bootClicked = false;
  var userClickAt = 0;
  var bootWaitStart = 0;

  window.ccMarkReady = function () {
    window.__ccReady = true;
  };
  // 给 Python 读窗口尺寸用（pygbag 的 platform.window 只暴露 DOM 白名单）
  window.ccViewportWidth = function () { return window.innerWidth || 0; };
  window.ccViewportHeight = function () { return window.innerHeight || 0; };
  // 画布真实像素：SDL 建好画布后才是鼠标坐标的对齐基准（未就绪返回 0）
  window.ccCanvasWidth = function () {
    var c = document.getElementById("canvas") || document.querySelector("canvas");
    return (c && c.width) || 0;
  };
  window.ccCanvasHeight = function () {
    var c = document.getElementById("canvas") || document.querySelector("canvas");
    return (c && c.height) || 0;
  };

  document.addEventListener("contextmenu", function (e) { e.preventDefault(); });
  document.addEventListener("gesturestart", function (e) { e.preventDefault(); });

  function setStatus(text, ratio) {
    if (text && statusEl) { statusEl.textContent = text; }
    if (pctEl && typeof ratio === "number") {
      pctEl.textContent = Math.max(0, Math.min(100, Math.round(ratio * 100))) + "%";
    }
    if (typeof ratio === "number" && barEl) {
      var pct = Math.max(0, Math.min(100, Math.round(ratio * 100)));
      barEl.style.width = pct + "%";
    }
  }
  function setNote(text) {
    if (!noteEl) { return; }
    noteEl.textContent = text;
    noteEl.style.display = "block";
  }
  function hideNote() {
    if (noteEl) { noteEl.style.display = "none"; }
  }
  function finish() {
    if (started) { return; }
    started = true;
    document.body.classList.add("cc-running");
    var tap = document.getElementById("cc-tap");
    if (tap) { tap.style.display = "none"; }
    hideNote();
    // 全屏按钮只在进入游戏后出现：启动期右上角不该有可点的东西
    if (fsBtn && fsBtn.getAttribute("data-cc-fs") === "1") {
      fsBtn.style.display = "block";
      if (window.ccFsWake) { window.ccFsWake(); }
    }
    if (splash) {
      splash.classList.add("cc-hide");
      setTimeout(function () {
        if (splash) { splash.style.display = "none"; }
      }, 420);
    }
  }
  function hideSplash(showTap) {
    // 让开时要"立刻消失"：编译期 JS 主线程被 WASM 占满，0.35 秒的淡出动画
    // 和 420ms 的 setTimeout 都会被推迟，半透明的启动页会一直叠在 pygbag 的
    // "Loading..." 框上，看起来像两层字。
    if (splash) {
      splash.classList.add("cc-hide");
      splash.style.display = "none";
    }
    var tap = document.getElementById("cc-tap");
    if (tap) { tap.style.display = showTap ? "block" : "none"; }
  }
  // 逻辑画布尺寸由 Python 决定（固定 1280 宽 + 屏幕比例的高度），页面只负责
  // 把 canvas 等比缩放到窗口里。缩放不改布局盒尺寸，所以浏览器算出的鼠标坐标
  // 天然就是逻辑坐标——这正是"点了不准"的根治办法。
  var ccLogical = { w: 1280, h: 800 };
  function gameCanvas() {
    // 找"真正在出画"的那块：面积最大、可见的 canvas（#canvas3d 是 pygbag 的
    // 备用缓冲，我们不碰）。早期还是 1×1 占位时也返回它，先把容器铺好。
    var list = document.querySelectorAll("canvas");
    var best = null;
    var bestArea = -1;
    for (var i = 0; i < list.length; i++) {
      var c = list[i];
      if (c.id === "canvas3d") { continue; }
      var cs = window.getComputedStyle(c);
      if (cs.display === "none") { continue; }
      var area = (c.width || 0) * (c.height || 0);
      if (area > bestArea) { bestArea = area; best = c; }
    }
    return best || document.getElementById("canvas");
  }
  // 把画布搬进 #cc-stage 这层容器：pygbag 会不停重写画布自身的内联样式，
  // 缩放容器就不会被它抢回去。
  function ensureStage(c) {
    var stage = document.getElementById("cc-stage");
    if (!stage) {
      stage = document.createElement("div");
      stage.id = "cc-stage";
      document.body.appendChild(stage);
    }
    if (c && c.parentNode !== stage) { stage.appendChild(c); }
    return stage;
  }
  function fitCanvas() {
    var c = gameCanvas();
    if (!c) { return; }
    var bw = ccLogical.w;
    var bh = ccLogical.h;
    if (!(bw > 0 && bh > 0)) { return; }
    var stage = ensureStage(c);
    var vw = window.innerWidth;
    var vh = window.innerHeight;
    var k = Math.min(vw / bw, vh / bh);
    if (!isFinite(k) || k <= 0) { return; }
    stage.style.setProperty("width", bw + "px", "important");
    stage.style.setProperty("height", bh + "px", "important");
    stage.style.setProperty(
      "transform",
      "translate(-50%, -50%) scale(" + k.toFixed(4) + ")",
      "important"
    );
    stage.style.setProperty("visibility", "visible", "important");
    window.__ccScale = k;
  }
  window.ccSetLogical = function (w, h) {
    if (w > 0 && h > 0) { ccLogical = { w: w, h: h }; }
    fitCanvas();
  };
  window.addEventListener("resize", fitCanvas);
  window.addEventListener("orientationchange", function () {
    setTimeout(fitCanvas, 260);
  });
  setInterval(fitCanvas, 800);

  // 预热运行时：自己把 .gz 拉下来、解压、按 Service Worker 的缓存键写进 CacheStorage。
  // 这样做有两个好处：
  //   ① 进度条是真实字节数（pygbag 自己的 #progress 长期停在 0%，看着就像死机）；
  //   ② SW 之后 cache.match 直接命中，不会再多下一份。
  var ccLoaded = 0;
  var ccTotal = 0;
  var ccT0 = 0;
  var ccHits = 0;
  function ccMb(n) { return (n / 1048576).toFixed(1) + " MB"; }
  function ccEta(secs) {
    if (secs >= 90) { return "约需 " + Math.round(secs / 60) + " 分钟"; }
    return "约需 " + Math.ceil(secs) + " 秒";
  }
  function ccProgress() {
    if (!ccTotal) { return; }
    var ratio = Math.min(1, ccLoaded / ccTotal);
    var secs = (Date.now() - ccT0) / 1000;
    var speed = secs > 0.6 ? ccLoaded / secs : 0;
    var txt = "正在下载运行环境 " + ccMb(ccLoaded) + " / " + ccMb(ccTotal);
    if (speed > 0) {
      txt += " · " + Math.round(speed / 1024) + " KB/s";
      var left = (ccTotal - ccLoaded) / speed;
      if (left > 3) { txt += " · " + ccEta(left); }
    }
    setStatus(txt, ratio);
  }
  // 只问体积不下载：总大小必须一开始就准，否则进度会先到 100% 再退回 50%
  function ccHeadSize(url) {
    try {
      return fetch(url, { method: "HEAD", cache: "no-store" })
        .then(function (r) {
          return r.ok ? Number(r.headers.get("content-length") || 0) : 0;
        })
        .catch(function () { return 0; });
    } catch (e) {
      return Promise.resolve(0);
    }
  }
  function ccPrimeOne(cache, absPath, mime) {
    try {
      // 先看缓存：命中就别再下一遍（复访要快，靠的就是这一步）
      return cache.match(absPath).then(function (hit) {
        if (hit) {
          ccHits += 1;
          return hit;
        }
        var gz = absPath + ".gz";
        return fetch(gz, { cache: "reload" }).then(function (res) {
        if (!res.ok || !res.body) { throw new Error("gz " + res.status); }
        if (!window.__ccTotalFixed) {
          ccTotal += Number(res.headers.get("content-length") || 0);
        }
        var reader = res.body.getReader();
        var parts = [];
        function pump() {
          return reader.read().then(function (r) {
            if (r.done) { return parts; }
            parts.push(r.value);
            ccLoaded += r.value.length;
            ccProgress();
            return pump();
          });
        }
        return pump().then(function (chunks) {
          if (typeof DecompressionStream === "undefined") { return null; }
          var blob = new Blob(chunks);
          return new Response(
            blob.stream().pipeThrough(new DecompressionStream("gzip"))
          )
            .arrayBuffer()
            .then(function (buf) {
              return cache.put(
                absPath,
                new Response(buf, {
                  headers: {
                    "Content-Type": mime,
                    "Content-Length": String(buf.byteLength)
                  }
                })
              );
            });
        });
        });
      }).catch(function () { return null; });
    } catch (e) {
      return Promise.resolve(null);
    }
  }
  // 告诉 Service Worker 预热开始/结束：SW 缓存未命中时先等这份预热写完再读，
  // 慢网首访就不会出现"页面下一份、SW 又下一份"的重复流量（实测多下 8.8 MB）。
  function ccTellSW(type) {
    try {
      if (!("serviceWorker" in navigator)) { return; }
      var msg = { type: type };
      var ctrl = navigator.serviceWorker.controller;
      if (ctrl) { ctrl.postMessage(msg); return; }
      navigator.serviceWorker.ready.then(function (reg) {
        if (reg.active) { reg.active.postMessage(msg); }
      }).catch(function () {});
    } catch (e) {}
  }
  function primeRuntime() {
    try {
      if (!window.caches || !("serviceWorker" in navigator)) { return; }
      var base = window.CC_CDN_BASE || "cdn/0.9.3/";
      // 跨域 CDN（jsDelivr 等）：不预取。预热只对「同源 + SW 拦截」有效，
      // 跨域请求 SW 不接管，预热反而会与 pygbag 各下一份（实测多下 8.8 MB）。
      // 跨域由浏览器直连 CDN，jsDelivr 自带 immutable 长缓存，二次打开零流量。
      if (base.indexOf(location.origin + "/") !== 0) {
        setStatus("正在连接加速节点…");
        return;
      }
      if (base.charAt(base.length - 1) !== "/") { base += "/"; }
      ccT0 = Date.now();
      window.__ccPriming = true;
      setStatus("正在连接服务器…");
      ccTellSW("cc-prime-start");
      var ready = navigator.serviceWorker.ready;
      var guard = new Promise(function (res) { setTimeout(res, 8000); });
      Promise.race([ready, guard])
        .then(function () { return caches.open("carbon-chain-runtime-v4"); })
        .then(function (cache) {
          var wasm = base + "cpython312/main.wasm";
          var data = base + "cpython312/main.data";
          // 先把两个文件的实际体积问清楚：否则总大小只算到第一个文件，
          // 进度冲到 100% 再掉回 50%，还冒出"约需 192 秒"这种吓人的数字。
          return Promise.all([ccHeadSize(wasm + ".gz"), ccHeadSize(data + ".gz")])
            .then(function (sizes) {
              var sum = (sizes[0] || 0) + (sizes[1] || 0);
              if (sum > 0) {
                ccTotal = sum;
                window.__ccTotalFixed = true;
                ccProgress();
              }
              // 两个文件并行下载：GitHub Pages 对单条连接限速（实测单连接
              // 约 25 KB/s），排队下载时总时长是两个文件相加；两条连接并发
              // 实测合计约 55 KB/s，首访时间直接砍掉一半。
              return Promise.all([
                ccPrimeOne(cache, wasm, "application/wasm").catch(function () {}),
                ccPrimeOne(
                  cache, data, "application/octet-stream"
                ).catch(function () {})
              ]);
            });
        })
        .catch(function () {})
        .then(function () {
          window.__ccPriming = false;
          ccTellSW("cc-prime-done");
          // 运行时已就位（命中缓存或刚下完）：pygbag 自己的进度还会停在 0%，
          // 这时候不要再把 0% 摆出来，直接说"正在启动运行环境"
          if (ccHits >= 2) {
            window.__ccCached = true;
            if (hintEl) {
              hintEl.textContent = "运行环境已在本机，这次不用下载，直接进入";
            }
            setStatus("正在准备运行环境…", 1);
          } else if (ccTotal && ccLoaded >= ccTotal) {
            window.__ccCached = true;
            setStatus("正在准备运行环境…", 1);
          }
        });
    } catch (e) {
      window.__ccPriming = false;
      ccTellSW("cc-prime-done");
    }
  }
  primeRuntime();

  // pygbag 的"Ready to start"是挂在 #infobox 这个提示框上的：
  // 点别处不会启动，必须让这个框收到一次 click。我们代劳这一次点击。
  var poking = false;
  function startBox() {
    var box = document.getElementById("infobox");
    if (!box) { return null; }
    if (box.style.display === "none") { return null; }
    var r = box.getBoundingClientRect();
    if (r.width <= 0 && r.height <= 0) { return null; }
    return box;
  }
  function pokeCanvas() {
    if (poking) { return false; }
    poking = true;
    try {
      var box = startBox();
      if (box) {
        // pygbag 的启动监听挂在 pointerdown 上，只 click 不生效
        try {
          var pd = new PointerEvent("pointerdown", {
            bubbles: true, cancelable: true, view: window
          });
          pd.__ccPoke = true;
          box.dispatchEvent(pd);
        } catch (e) {}
        try { box.click(); } catch (e) {}
        return true;
      }
      var canvas = gameCanvas();
      if (!canvas) { return false; }
      try { if (canvas.focus) { canvas.focus(); } } catch (e) {}
      // bubbles:false —— 不能冒泡回本文件的 pointerdown 监听，否则会无限递归
      var r = canvas.getBoundingClientRect();
      var ev = new MouseEvent("click", {
        bubbles: false, cancelable: true, view: window,
        clientX: r.left + Math.max(1, r.width / 2),
        clientY: r.top + Math.max(1, r.height / 2)
      });
      // 打标记：脚本代点不触发 beginBoot（否则会把提示改回"正在启动引擎…"）
      ev.__ccPoke = true;
      canvas.dispatchEvent(ev);
      return true;
    } catch (e) {
      return false;
    } finally {
      poking = false;
    }
  }
  var pokeTimer = null;
  // 点过之后不要让提示消失：改成"正在进入"，等真正进游戏（finish）再收起，
  // 避免"点了没反应/怎么又重新加载"的错觉。
  function markStarting() {
    // 启动页还在（资源没就绪）时不要盖胶囊上去：会跟进度文字叠成一团，
    // 看起来像死机。只有启动页已经让开，才用胶囊接住"正在启动引擎"。
    if (!splash || !splash.classList.contains("cc-hide")) { return; }
    var tap = document.getElementById("cc-tap");
    if (tap) {
      tap.textContent = "正在启动引擎…";
      tap.style.display = "block";
    }
  }
  function startGame() {
    pokeCanvas();
    if (pokeTimer) { return; }
    // 连点几次兜底：启动框偶尔在首帧前一闪而过
    var tries = 0;
    pokeTimer = setInterval(function () {
      tries += 1;
      if (started || tries > 150) {
        clearInterval(pokeTimer);
        pokeTimer = null;
        return;
      }
      pokeCanvas();
    }, 400);
  }
  function beginBoot(ev) {
    if (started) { return; }
    if (ev && ev.target && ev.target.id === "cc-fullscreen") { return; }
    if (ev && ev.__ccPoke) { return; }
    userClickAt = Date.now();
    if (bootClicked) { return; }
    bootClicked = true;
    markStarting();
    startGame();
  }
  window.addEventListener("pointerdown", function (ev) {
    beginBoot(ev);
  }, true);
  document.addEventListener("keydown", function () {
    beginBoot(null);
  }, true);
  function mapText(raw) {
    var t = (raw || "").trim();
    if (!t) { return ""; }
    if (t.indexOf("Ready to start") === 0) { return "点击或触摸屏幕开始游戏"; }
    if (t.indexOf("Downloading") === 0) { return "正在下载运行环境…"; }
    if (t.indexOf("Loading") === 0) { return "正在加载游戏资源…"; }
    if (t.indexOf("installing") === 0) { return "正在准备运行环境…"; }
    return t;
  }
  var BOOT_WAIT_TIMEOUT_MS = 45000;
  function pygbagText() {
    var box = document.getElementById("infobox");
    var status = document.getElementById("status");
    var boxText = box ? (box.innerText || "").trim() : "";
    if (boxText) { return boxText; }
    return status ? (status.innerText || "").trim() : "";
  }
  function progressRatio() {
    var bar = document.getElementById("progress");
    if (bar && Number(bar.max) > 0) {
      return Number(bar.value) / Number(bar.max);
    }
    return null;
  }
  function tick() {
    if (started) { return; }
    if (window.__ccReady) { finish(); return; }
    var text = pygbagText();
    // 引擎就绪：pygbag 只认"真实手势"（用一次手势解锁音频 window.MM.UME，
    // 之后它每 2 秒重试一次自动播放），所以必须让用户看见明确的
    // "点击屏幕进入游戏"。点过之后到解锁最多 2 秒，这段时间要一直显示
    // "正在启动引擎…"——以前这里每 150ms 把提示刷回"点击屏幕"并清掉
    // bootClicked，用户看不到任何反馈，只能反复点很多次。
    if (text.indexOf("Ready to start") !== -1) {
      hideSplash(true);
      hideNote();
      var ume = !!(window.MM && window.MM.UME);
      var pendingClick = userClickAt && (Date.now() - userClickAt) < 3000;
      var booting = ume || pendingClick;
      var tapEl = document.getElementById("cc-tap");
      if (tapEl) {
        tapEl.textContent = booting ? "正在启动引擎…" : "点击屏幕进入游戏";
        tapEl.style.display = "block";
      }
      if (booting) {
        bootClicked = true;
        return;
      }
      bootClicked = false;
      startGame();
      return;
    }
    var ratio = progressRatio();
    var box = document.getElementById("infobox");
    var boxHidden = !box || box.style.display === "none";
    // 资源已到手（进度满格或命中缓存）：接下来是解包 + 编译 WASM，主线程会被占满，
    // 页面在这期间点任何东西都不会有反应。此时必须做两件事，否则用户看到的就是
    // "一直停在 100%、怎么点都进不去"：
    //   ① 把不透明的启动页让开，露出 pygbag 自己的进度框；
    //   ② 底部给一条"正在编译、会自动进入、不用点"的轻提示 + 已等秒数。
    var downloadsDone =
      window.__ccCached ||
      (window.__ccPriming !== true && ratio !== null && ratio >= 1);
    if (downloadsDone) {
      if (!window.__ccCompileAt) { window.__ccCompileAt = Date.now(); }
      var waited = Math.round((Date.now() - window.__ccCompileAt) / 1000);
      if (waited >= 3) {
        hideSplash(false);
        // 只在秒数变化时改 DOM，别每 150ms 重排一次
        if (window.__ccNoteSec !== waited) {
          window.__ccNoteSec = waited;
          setNote(
            "正在编译运行环境…已等 " + waited + " 秒（会自动进入，不用反复点击）"
          );
        }
        return;
      }
      setStatus("资源已就绪，正在编译运行环境…", 1);
      return;
    }
    // 刚点完、引擎还没回话：不要显示 0% 这种假进度，容易看成卡死
    if (bootClicked && boxHidden && !seenBox && !text) { return; }
    if (boxHidden && seenBox) {
      if (!bootWaitStart) { bootWaitStart = Date.now(); }
      if (!window.__ccPriming) { setStatus("正在启动游戏…", 1); }
      if (Date.now() - bootWaitStart > BOOT_WAIT_TIMEOUT_MS) { finish(); }
      return;
    }
    if (!boxHidden) { seenBox = true; }
    // 预取运行时期间进度由 primeRuntime 报真实字节，别被 pygbag 的 0% 盖回去
    if (window.__ccPriming) { return; }
    setStatus(mapText(text) || "正在初始化…", ratio);
  }
  setInterval(tick, 150);

  if (fsBtn) {
    var rootEl = document.documentElement;
    var reqFs = rootEl.requestFullscreen || rootEl.webkitRequestFullscreen;
    var exitFs = document.exitFullscreen || document.webkitExitFullscreen;
    if (!reqFs) {
      fsBtn.style.display = "none";
    } else {
      fsBtn.setAttribute("data-cc-fs", "1");
      fsBtn.addEventListener("click", function (ev) {
        ev.stopPropagation();
        try {
          if (document.fullscreenElement || document.webkitFullscreenElement) {
            if (exitFs) { exitFs.call(document); }
          } else {
            reqFs.call(rootEl);
          }
        } catch (e) {}
      });
      document.addEventListener("fullscreenchange", function () {
        var on = !!(document.fullscreenElement || document.webkitFullscreenElement);
        fsBtn.textContent = on ? "退出全屏" : "全屏";
        fsBtn.classList.remove("cc-faded");
      });
      // 全屏/非全屏都适用：静止一会儿把按钮淡到几乎看不见，避免挡住右上角
      // 的温度/热力读数；鼠标移动、触摸、按键时立刻恢复。
      var fsFadeTimer = 0;
      function fsWake() {
        fsBtn.classList.remove("cc-faded");
        clearTimeout(fsFadeTimer);
        fsFadeTimer = setTimeout(function () {
          fsBtn.classList.add("cc-faded");
        }, 2600);
      }
      window.ccFsWake = fsWake;  // 进入游戏时由 finish 唤醒一次，别一进场就是淡的
      ["mousemove", "pointerdown", "touchstart", "keydown"].forEach(function (ev) {
        window.addEventListener(ev, fsWake, { passive: true });
      });
      fsWake();
    }
  }
})();
</script>"""


def normalize_relay_url(url: str) -> str:
    """校验注入的默认中继地址（留空表示不注入）。"""
    url = str(url or "").strip()
    if not url:
        return ""
    if not re.match(r"^wss?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+$", url):
        raise ValueError(f"中继地址必须是 ws:// 或 wss:// 开头的合法 URL：{url!r}")
    return url


def collect_chars(roots: list[Path]) -> str:
    """收集字体子集所需字符：ASCII 可打印 + 常用标点 + 各源码文件中的全部字符。"""
    chars = {chr(code) for code in range(0x20, 0x7F)}
    chars.update(EXTRA_CHARS)
    for root in roots:
        if not root.exists():
            continue
        files = [root] if root.is_file() else sorted(root.rglob("*.py"))
        for path in files:
            if "__pycache__" in path.parts:
                continue
            for ch in path.read_text(encoding="utf-8"):
                if ch.isprintable():
                    chars.add(ch)
    return "".join(sorted(chars))


def subset_font(src: Path, dst: Path, chars: str) -> None:
    """用 fontTools 把随包中文字体裁剪为只含实际用到的字符。"""
    from fontTools import subset

    options = subset.Options()
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.notdef_outline = True
    font = subset.load_font(str(src), options)
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(text=chars)
    subsetter.subset(font)
    dst.parent.mkdir(parents=True, exist_ok=True)
    subset.save_font(font, str(dst), options)
    font.close()


def shrink_music(stage: Path) -> None:
    """把暂存目录里的背景音乐从 wav 换成同目录的 ogg（体积约降到 1/10）。

    优先用仓库里已提交的 ogg（CI 不装 ffmpeg 也能生效）；缺 ogg 时才现转；
    两者都没有就保留 wav（音频模块会按 .ogg/.wav 自动回退）。
    """
    music = stage / "assets" / "music"
    if not music.is_dir():
        return
    ffmpeg = shutil.which("ffmpeg")
    for wav in sorted(music.glob("*.wav")):
        ogg = wav.with_suffix(".ogg")
        if ogg.is_file() and ogg.stat().st_size > 1024:
            wav.unlink()
            continue
        if not ffmpeg:
            print(f"[build_web] 既无 ogg 也无 ffmpeg，背景音乐保持 wav：{wav.name}")
            continue
        proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(wav),
                "-ac",
                "1",
                "-ar",
                "22050",
                "-c:a",
                "libvorbis",
                "-q:a",
                "2",
                str(ogg),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0 and ogg.is_file() and ogg.stat().st_size > 1024:
            wav.unlink()
        else:
            ogg.unlink(missing_ok=True)
            print(f"[build_web] 音乐转码失败，保留 wav：{wav.name}")


def stage_project(stage: Path, chars: str | None = None) -> str:
    """把 main.py、src/ 与按需子集化的 assets/ 暂存到打包目录（保留 build 缓存）。"""
    stage.mkdir(parents=True, exist_ok=True)
    for name in ("main.py", "src", "assets"):
        target = stage / name
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
    # pygbag 会把整个 stage 目录打进 apk/main.data：上轮产物必须先清掉，
    # 否则 apk 里包着上一版 apk，首屏数据每构建一次就膨胀一截。
    stale_out = stage / "build" / "web"
    if stale_out.is_dir():
        shutil.rmtree(stale_out)
    shutil.copy2(ROOT / "main.py", stage / "main.py")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", *FONT_NAMES)
    shutil.copytree(ROOT / "src", stage / "src", ignore=ignore)
    shutil.copytree(ASSETS_DIR, stage / "assets", ignore=ignore)
    if chars is None:
        chars = collect_chars([ROOT / "main.py", ROOT / "src"])
    fonts_out = stage / "assets" / "fonts"
    fonts_out.mkdir(parents=True, exist_ok=True)
    for name in FONT_NAMES:
        src = FONT_DIR / name
        if not src.is_file():
            raise FileNotFoundError(f"缺少随包字体：{src}")
        subset_font(src, fonts_out / name, chars)
    shrink_music(stage)
    return chars


def render_favicon(path: Path) -> None:
    """生成 64×64 站点图标：深色底 + 青色苯环六边形 + 琥珀色碳核。"""
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame

    path.parent.mkdir(parents=True, exist_ok=True)
    surf = pygame.Surface((64, 64), pygame.SRCALPHA)
    surf.fill((10, 18, 32, 255))

    def hexagon(cx: float, cy: float, radius: float) -> list[tuple[int, int]]:
        return [
            (
                int(round(cx + radius * math.cos(math.radians(60 * i - 90)))),
                int(round(cy + radius * math.sin(math.radians(60 * i - 90)))),
            )
            for i in range(6)
        ]

    pygame.draw.polygon(surf, (86, 210, 246), hexagon(32, 32, 25), 5)
    for vertex in hexagon(32, 32, 25)[::2]:
        pygame.draw.circle(surf, (232, 248, 255), vertex, 3)
    pygame.draw.polygon(surf, (255, 196, 96), hexagon(32, 33, 11))
    pygame.draw.circle(surf, (255, 244, 214), (28, 28), 3)
    pygame.image.save(surf, str(path))


def run_pygbag(stage: Path, icon: Path, title: str = APP_TITLE) -> Path:
    """调用 pygbag 构建；返回 pygbag 生成的 web 目录。"""
    web_out = stage / "build" / "web"
    if web_out.exists():
        # 只清空产物文件，保留 build/web 目录本身与 build/web-cache
        # （pygbag 复用缓存时不重建目录）
        for child in web_out.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    else:
        web_out.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "pygbag",
        "--build",
        "--no_opt",
        "--disable-sound-format-error",
        "--title",
        title,
        "--package",
        "web.carbon_chain",
        "--icon",
        icon.as_posix(),
        stage.as_posix(),
    ]
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    # 仓库根的 pygbag.ini 带中文注释；中文 Windows 上 pygbag 默认按 GBK 读它会炸
    env.setdefault("PYTHONUTF8", "1")
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0 or not (web_out / "index.html").is_file():
        tail = "\n".join(
            ((proc.stdout or "") + "\n" + (proc.stderr or "")).splitlines()[-30:]
        )
        raise RuntimeError(f"pygbag 构建失败（退出码 {proc.returncode}）：\n{tail}")
    return web_out


def _fetch_cached(cache_dir: Path, base_url: str, rel: str) -> Path:
    """下载单个 CDN 文件到缓存目录（已存在则复用）。"""
    dst = cache_dir / rel
    if dst.is_file() and dst.stat().st_size > 0:
        return dst
    url = base_url.rstrip("/") + "/" + rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    try:
        request = urllib.request.Request(
            url, headers={"User-Agent": "carbon-chain-build-web"}
        )
        with (
            urllib.request.urlopen(request, timeout=120) as resp,
            open(tmp, "wb") as fh,
        ):
            shutil.copyfileobj(resp, fh)
        if tmp.stat().st_size <= 0:
            raise OSError(f"空文件：{url}")
        tmp.replace(dst)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return dst


def mirror_cdn(cache_dir: Path, base_url: str = CDN_BASE) -> list[str]:
    """准备自托管 CDN 镜像（下载到缓存目录）；返回要复制的相对路径列表。"""
    cache_dir.mkdir(parents=True, exist_ok=True)
    index_rel = f"index-{PYGBAG_VERSION}-{PY_ABI}.json"
    index_path = _fetch_cached(cache_dir, base_url, index_rel)
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"CDN 索引无法解析：{exc}") from exc
    if not isinstance(index, dict) or not index.get("pygame"):
        raise RuntimeError("CDN 索引缺少 pygame 轮子条目")
    files = list(CDN_MIRROR_FILES)
    wheel_rel = str(index["pygame"]).replace("<abi>", PY_ABI).replace("<api>", PY_API)
    if wheel_rel not in files:
        files.append(wheel_rel)
    for rel in files:
        _fetch_cached(cache_dir, base_url, rel)
    return files


def copy_cdn(cache_dir: Path, out_dir: Path, files: list[str]) -> None:
    """把缓存好的 CDN 文件按原相对布局复制到 build/web/cdn/。

    cpythonrc.py 在复制时注入一行 PYGPI 引导：pep0723 的仓库索引在首次
    preload 时就固定（早于 index.html 模板里的 Python 执行），必须在
    import_site 入口处就把 PYGPI 指向同源的 window.CC_CDN_BASE，
    否则 pygame 轮子仍会从远程 CDN 下载。
    """
    root = out_dir / "cdn"
    if root.exists():
        shutil.rmtree(root)
    for rel in files:
        # pygbag 运行时把基址设成 cdn/<版本>/，再去拼 index-*.json 与 cp312/*.whl。
        # 官方 CDN 把索引和轮子放在 cdn/ 根，直接照抄会 404，统一补上版本目录。
        target_rel = (
            rel if rel.startswith(f"{PYGBAG_VERSION}/") else f"{PYGBAG_VERSION}/{rel}"
        )
        src = cache_dir / rel
        dst = root / target_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel == CPYTHONRC_REL:
            text = src.read_bytes().decode("utf-8")
            dst.write_bytes(patch_cpythonrc(text).encode("utf-8"))
        else:
            shutil.copy2(src, dst)


CPYTHONRC_REL = f"{PYGBAG_VERSION}/cpythonrc.py"
CPYTHONRC_ANCHOR = "async def import_site(__file__, run=True):\n"
CPYTHONRC_PATCH = """    # cc_self_host_cdn: pep0723 读取 PYGPI 早于 main.py 执行
    try:
        _cc_pygpi = platform.window.CC_CDN_BASE
        if _cc_pygpi and not os.environ.get("PYGPI"):
            os.environ["PYGPI"] = str(_cc_pygpi)
    except Exception:
        pass
"""


def patch_cpythonrc(source: str) -> str:
    """给 pygbag 的 cpythonrc.py 注入：进入 import_site 即设置同源 PYGPI。"""
    source = source.replace("\r\n", "\n")
    if "cc_self_host_cdn" in source:
        return source
    if CPYTHONRC_ANCHOR not in source:
        raise ValueError("cpythonrc.py 缺少 import_site 注入点")
    return source.replace(CPYTHONRC_ANCHOR, CPYTHONRC_ANCHOR + CPYTHONRC_PATCH, 1)


PYGPI_SNIPPET = """    # cc_self_host_cdn: pep0723 wheels from the same-origin cdn/
    try:
        import os as _cc_os
        _cc_pygpi = platform.window.CC_CDN_BASE
        if _cc_pygpi:
            _cc_os.environ["PYGPI"] = _cc_pygpi
    except Exception:
        pass
"""


def postprocess_index(
    html: str,
    relay_url: str = "",
    self_host: bool = False,
    build_id: str = "",
    cdn_base: str = "",
    pkg_mirror: str = "",
) -> str:
    """后处理 pygbag 的 index.html：中文标题、加载页、横屏提示、全屏、中继注入。

    self_host=True 时把 pygbag 运行时与 pep0723 依赖改为同源 cdn/ 相对路径，
    去掉未使用的 xterm 终端模块并注入 PYGPI，使首次加载不再依赖外网 CDN。
    游戏包的引用会带上构建指纹（?v=build_id），Service Worker 换包即失效。
    """
    relay = normalize_relay_url(relay_url)
    out = re.sub(r"<html[^>]*>", '<html lang="zh-CN">', html, count=1)
    out = re.sub(r"<title>.*?</title>", f"<title>{APP_TITLE}</title>", out, count=1)
    tar_ver = build_id or web_version()
    if '"carbon_chain.tar.gz"' in out:
        out = out.replace('"carbon_chain.tar.gz"', f'"carbon_chain.tar.gz?v={tar_ver}"')
        if f'platform.fopen("carbon_chain.tar.gz?v={tar_ver}", "rb")' not in out:
            raise ValueError("index.html 的 carbon_chain.tar.gz 引用未能注入版本号")
    if pkg_mirror:
        local_ref = f'platform.fopen("carbon_chain.tar.gz?v={tar_ver}", "rb")'
        mirror_ref = (
            f'platform.fopen("{pkg_mirror.format(build_id=tar_ver)}'
            'carbon_chain.tar.gz", "rb")'
        )
        if local_ref not in out:
            raise ValueError("index.html 的 fopen 包引用无法改写到镜像")
        out = out.replace(local_ref, mirror_ref)
    viewport_pair = re.compile(
        r'<meta name="viewport"[^>]*>\s*<meta name="viewport"[^>]*>'
    )
    if viewport_pair.search(out):
        out = viewport_pair.sub(VIEWPORT_META, out, count=1)
    else:
        out = out.replace("</head>", VIEWPORT_META + "\n</head>", 1)
    if self_host:
        target = cdn_base or "cdn/"
        out = out.replace("https://pygame-web.github.io/cdn/", target)
        # browserfs 不在镜像清单里，无论同源还是镜像都删掉这条引用
        out = re.sub(
            r'<script src="[^"]*browserfs\.min\.js"></script>\s*', "", out, count=1
        )
        out = out.replace('data-os="vtx,snd,gui"', 'data-os="snd,gui"')
        source_line = "    await shell.source(main, callback=ui_callback)"
        if source_line not in out:
            raise ValueError("index.html 缺少 shell.source 注入点，无法设置本地 PYGPI")
        out = out.replace(source_line, PYGPI_SNIPPET + source_line, 1)
    head_parts = [
        '<meta name="theme-color" content="#0a1220">',
        '<meta name="apple-mobile-web-app-capable" content="yes">',
        WEB_STYLE,
        f"<script>window.CC_DEFAULT_RELAY = {json.dumps(relay)};</script>",
    ]
    cdn_lines: list[str] = []
    if self_host:
        page_cdn = (
            f"{cdn_base}{PYGBAG_VERSION}/" if cdn_base else f"cdn/{PYGBAG_VERSION}/"
        )
        # 线路表：主域名在最前，后面是同路径的备用域名，最后一定是同源 cdn/
        # （GitHub Pages 上有一份完整副本），保证任何网络下都能启动。
        if cdn_base and "/gh/" in cdn_base:
            cdn_lines.append(f"{cdn_base}{PYGBAG_VERSION}/")
            tail = cdn_base.split("/gh/", 1)[1]
            for host in CDN_FALLBACK_HOSTS:
                if f"//{host}/" in cdn_base:
                    continue
                # cdn_base 只到 .../cdn/，实际资源在 .../cdn/<版本>/ 下
                cdn_lines.append(f"https://{host}/gh/{tail}{PYGBAG_VERSION}/")
        cdn_lines.append(f"cdn/{PYGBAG_VERSION}/")
        if len(cdn_lines) == 1:
            # 只有一条线路（同源）：老写法就够，不需要选线
            head_parts.append(
                f"<script>window.CC_CDN_BASE = new URL({json.dumps(page_cdn)}, "
                "document.baseURI).href;</script>"
            )
        else:
            # 多线路：pygbag 的 boot 脚本在 <html> 之后、<head> 之前执行，
            # 所以选线逻辑必须写在 pythons.js 那一段里（见下方替换），
            # head 里只放线路表数据。
            head_parts.append(
                f"<script>window.CC_CDN_LINES = {json.dumps(cdn_lines)};</script>"
            )
    head_parts += [
        f'<script src="cc_net.js?v={web_version()}"></script>',
        f'<script src="cc_input_v2.js?v={web_version()}"></script>',
        "<script>" 'if ("serviceWorker" in navigator) {'
        # 立刻注册：越早接管，后续运行时请求才走 .gz，首访不会白下原文件。
        # 文件名带内容指纹：GitHub Pages 给静态文件 10 分钟强缓存，
        # 用固定的 sw.js 会让手机一直跑旧 Service Worker（旧版会把 main.js
        # 的 MIME 写成 octet-stream，游戏就永远卡在 0%）。换名字必然是最新的。
        f'navigator.serviceWorker.register("sw-{web_version()}.js")'
        ".catch(function () {});"
        # 旧 SW 被新 SW 顶掉的那一刻自动刷一次，省得用户手动重开。
        # 但"首次安装"（此前页面没有 SW 接管）必须跳过：那一次刷新会让浏览器
        # 把 11 MB 运行时和 WASM 编译重做一遍，手机上白白多等几十秒——
        # 而这正是"点了很久才自己进去"的主要来源。
        "var ccFirst = !navigator.serviceWorker.controller;"
        'try { if (!sessionStorage.getItem("cc-sw-v")) {'
        'navigator.serviceWorker.addEventListener("controllerchange", function () {'
        'if (sessionStorage.getItem("cc-sw-v")) { return; }'
        'sessionStorage.setItem("cc-sw-v", "1");'
        "if (ccFirst) { return; }"
        "location.reload(); }); } }"
        "catch (e) {}"
        "}"
        "</script>",
    ]
    head_block = "\n".join(head_parts)
    if "</head>" not in out or "<body>" not in out:
        raise ValueError("index.html 缺少 </head> 或 <body>，无法注入网页版增强")
    out = out.replace("</head>", head_block + "\n</head>", 1)
    out = out.replace("<body>", "<body>\n" + BODY_HTML + "\n" + BODY_SCRIPT, 1)
    for marker in (
        "cc-splash",
        "cc-rotate",
        "cc-fullscreen",
        "cc_net.js",
        "cc_input_v2.js",
        "CC_DEFAULT_RELAY",
        "ccMarkReady",
        "正在启动引擎",
    ):
        if marker not in out:
            raise ValueError(f"index.html 后处理缺失标记：{marker}")
    if self_host and target.startswith("http"):
        cdn_literal = f'cdn : "{target}{PYGBAG_VERSION}/"'
        if cdn_literal not in out:
            raise ValueError("index.html 缺少 pygbag 的 cdn 配置行，无法改为可切换")
        # pygbag 的 boot 里硬编码了 cdn 基址：改成读 window.CC_CDN_BASE，
        # 切换线路后 wasm/data 才跟着走新域名，而不是死守失败的那个。
        out = out.replace(cdn_literal, "cdn : window.CC_CDN_BASE", 1)
        # pythons.js 的 <script> 改成解析期 document.write，src 读 window.CC_CDN_BASE：
        # 换线路是整页重载 + ?cc=序号，重载后这段才跟着换域名。
        py_src = f"{target}{PYGBAG_VERSION}/pythons.js"
        tag_re = re.compile(
            r'<script src="'
            + re.escape(py_src)
            + r'"(?P<rest>[^>]*)>(?P<inline>.*?)</script>',
            re.S,
        )
        hit = tag_re.search(out)
        if not hit:
            raise ValueError("index.html 缺少 pythons.js 的 script 标签")
        # pygbag 把启动用的 Python 代码内联在这个 script 标签的文本里，
        # 由 pythons.js 读 textContent 当 site.py 执行。一旦丢了这段，页面
        # 会打 "code : 0 as site.py" → "404: embed=" 掉进交互提示符，
        # 永远停在 0%（就是手机端"加载漫长"的真相）。所以必须原样搬过去。
        inline_code = hit.group("inline")
        if "#<!--" not in inline_code:
            raise ValueError("pythons.js 的 script 标签内没有内联启动代码")
        rest = hit.group("rest").replace("async defer", "").strip()
        primary = json.dumps(f"{target}{PYGBAG_VERSION}/")
        # pythons.js 必须是静态标签，且标签里要带上 pygbag 的内联启动代码：
        # 换成 document.write 动态插入后实测启动链会断（"code : 0 as site.py"
        # → "404: embed=" → 掉进交互提示符，页面永远 0%）；静态标签 4.7 秒进主菜单。
        boot_js = (
            "<script>(function(){"
            f"var lines = {json.dumps(cdn_lines)};"
            f"window.CC_CDN_BASE = new URL({primary}, document.baseURI).href;"
            "window.CC_CDN_LINES = lines;"
            "window.__ccFallback = function () {"
            "if (window.__ccTried) { return; }"
            "window.__ccTried = 1;"
            "try { console.log('[cc] 镜像线路不可用，切同源'); } catch (e) {}"
            "location.replace('index-fallback.html');"
            "};"
            "})();</script>"
        )
        tag_rest = (" " + rest if rest else "") + " async defer"
        static_tag = (
            f'<script src="{py_src}"{tag_rest} '
            'onerror="window.__ccFallback()">' + inline_code + "</script>"
        )
        out = out[: hit.start()] + boot_js + static_tag + out[hit.end() :]
    if self_host:
        markers = [
            "window.CC_CDN_BASE",
            "CC_CDN_BASE",
            "cc_self_host_cdn",
        ]
        if target.startswith("http"):
            # 跨域镜像才做「线路可切换」；属性里的引号已转义，这里只查内容
            markers += [
                "cdn : window.CC_CDN_BASE",
                "CC_CDN_LINES",
                "__ccFallback",
                "index-fallback.html",
                "snd,gui",
            ]
        else:
            markers.append(f'cdn : "{target}{PYGBAG_VERSION}/"')
            markers.append(f'src="{target}{PYGBAG_VERSION}/pythons.js"')
            markers.append('data-os="snd,gui"')
        for marker in markers:
            if marker not in out:
                raise ValueError(f"index.html 自托管 CDN 改写缺失标记：{marker}")
    return out


def build_web(
    relay_url: str = "",
    title: str = APP_TITLE,
    self_host_cdn: bool = True,
    cdn_cache: Path | None = None,
    cdn_base: str = "",
    pkg_mirror: str = "",
) -> Path:
    """完整构建流程；返回产物目录 build/web。"""
    relay = normalize_relay_url(relay_url or DEFAULT_MQTT_RELAY)
    if not (ROOT / "main.py").is_file():
        raise FileNotFoundError("缺少根目录 main.py（pygbag 入口）")
    for js_name in ("cc_net.js", "cc_input_v2.js", "sw.js"):
        if not (WEB_DIR / js_name).is_file():
            raise FileNotFoundError(f"缺少网页桥接脚本：web/{js_name}")
    chars = collect_chars([ROOT / "main.py", ROOT / "src"])
    stage_project(STAGE_DIR, chars)
    render_favicon(ICON_PATH)
    mirror_files: list[str] = []
    cache_dir = Path(cdn_cache) if cdn_cache is not None else CDN_CACHE_DIR
    if self_host_cdn:
        try:
            mirror_files = mirror_cdn(cache_dir)
        except Exception as exc:
            print(
                f"[build_web] 自托管 CDN 准备失败，回退远程 CDN：{exc}",
                file=sys.stderr,
            )
            mirror_files = []
    pygbag_out = run_pygbag(STAGE_DIR, ICON_PATH, title)
    build_id = build_version(pygbag_out)
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    index_html = (pygbag_out / "index.html").read_text(encoding="utf-8")
    processed = postprocess_index(
        index_html,
        relay,
        self_host=bool(mirror_files),
        build_id=build_id,
        cdn_base=cdn_base,
        pkg_mirror=pkg_mirror,
    )
    (OUT_DIR / "index.html").write_text(processed, encoding="utf-8")
    # 镜像域名连不上时（校园网 SSL 阻断）整页跳到这份同源副本
    fallback = make_fallback_html(processed, cdn_base)
    if fallback:
        (OUT_DIR / "index-fallback.html").write_text(fallback, encoding="utf-8")
    for item in pygbag_out.iterdir():
        if item.is_file() and item.name != "index.html":
            shutil.copy2(item, OUT_DIR / item.name)
    shutil.copy2(WEB_DIR / "cc_net.js", OUT_DIR / "cc_net.js")
    shutil.copy2(WEB_DIR / "cc_input_v2.js", OUT_DIR / "cc_input_v2.js")
    shutil.copy2(WEB_DIR / "sw.js", OUT_DIR / "sw.js")
    # 带指纹的副本一起产出：index.html 注册的是这个文件名，确保每次都拿到最新 SW
    shutil.copy2(WEB_DIR / "sw.js", OUT_DIR / f"sw-{web_version()}.js")
    if mirror_files:
        copy_cdn(cache_dir, OUT_DIR, mirror_files)
        gz_runtime(OUT_DIR)
    (OUT_DIR / ".nojekyll").write_text("", encoding="utf-8")
    return OUT_DIR


def make_fallback_html(html: str, target: str) -> str:
    """把已后处理的 index.html 复制成"全部同源"的备用页。

    镜像域名（cdn.jsdmirror.com 等）在部分校园网会被 SSL 阻断，pythons.js 一
    下载失败 `onerror` 就整页跳到这里：运行时改从仓库自带的 cdn/0.9.3/ 取，
    慢但一定可用，用户不会停在 0%。
    """
    if not target.startswith("http"):
        return ""
    src = f'src="{target}{PYGBAG_VERSION}/pythons.js"'
    if src not in html:
        return ""
    out = html.replace(src, f'src="cdn/{PYGBAG_VERSION}/pythons.js"', 1)
    primary = json.dumps(f"{target}{PYGBAG_VERSION}/")
    base_literal = f"new URL({primary}, document.baseURI).href"
    out = out.replace(base_literal, f'"cdn/{PYGBAG_VERSION}/"', 1)
    # 备用页自己别再往外跳，否则失败会来回重载
    out = out.replace("location.replace('index-fallback.html');", "void 0;", 1)
    out = out.replace("<title>", "<title>备用 ", 1)
    return out


def gz_runtime(out_dir: Path, min_bytes: int = 512 * 1024) -> list[str]:
    """给运行时文件生成 .gz 副本。

    GitHub Pages 不会压缩任何文件：12.8 MB 的 cpython wasm、6.7 MB 的 main.data
    和 850 KB 的 pygbag 引擎 main.js 都原样下发；Service Worker 抓到请求后改拉
    .gz 并用 DecompressionStream 解开，首屏下载量大约降到三分之一。
    .js 另设较小门槛（16 KB），只挑 main.js、pythons.js 这类引擎脚本。
    """
    made: list[str] = []
    cdn = out_dir / "cdn"
    if not cdn.is_dir():
        return made
    for path in sorted(cdn.rglob("*")):
        if not path.is_file() or path.suffix not in (".wasm", ".data", ".js"):
            continue
        limit = 16 * 1024 if path.suffix == ".js" else min_bytes
        if path.stat().st_size < limit:
            continue
        target = path.with_name(path.name + ".gz")
        with (
            path.open("rb") as src,
            gzip.GzipFile(
                filename="",
                mode="wb",
                compresslevel=9,
                fileobj=target.open("wb"),
                mtime=0,
            ) as dst,
        ):
            shutil.copyfileobj(src, dst, 1024 * 1024)
        made.append(target.relative_to(out_dir).as_posix())
    return made


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="构建《碳链》网页版到 build/web")
    parser.add_argument(
        "--relay-url",
        default=os.environ.get("CC_RELAY_URL", ""),
        help="注入 index.html 的默认 wss:// 中继地址（默认读环境变量 CC_RELAY_URL，"
        "留空则用免服务器的公共 MQTT 中继）",
    )
    parser.add_argument(
        "--no-self-host-cdn",
        action="store_true",
        help="不镜像 pygbag 运行时与 pygame-ce 轮子，回退为远程 CDN",
    )
    parser.add_argument(
        "--cdn-base",
        default=CDN_MIRROR_BASE,
        help="运行时 CDN 基址（默认 jsDelivr 镜像；传空串回到同源 cdn/）",
    )
    parser.add_argument(
        "--pkg-mirror",
        default=PKG_MIRROR_BASE,
        help="游戏包镜像基址模板（含 {build_id}；传空串则包留在同源）",
    )
    args = parser.parse_args(argv)
    try:
        out_dir = build_web(
            args.relay_url,
            self_host_cdn=not args.no_self_host_cdn,
            cdn_base="" if args.no_self_host_cdn else args.cdn_base,
            pkg_mirror="" if args.no_self_host_cdn else args.pkg_mirror,
        )
    except Exception as exc:
        print(f"[build_web] 构建失败：{exc}", file=sys.stderr)
        return 1
    print(f"[build_web] 构建完成：{out_dir}")
    relay = normalize_relay_url(args.relay_url or DEFAULT_MQTT_RELAY)
    print(f"[build_web] 默认中继地址：{relay or '（未注入，使用大厅默认地址）'}")
    index_text = (out_dir / "index.html").read_text(encoding="utf-8")
    if "cc_self_host_cdn" in index_text:
        cdn_dir = out_dir / "cdn"
        cdn_size = (
            sum(p.stat().st_size for p in cdn_dir.rglob("*") if p.is_file())
            if cdn_dir.is_dir()
            else 0
        )
        print(f"[build_web] 自托管 CDN：cdn/（{cdn_size / 1024 / 1024:.1f} MB）")
    else:
        print("[build_web] 自托管 CDN：未启用（使用远程 CDN）")
    for item in sorted(out_dir.iterdir()):
        if item.is_file():
            print(f"  {item.name:24s} {item.stat().st_size / 1024:9.1f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
