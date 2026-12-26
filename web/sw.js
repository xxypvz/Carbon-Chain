/* 《碳链》网页版缓存脚本。
   目的：
   ① 第一次访问把运行时（cdn/ 下的 wasm、data、引擎 js、pygame 轮子）与游戏包
      （carbon_chain.tar.gz）落到本地缓存，之后再打开秒进——复访不再重下 3.9 MB；
   ② GitHub Pages 不压缩任何文件（wasm/data/js 全原样下发），这里改拉构建时
      生成的 .gz 副本，用 DecompressionStream 解开，首屏下载量降到约三分之一；
   ③ 页面预热（index.html 的 primeRuntime）与 pygbag 的真实请求共用同一份缓存：
      预热开始/结束会给 SW 发消息，SW 未命中时等它写完再读，慢网首访不会再出现
      SW 和页面各下一份 4.5 MB .gz 的重复下载。

   注意：重建响应时必须按扩展名给对 MIME——main.js 是 ES module，
   之前统一给 application/octet-stream 会被浏览器拒绝加载，游戏卡在 Downloading 0%。 */
(function () {
  "use strict";
  var CACHE = "carbon-chain-runtime-v4";
  var PREFIX = "cdn/";
  // 页面预热消息最多等这么久（毫秒）：之后再没动静就自己去下载，别永久卡住
  var PRIME_WAIT_MS = 120000;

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

  // 桥接脚本（cc_net.js / cc_input*.js）带 ?v= 版本指纹；cc_input 换名为 _v2
  // 是为了绕开旧 SW 按路径名缓存、忽略查询串而留在用户机上的旧副本。
  function isBridge(url) {
    return /\/cc_(?:net|input(?:_v\d+)?)\.js$/.test(url.pathname);
  }

  function isRuntime(url) {
    if (url.origin !== self.location.origin) {
      return false;
    }
    var p = url.pathname;
    // 页面预热自己拉的 .gz 直通：不能把它当成运行时文件再套一层缓存
    if (/\.gz$/.test(p)) {
      return false;
    }
    if (p.indexOf("cdn/") !== -1) {
      return true;
    }
    // 页面桥接脚本带 ?v= 指纹，复访直接吃缓存
    return isBridge(url);
  }

  // 预热只负责 wasm/data 这两个大文件；.js 不等预热，否则会被拖成串行
  function isPrimeTarget(url) {
    return /\.(wasm|data)$/.test(url.pathname);
  }

  // 这几类在构建时会额外产出 .gz：.wasm/.data 是二进制大头，.js 是 pygbag 引擎
  // （main.js 850 KB、pythons.js 69 KB，GitHub Pages 不压缩 JS）。
  // 只限 cdn/ 下的文件：cc_net.js/cc_input_v2.js 很小且没有 .gz 副本。
  function wantsGz(url) {
    return (
      url.pathname.indexOf(PREFIX) !== -1 &&
      /\.(wasm|data|js)$/.test(url.pathname)
    );
  }

  // 游戏包：URL 里带构建指纹（carbon_chain.tar.gz?v=xxxx），换包后缓存键自然失效
  function isGamePackage(url) {
    return /\/carbon_chain\.tar\.gz$/.test(url.pathname);
  }

  // 游戏包镜像（jsDelivr 上按 pkg-<指纹> 标签存放）：跨域请求以前一律放行，
  // 现在也要接管——一是缓存复用（复访不再跨境下一份），二是镜像不可用时
  // 能悄悄回退到同源包，避免"镜像没推上去就永远停在启动页"。
  function isMirroredPackage(url) {
    return (
      /(^|\.)(jsdelivr\.net|jsdmirror\.com|onmicrosoft\.cn)$/.test(url.hostname) &&
      /\/game\/carbon_chain\.tar\.gz$/.test(url.pathname)
    );
  }

  function fetchLocalPackage() {
    var fallback = new URL("carbon_chain.tar.gz", self.registration.scope).href;
    return fetch(fallback, { cache: "no-cache" }).catch(function () {
      return new Response("", { status: 504 });
    });
  }

  function handleMirroredPackage(request, url) {
    var key = url.origin + url.pathname;
    return caches.open(CACHE).then(function (cache) {
      return cache.match(key).then(function (hit) {
        if (hit) {
          return hit;
        }
        return fetch(request)
          .then(function (response) {
            if (response && response.ok && response.type !== "opaque") {
              cache.put(key, response.clone()).catch(function () {});
              return response;
            }
            return fetchLocalPackage();
          })
          .catch(fetchLocalPackage);
      });
    });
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

  // 同一个运行时文件常被两边同时要（页面预热 + pygbag 启动），合并成一次下载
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

  // 页面预热（primeRuntime）负责下载 .wasm/.data 的 .gz 并写入本缓存；
  // 它开始时和结束时各发一条消息。SW 未命中时先等预热结束再查一次，
  // 避免慢网首访 SW 与页面各下一份 4.5 MB 的 .gz（实测会多下 8.8 MB）。
  var primeState = 0; // 0=没有预热信号 1=预热中 2=预热结束
  var primeWaiters = [];

  function primeDone() {
    return new Promise(function (resolve) {
      var timer = setTimeout(function () {
        resolve();
      }, PRIME_WAIT_MS);
      primeWaiters.push(function () {
        clearTimeout(timer);
        resolve();
      });
    });
  }

  self.addEventListener("message", function (event) {
    var data = event.data || {};
    if (data.type === "cc-prime-start") {
      primeState = 1;
    } else if (data.type === "cc-prime-done") {
      primeState = 2;
      primeWaiters.splice(0).forEach(function (fn) {
        fn();
      });
    }
  });

  // 没有预热信号的旧页面：短暂轮询一会儿缓存再放弃
  function lookupLegacy(cache, key, tries) {
    return cache.match(key).then(function (hit) {
      if (hit || tries <= 0) {
        return hit;
      }
      return new Promise(function (resolve) {
        setTimeout(resolve, 500);
      }).then(function () {
        return lookupLegacy(cache, key, tries - 1);
      });
    });
  }

  function waitPrime(cache, key) {
    if (primeState === 1) {
      return primeDone().then(function () {
        return cache.match(key);
      });
    }
    if (primeState === 2) {
      return cache.match(key);
    }
    return lookupLegacy(cache, key, 3);
  }

  function runtimeResponse(request, url, cache, key) {
    var headers = { "Content-Type": mimeFor(url) };
    return shareRuntime(request, url).then(function (buffer) {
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
  }

  // 小文件（pygame 轮子、索引 json、cpythonrc.py 等）直接缓存服务器原始响应，
  // 保留它自己的 Content-Type / Content-Encoding，不复刻 MIME 陷阱
  function fetchOriginal(request, cache, key) {
    return fetch(request)
      .then(function (response) {
        if (response && response.ok) {
          cache.put(key, response.clone()).catch(function () {});
        }
        return response;
      })
      .catch(function () {
        return new Response("", { status: 504 });
      });
  }

  function handleRuntime(request, url) {
    // 缓存键：cdn 运行时文件用「同源 + 路径」（预热与 pygbag 的真实请求 header
    // 未必一致，直接拿 request 当 key 会命中不了）；桥接脚本带 ?v= 指纹，
    // 键必须包含查询串，否则改了脚本复访还读旧版。
    var bridge = isBridge(url);
    var key = url.origin + url.pathname + (bridge ? url.search : "");
    return caches.open(CACHE).then(function (cache) {
      return cache.match(key).then(function (hit) {
        if (hit) {
          return hit;
        }
        if (wantsGz(url)) {
          if (!isPrimeTarget(url)) {
            return runtimeResponse(request, url, cache, key);
          }
          return waitPrime(cache, key).then(function (hit2) {
            // 预热刚写完缓存：直接返回（从缓存里取出来的响应不可直接再用响应体，clone 一次）
            if (hit2) {
              return hit2;
            }
            return runtimeResponse(request, url, cache, key);
          });
        }
        return fetchOriginal(request, cache, key).then(function (response) {
          if (bridge) {
            pruneOld(cache, key, url.pathname);
          }
          return response;
        });
      });
    });
  }

  // 同一路径的旧版本条目（旧构建指纹的 tar / 旧 ?v= 的 cc_*.js）顺手删掉
  function pruneOld(cache, currentUrl, pathname) {
    cache
      .keys()
      .then(function (keys) {
        keys.forEach(function (req) {
          try {
            var u = new URL(req.url);
            if (u.pathname === pathname && req.url !== currentUrl) {
              cache.delete(req).catch(function () {});
            }
          } catch (e) {}
        });
      })
      .catch(function () {});
  }

  function handleGamePackage(request, url) {
    var full = url.origin + url.pathname + url.search;
    return caches.open(CACHE).then(function (cache) {
      return cache.match(full).then(function (hit) {
        if (hit) {
          return hit;
        }
        return fetch(request).then(function (response) {
          if (response && response.ok) {
            cache.put(full, response.clone()).catch(function () {});
            pruneOld(cache, full, url.pathname);
          }
          return response;
        });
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
    if (isMirroredPackage(url)) {
      event.respondWith(handleMirroredPackage(request, url));
      return;
    }
    if (url.origin !== self.location.origin) {
      return;
    }
    if (isRuntime(url)) {
      event.respondWith(handleRuntime(request, url));
      return;
    }
    if (isGamePackage(url)) {
      event.respondWith(handleGamePackage(request, url));
    }
  });
})();
