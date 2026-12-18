/* 《碳链》网页版缓存脚本。
   目的：① 第一次访问把运行时（cdn/ 下的 wasm、data、pyodide）落到本地缓存，
   之后再打开秒进；② GitHub Pages 不压缩 wasm/data，这里改拉构建时生成的
   .gz 副本，用 DecompressionStream 解开，首屏下载量降到约三分之一。
   策略：同源 cdn/ 走 cache-first（命中直接返回，未命中请求后回填）；
   其余请求（页面本身、http 接口）原样走网络，避免把旧页面钉死。 */
(function () {
  "use strict";
  var CACHE = "carbon-chain-runtime-v1";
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

  // 只有这两类大二进制在构建时会额外产出 .gz，其它文件照常直连
  function wantsGz(url) {
    return /\.(wasm|data)$/.test(url.pathname);
  }

  function contentFor(url) {
    return /\.wasm$/.test(url.pathname) ? "application/wasm" : "application/octet-stream";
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
    if (!wantsGz(url)) {
      return fetch(request);
    }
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
            "Content-Type": contentFor(url),
            "Content-Length": String(buffer.byteLength)
          }
        });
      })
      .catch(function () {
        return fetch(request);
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
    event.respondWith(
      caches.open(CACHE).then(function (cache) {
        return cache.match(request).then(function (hit) {
          if (hit) {
            return hit;
          }
          return fetchRuntime(request, url).then(function (response) {
            if (response && response.status === 200) {
              cache.put(request, response.clone()).catch(function () {});
            }
            return response;
          });
        });
      })
    );
  });
})();
