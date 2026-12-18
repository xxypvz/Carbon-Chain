/* 《碳链》网页版缓存脚本。
   目的：① 第一次访问把运行时（cdn/ 下的 wasm、data）落到本地缓存，
   之后再打开秒进；② GitHub Pages 不压缩 wasm/data，这里改拉构建时生成的
   .gz 副本，用 DecompressionStream 解开，首屏下载量降到约三分之一。

   注意：只拦 .wasm / .data 这两个大二进制。
   其它文件（main.js、pythons.js、索引 json、pygame 轮子）一律原样走网络——
   之前把它们也重建成 Response，MIME 被写成 application/octet-stream，
   而 main.js 是 ES module，浏览器会直接拒绝加载，游戏卡在 Downloading 0%。 */
(function () {
  "use strict";
  var CACHE = "carbon-chain-runtime-v3";
  var PREFIX = "cdn/";

  self.addEventListener("install", function (event) {
    self.skipWaiting();
  });

  self.addEventListener("activate", function (event) {
    event.waitUntil(
      caches.keys().then(function (keys) {
        return Promise.all(
          keys.map(function (key) {
            return key === CACHE ? null : caches.delete(key);
          })
        );
      }).then(function () {
        return self.clients.claim();
      })
    );
  });

  function isRuntime(url) {
    if (url.origin !== self.location.origin) {
      return false;
    }
    return url.pathname.indexOf(PREFIX) !== -1;
  }

  // 只有这两类大二进制在构建时会额外产出 .gz
  function wantsGz(url) {
    return /\.(wasm|data)$/.test(url.pathname);
  }

  function mimeFor(url) {
    var p = url.pathname;
    if (/\.wasm$/.test(p)) {
      return "application/wasm";
    }
    if (/\.js$/.test(p) || /\.mjs$/.test(p)) {
      return "text/javascript";
    }
    if (/\.json$/.test(p)) {
      return "application/json";
    }
    if (/\.py$/.test(p)) {
      return "text/plain; charset=utf-8";
    }
    if (/\.html$/.test(p)) {
      return "text/html; charset=utf-8";
    }
    if (/\.ogg$/.test(p)) {
      return "audio/ogg";
    }
    return "application/octet-stream";
  }

  // 解 gzip：优先 DecompressionStream（Chrome/Edge 80+、Safari 16.4+）
  function gunzip(buffer) {
    if (typeof DecompressionStream === "undefined") {
      return Promise.resolve(null);
    }
    try {
      var stream = new Response(buffer).body.pipeThrough(
        new DecompressionStream("gzip")
      );
      return new Response(stream).arrayBuffer();
    } catch (e) {
      return Promise.resolve(null);
    }
  }

  // 先试 .gz（省流量），失败再退回原文件，保证功能不因压缩缺失而挂掉
  function fetchRuntime(request, url) {
    return fetch(url.pathname + ".gz", { cache: "no-cache" })
      .then(function (response) {
        if (!response || !response.ok) {
          return null;
        }
        return response.arrayBuffer().then(gunzip);
      })
      .then(function (buffer) {
        if (!buffer) {
          return fetch(request);
        }
        return new Response(buffer, {
          status: 200,
          headers: {
            "Content-Type": mimeFor(url),
            "Content-Length": String(buffer.byteLength)
          }
        });
      })
      .catch(function () {
        return fetch(request);
      });
  }

  // 同一个运行时文件常被两边同时要（页面预热 + pygbag 启动），合并成一次下载，
  // 否则首访会白下一份 4 MB 级的 .gz。
  var inflight = Object.create(null);

  function shareRuntime(request, url) {
    var key = url.pathname;
    if (inflight[key]) {
      return inflight[key];
    }
    var task = fetchRuntime(request, url)
      .then(function (response) {
        if (!response || response.status !== 200) {
          delete inflight[key];
          return null;
        }
        return response.arrayBuffer();
      })
      .then(function (buffer) {
        delete inflight[key];
        return buffer;
      })
      .catch(function () {
        delete inflight[key];
        return null;
      });
    inflight[key] = task;
    return task;
  }

  // 页面自己也在预取同一份运行时（为了显示真实字节进度）。
  // 首访时缓存还没写进去，这里短暂等一下再查，避免 SW 与页面各下一份。
  function lookup(cache, key, tries) {
    return cache.match(key).then(function (hit) {
      if (hit || tries <= 0) {
        return hit;
      }
      return new Promise(function (resolve) {
        setTimeout(resolve, 700);
      }).then(function () {
        return lookup(cache, key, tries - 1);
      });
    });
  }

  self.addEventListener("fetch", function (event) {
    var request = event.request;
    if (request.method !== "GET") {
      return;
    }
    var url;
    try {
      url = new URL(request.url);
    } catch (e) {
      return;
    }
    if (!isRuntime(url)) {
      return;
    }
    // 小文件交给浏览器自己的 HTTP 缓存：重建响应会把 ES module 的 MIME 弄错
    if (!wantsGz(url)) {
      return;
    }
    // 用「同源 + 路径」当缓存键：预热与 pygbag 的真实请求 header 未必一致，
    // 直接拿 request 当 key 会命中不了，导致同一份又下一次。
    var key = url.origin + url.pathname;
    event.respondWith(
      caches.open(CACHE).then(function (cache) {
        return lookup(cache, key, 3).then(function (hit) {
          if (hit) {
            return hit;
          }
          return shareRuntime(request, url).then(function (buffer) {
            var headers = {
              "Content-Type": mimeFor(url)
            };
            if (buffer) {
              headers["Content-Length"] = String(buffer.byteLength);
            }
            var response = buffer
              ? new Response(buffer, { status: 200, headers: headers })
              : new Response("", { status: 404 });
            if (response.status === 200) {
              cache.put(key, response.clone()).catch(function () {});
            }
            return response;
          });
        });
      })
    );
  });
})();
