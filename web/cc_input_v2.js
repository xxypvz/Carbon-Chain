/* 《碳链》网页版文本输入桥 v3。
   把大厅的「服务器地址 / 房间码」输入接到一个**可见的 HTML 覆盖输入条**上：
   点画布上的输入框会从屏幕底部滑出一条真实 input，自带「粘贴 / 确定 / 取消」
   按钮，手机能正常弹出软键盘、长按粘贴，桌面输入法与 Ctrl+V 也照常工作。
   文件名带 _v2 是为了绕开旧 Service Worker 按路径名缓存、忽略 ?v= 指纹的旧副本。
   由 tools/build_web.py 注入 index.html，供 src/modules/web_bridge.py 轮询。 */
(function () {
  "use strict";
  var queue = [];
  var hotzones = [];
  var bar = null;
  var field = null;
  var activeKind = null;
  var maxLen = 0;
  var composing = false;
  var hintEl = null;

  function push(obj) {
    queue.push(JSON.stringify(obj));
  }

  /* 网页版存档：浏览器 localStorage 持久化（桌面版走本机数据目录，不用这里）。 */
  var STORE_PREFIX = "carbonchain:";
  window.ccStore = {
    get: function (name) {
      try {
        var v = window.localStorage.getItem(STORE_PREFIX + String(name || ""));
        return v == null ? "" : String(v);
      } catch (e) {
        return "";
      }
    },
    set: function (name, text) {
      try {
        window.localStorage.setItem(STORE_PREFIX + String(name || ""), String(text == null ? "" : text));
        return true;
      } catch (e) {
        return false;
      }
    },
    clear: function () {
      try {
        var keys = [];
        for (var i = 0; i < window.localStorage.length; i += 1) {
          var k = window.localStorage.key(i);
          if (k && k.indexOf(STORE_PREFIX) === 0) {
            keys.push(k);
          }
        }
        for (var j = 0; j < keys.length; j += 1) {
          window.localStorage.removeItem(keys[j]);
        }
        return true;
      } catch (e) {
        return false;
      }
    }
  };

  function css(el, styles) {
    for (var k in styles) {
      if (Object.prototype.hasOwnProperty.call(styles, k)) {
        el.style[k] = styles[k];
      }
    }
  }

  function button(label, onClick) {
    var b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    css(b, {
      flex: "0 0 auto",
      fontFamily: "system-ui, -apple-system, 'Noto Sans SC', sans-serif",
      fontSize: "15px",
      lineHeight: "1",
      padding: "10px 12px",
      color: "#eaf2ff",
      background: "#1d3352",
      border: "1px solid #33507a",
      borderRadius: "8px",
      cursor: "pointer",
      touchAction: "manipulation"
    });
    b.addEventListener("click", function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      onClick(ev);
    });
    return b;
  }

  function ensureBar() {
    if (bar) {
      return bar;
    }
    bar = document.createElement("div");
    bar.id = "cc-inputbar";
    css(bar, {
      position: "fixed",
      left: "0",
      right: "0",
      bottom: "0",
      zIndex: "1000003",
      display: "none",
      alignItems: "center",
      gap: "8px",
      padding: "10px 12px calc(10px + env(safe-area-inset-bottom))",
      background: "rgba(10, 18, 32, 0.96)",
      borderTop: "1px solid #2b3f5c",
      boxShadow: "0 -8px 24px rgba(0,0,0,0.45)",
      boxSizing: "border-box"
    });

    field = document.createElement("input");
    field.type = "text";
    field.id = "cc-input";
    field.setAttribute("autocomplete", "off");
    field.setAttribute("autocorrect", "off");
    field.setAttribute("autocapitalize", "characters");
    field.setAttribute("spellcheck", "false");
    field.setAttribute("enterkeyhint", "done");
    field.setAttribute("placeholder", "输入后点确定");
    css(field, {
      flex: "1 1 auto",
      minWidth: "0",
      fontFamily: "system-ui, -apple-system, 'Noto Sans SC', sans-serif",
      fontSize: "17px",
      letterSpacing: "0.08em",
      padding: "11px 12px",
      color: "#eaf2ff",
      background: "#16243a",
      border: "1px solid #3a5c8c",
      borderRadius: "8px",
      outline: "none",
      boxSizing: "border-box"
    });

    hintEl = document.createElement("div");
    hintEl.id = "cc-inputhint";
    css(hintEl, {
      position: "fixed",
      left: "12px",
      right: "12px",
      bottom: "calc(74px + env(safe-area-inset-bottom))",
      zIndex: "1000004",
      display: "none",
      fontFamily: "system-ui, -apple-system, 'Noto Sans SC', sans-serif",
      fontSize: "13px",
      color: "#ffd479",
      textShadow: "0 1px 3px rgba(0,0,0,0.7)"
    });

    bar.appendChild(field);
    bar.appendChild(
      button("粘贴", function () {
        pasteInto();
      })
    );
    bar.appendChild(
      button("确定", function () {
        push({ t: "key", k: "enter" });
        closeBar();
      })
    );
    bar.appendChild(
      button("取消", function () {
        // 只收起输入条并交回焦点，不能把 Esc 送给游戏（在大厅里会直接退回主菜单）
        push({ t: "blur" });
        closeBar();
      })
    );
    document.body.appendChild(bar);
    document.body.appendChild(hintEl);

    // 电脑浏览器里 SDL(emscripten) 在 window 上监听 keydown 并 preventDefault，
    // 会把输入框的字符插入、退格、Ctrl+V 粘贴全部吞掉（手机走软键盘 insertText
    // 才不受影响）。输入条内的键盘事件到此为止，不再冒泡到 window。
    ["keydown", "keyup", "keypress"].forEach(function (type) {
      bar.addEventListener(type, function (ev) {
        ev.stopPropagation();
      });
    });

    field.addEventListener("compositionstart", function () {
      composing = true;
    });
    field.addEventListener("compositionend", function () {
      composing = false;
      reportValue();
    });
    field.addEventListener("input", function () {
      if (composing) {
        return;
      }
      reportValue();
    });
    field.addEventListener("keydown", function (ev) {
      if (ev.isComposing || composing || ev.keyCode === 229) {
        return;
      }
      if (ev.key === "Enter") {
        ev.preventDefault();
        push({ t: "key", k: "enter" });
        closeBar();
      } else if (ev.key === "Escape") {
        ev.preventDefault();
        push({ t: "key", k: "escape" });
        closeBar();
      }
    });
    field.addEventListener("paste", function () {
      // 浏览器会把内容插进 input 并触发 input 事件，这里只阻止冒泡给 SDL 画布
      setTimeout(reportValue, 0);
    });
    return bar;
  }

  function showHint(text) {
    if (!hintEl) {
      return;
    }
    hintEl.textContent = text || "";
    hintEl.style.display = text ? "block" : "none";
    if (text) {
      clearTimeout(showHint._t);
      showHint._t = setTimeout(function () {
        hintEl.style.display = "none";
      }, 2600);
    }
  }

  function sanitize(text) {
    var out = String(text == null ? "" : text);
    if (activeKind === "code") {
      out = out.toUpperCase().replace(/[^0-9A-Z]/g, "");
    } else {
      out = out.replace(/[^\x21-\x7e]/g, "");
    }
    if (maxLen > 0 && out.length > maxLen) {
      out = out.slice(0, maxLen);
    }
    return out;
  }

  function reportValue() {
    if (!field) {
      return;
    }
    var clean = sanitize(field.value);
    if (clean !== field.value) {
      var pos = clean.length;
      field.value = clean;
      try {
        field.setSelectionRange(pos, pos);
      } catch (e) {}
    }
    push({ t: "set", s: clean });
  }

  function pasteInto() {
    var done = function (text) {
      if (text) {
        field.value = sanitize(text);
        reportValue();
        showHint("");
      } else {
        showHint("剪贴板为空，可长按输入框手动粘贴");
      }
    };
    var fallback = function () {
      showHint("浏览器不允许直接读取剪贴板，请长按输入框选择「粘贴」");
      try {
        field.focus();
      } catch (e) {}
    };
    try {
      if (navigator.clipboard && navigator.clipboard.readText) {
        navigator.clipboard.readText().then(done, fallback);
      } else {
        fallback();
      }
    } catch (e) {
      fallback();
    }
  }

  function muteCanvasFocus() {
    // 输入条打开期间把画布变成不可聚焦，pygbag 的 click→canvas.focus() 就不会
    // 把焦点从输入框抢走（否则手机键盘会立刻收起）
    var ids = ["canvas3d", "canvas"];
    for (var i = 0; i < ids.length; i++) {
      var el = document.getElementById(ids[i]);
      if (!el || el.getAttribute("data-cc-tabindex") !== null) {
        continue;
      }
      var tab = el.getAttribute("tabindex");
      el.setAttribute("data-cc-tabindex", tab === null ? "" : tab);
      el.removeAttribute("tabindex");
    }
  }

  function restoreCanvasFocus() {
    var ids = ["canvas3d", "canvas"];
    for (var i = 0; i < ids.length; i++) {
      var el = document.getElementById(ids[i]);
      if (!el) {
        continue;
      }
      var tab = el.getAttribute("data-cc-tabindex");
      if (tab === null) {
        continue;
      }
      el.removeAttribute("data-cc-tabindex");
      if (tab !== "") {
        el.setAttribute("tabindex", tab);
      }
    }
  }

  function openBar(kind, text, limit) {
    ensureBar();
    muteCanvasFocus();
    activeKind = kind;
    maxLen = Math.max(0, parseInt(limit, 10) || 0);
    field.value = sanitize(text || "");
    field.setAttribute(
      "placeholder",
      kind === "code" ? "6 位房间码" : "中继服务器地址"
    );
    bar.style.display = "flex";
    showHint("");
    var rotate = document.getElementById("cc-rotate");
    if (rotate) {
      rotate.style.display = "none";
    }
    // 必须在 pointerdown 的同一个任务里 focus，iOS 才会弹出软键盘
    try {
      field.focus({ preventScroll: true });
    } catch (e) {
      try {
        field.focus();
      } catch (e2) {}
    }
    var n = field.value.length;
    try {
      field.setSelectionRange(n, n);
    } catch (e3) {}
  }

  function closeBar() {
    activeKind = null;
    maxLen = 0;
    if (bar) {
      bar.style.display = "none";
    }
    showHint("");
    restoreCanvasFocus();
    var rotate = document.getElementById("cc-rotate");
    if (rotate) {
      rotate.style.display = "";
    }
    if (field && document.activeElement === field) {
      try {
        field.blur();
      } catch (e) {}
    }
  }

  function gameCanvas() {
    // pygbag 同时输出 #canvas（2D）与 #canvas3d（WebGL），实际可见的那个才是坐标基准
    var ids = ["canvas3d", "canvas"];
    var best = null;
    var bestArea = 0;
    for (var i = 0; i < ids.length; i++) {
      var el = document.getElementById(ids[i]);
      if (!el) {
        continue;
      }
      var rect = el.getBoundingClientRect();
      var style = window.getComputedStyle(el);
      var visible =
        !el.hidden &&
        style.display !== "none" &&
        style.visibility !== "hidden" &&
        rect.width > 1 &&
        rect.height > 1;
      if (visible && rect.width * rect.height > bestArea) {
        best = el;
        bestArea = rect.width * rect.height;
      }
    }
    return best || document.getElementById("canvas3d") || document.getElementById("canvas");
  }

  function hitZone(ev) {
    if (!hotzones.length) {
      return null;
    }
    var canvas = gameCanvas();
    if (!canvas) {
      return null;
    }
    var rect = canvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) {
      return null;
    }
    var nx = (ev.clientX - rect.left) / rect.width;
    var ny = (ev.clientY - rect.top) / rect.height;
    if (nx < 0 || nx > 1 || ny < 0 || ny > 1) {
      return null;
    }
    for (var i = 0; i < hotzones.length; i++) {
      var z = hotzones[i];
      if (nx >= z.x && nx <= z.x + z.w && ny >= z.y && ny <= z.y + z.h) {
        return z;
      }
    }
    return null;
  }

  function onPointerDown(ev) {
    if (!hotzones.length) {
      return;
    }
    if (bar && bar.contains(ev.target)) {
      return;
    }
    var zone = hitZone(ev);
    if (zone && zone.kind === "copy") {
      // 复制必须在用户手势的同一个任务里完成，iOS/Chrome 才允许写剪贴板
      var ok = window.ccInput.copyText(zone.copy || "");
      push({ t: ok ? "copied" : "copy_failed" });
      return;
    }
    if (zone) {
      if (zone.kind === activeKind && bar && bar.style.display !== "none") {
        // 已经在这个输入框里：只把焦点还给输入条，别把已输入的字符清空
        try {
          field.focus({ preventScroll: true });
        } catch (e) {}
        return;
      }
      push({ t: "focus", k: zone.kind });
      openBar(zone.kind, "", 0);
    } else if (activeKind !== null) {
      // 点到输入条外面：只收起输入条，不向游戏发送任何按键
      push({ t: "blur" });
      closeBar();
    }
  }

  window.addEventListener("pointerdown", onPointerDown, true);

  window.ccInput = {
    setHotzones: function (jsonText) {
      try {
        var zones = JSON.parse(String(jsonText || "[]"));
        hotzones = Array.isArray(zones) ? zones : [];
      } catch (e) {
        hotzones = [];
      }
      // 诊断用：把热区数量写到 <html data-cc-zones="N">，便于排查桥接是否连通
      try {
        document.documentElement.setAttribute(
          "data-cc-zones",
          String(hotzones.length)
        );
        document.documentElement.setAttribute(
          "data-cc-zones-json",
          JSON.stringify(hotzones)
        );
      } catch (e) {}
    },
    focus: function (kind, text, limit) {
      kind = String(kind || "");
      if (!kind) {
        closeBar();
        return;
      }
      if (activeKind === kind && bar && bar.style.display !== "none") {
        // 已经在编辑这个字段：只保证焦点，绝不重置已输入内容
        maxLen = Math.max(0, parseInt(limit, 10) || maxLen);
        try {
          field.focus({ preventScroll: true });
        } catch (e) {}
        return;
      }
      openBar(kind, text == null ? "" : String(text), limit);
    },
    blur: function () {
      closeBar();
    },
    clear: function () {
      closeBar();
      hotzones = [];
      queue = [];
    },
    copyText: function (text) {
      var value = String(text == null ? "" : text);
      if (!value) {
        return false;
      }
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(value);
          return true;
        }
      } catch (e) {}
      try {
        var ta = document.createElement("textarea");
        ta.value = value;
        ta.setAttribute("readonly", "true");
        ta.style.position = "fixed";
        ta.style.left = "-1000px";
        ta.style.top = "0";
        document.body.appendChild(ta);
        ta.select();
        var ok = document.execCommand("copy");
        document.body.removeChild(ta);
        return !!ok;
      } catch (e2) {
        return false;
      }
    },
    poll: function () {
      if (!queue.length) {
        return "";
      }
      var out = queue.join("\n");
      queue = [];
      return out;
    },
    activeKind: function () {
      return activeKind || "";
    }
  };
})();
