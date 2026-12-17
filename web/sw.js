/* 《碳链》网页版缓存脚本。
   目的：第一次访问把运行时（cdn/ 下的 wasm、data、pyodide）落到本地缓存，之后
   再打开秒进，不必每次都从网络重新拉 12 MB 的 cpython wasm。
   策略：同源 cdn/ 与大文件走 cache-first（命中直接返回，未命中请求后回填）；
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
          return fetch(request).then(function (response) {
            if (response && (response.status === 200 || response.type === "opaque")) {
              cache.put(request, response.clone()).catch(function () {});
            }
            return response;
          });
        });
      })
    );
  });
})();
