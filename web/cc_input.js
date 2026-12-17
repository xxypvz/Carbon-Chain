/* 《碳链》网页版文本输入桥：把大厅的服务器地址 / 房间码输入接到一个隐藏的
   <input> 上，兼容桌面中文输入法、Ctrl+V 粘贴与手机软键盘。
   由 tools/build_web.py 注入 index.html，供 src/modules/web_bridge.py 在主线程轮询。 */
(function () {
  "use strict";
  var queue = [];
  var hotzones = [];
  var input = null;
  var activeKind = null;
  var composing = false;

  function push(obj) {
    queue.push(JSON.stringify(obj));
  }

  function ensureInput() {
    if (input) {
      return input;
    }
    input = document.createElement("input");
    input.type = "text";
    input.id = "cc-input";
    input.setAttribute("autocomplete", "off");
    input.setAttribute("autocorrect", "off");
    input.setAttribute("autocapitalize", "off");
    input.setAttribute("spellcheck", "false");
    input.setAttribute("aria-hidden", "true");
    input.setAttribute("tabindex", "-1");
    input.style.position = "fixed";
    input.style.left = "0px";
    input.style.top = "0px";
    input.style.width = "2px";
    input.style.height = "2px";
    input.style.opacity = "0";
    input.style.fontSize = "16px";
    input.style.border = "0";
    input.style.padding = "0";
    input.style.margin = "0";
    input.style.outline = "none";
    input.style.background = "transparent";
    input.style.color = "transparent";
    input.style.caretColor = "transparent";
    input.style.zIndex = "20";
    input.style.pointerEvents = "none";
    document.body.appendChild(input);

    // 输入框聚焦期间阻止 pygbag 运行时的 MM.focus_handler 在画布
    // click/mouseenter 时调用 canvas.focus() 把焦点抢回去（会导致误报 blur）
    var canvasEl = document.getElementById("canvas");
    if (canvasEl && !canvasEl.__ccInputGuard) {
      canvasEl.__ccInputGuard = true;
      var guardFocus = function (ev) {
        if (activeKind !== null) {
          ev.stopImmediatePropagation();
          ev.stopPropagation();
        }
      };
      canvasEl.addEventListener("click", guardFocus, true);
      canvasEl.addEventListener("mouseenter", guardFocus, true);
    }

    input.addEventListener("compositionstart", function () {
      composing = true;
    });
    input.addEventListener("compositionend", function (ev) {
      composing = false;
      var text = ev.data || input.value || "";
      input.value = "";
      if (text) {
        push({ t: "text", s: text });
      }
    });
    input.addEventListener("input", function () {
      if (composing) {
        return;
      }
      var text = input.value || "";
      if (!text) {
        return;
      }
      input.value = "";
      push({ t: "text", s: text });
    });
    input.addEventListener("keydown", function (ev) {
      if (ev.isComposing || composing || ev.keyCode === 229) {
        // 输入法组合期间的按键不要冒泡到画布（否则 SDL 会误删/误触发）
        ev.stopPropagation();
        return;
      }
      var handled = true;
      if (ev.key === "Enter") {
        push({ t: "key", k: "enter" });
      } else if (ev.key === "Backspace") {
        push({ t: "key", k: "backspace" });
      } else if (ev.key === "Escape") {
        push({ t: "key", k: "escape" });
      } else {
        handled = false;
      }
      if (handled) {
        ev.preventDefault();
        ev.stopPropagation();
      }
    });
    input.addEventListener("beforeinput", function (ev) {
      if (ev.inputType === "deleteContentBackward") {
        // 隐藏输入框始终为空，手机软键盘的退格只能在这里捕获
        push({ t: "key", k: "backspace" });
        ev.preventDefault();
      }
    });
    input.addEventListener("paste", function (ev) {
      // 让浏览器正常插入并触发 input 事件，只是不再冒泡给 SDL
      ev.stopPropagation();
    });
    input.addEventListener("blur", function () {
      if (activeKind === null) {
        return;
      }
      // 非主动失焦（运行时抢焦点 / 窗口焦点变化）：下一拍把焦点拿回来，
      // 不向 Python 上报 blur，避免输入框被悄悄关掉
      setTimeout(function () {
        if (activeKind !== null && document.activeElement !== input) {
          try {
            input.focus({ preventScroll: true });
          } catch (e) {
            try {
              input.focus();
            } catch (e2) {}
          }
        }
      }, 0);
    });
    return input;
  }

  function hitZone(ev) {
    if (!hotzones.length) {
      return null;
    }
    var canvas = document.getElementById("canvas");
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
        return z.kind;
      }
    }
    return null;
  }

  function focusInput(kind, ev) {
    var el = ensureInput();
    activeKind = kind;
    if (ev) {
      // 隐藏输入框挪到点击处，避免手机键盘弹起时把画布滚走
      el.style.left = Math.max(0, Math.round(ev.clientX)) + "px";
      el.style.top = Math.max(0, Math.round(ev.clientY)) + "px";
    }
    try {
      el.focus({ preventScroll: true });
    } catch (e) {
      try {
        el.focus();
      } catch (e2) {}
    }
  }

  function userBlur() {
    activeKind = null;
    if (input && document.activeElement === input) {
      try {
        input.blur();
      } catch (e) {}
    }
  }

  function onPointerDown(ev) {
    if (!hotzones.length) {
      return;
    }
    var kind = hitZone(ev);
    if (kind) {
      focusInput(kind, ev);
      push({ t: "focus", k: kind });
    } else if (activeKind !== null || (input && document.activeElement === input)) {
      userBlur();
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
    },
    focus: function (kind) {
      kind = String(kind || "");
      if (!kind) {
        userBlur();
        return;
      }
      if (activeKind === kind && input && document.activeElement === input) {
        return;
      }
      focusInput(kind, null);
    },
    blur: function () {
      userBlur();
    },
    clear: function () {
      userBlur();
      hotzones = [];
      queue = [];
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
