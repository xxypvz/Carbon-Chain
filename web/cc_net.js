/* 《碳链》网页版联机桥接：把浏览器 WebSocket 封装成 window.ccNet，
   供 src/modules/net.py 的 JsWsConnection 在 pygbag 中调用。
   由 tools/build_web.py 注入 index.html，同一中继 server/relay.py 互通。 */
(function () {
  "use strict";
  var state = {
    ws: null,
    queue: [],
    open: false,
    error: null,
    onopen: null,
    onmessage: null,
    onclose: null,
    onerror: null
  };

  function push(obj) {
    state.queue.push(JSON.stringify(obj));
  }

  window.ccNet = {
    connect: function (url) {
      try {
        this.close();
      } catch (e) {}
      state.queue = [];
      state.open = false;
      state.error = null;
      var ws;
      try {
        ws = new WebSocket(url);
      } catch (e) {
        state.error = String(e);
        push({ t: "__error" });
        return;
      }
      state.ws = ws;
      ws.onopen = function () {
        state.open = true;
        push({ t: "__open" });
      };
      ws.onmessage = function (ev) {
        if (typeof ev.data === "string") {
          state.queue.push(ev.data);
        }
      };
      ws.onerror = function () {
        state.error = "network error";
        if (!state.open) {
          push({ t: "__error" });
        }
      };
      ws.onclose = function () {
        var was = state.open;
        state.open = false;
        if (state.ws === ws) {
          state.ws = null;
        }
        if (was) {
          push({ t: "__close" });
        } else {
          push({ t: "__close" });
        }
      };
    },
    poll: function () {
      if (!state.queue.length) {
        return "";
      }
      var out = state.queue.join("\n");
      state.queue = [];
      return out;
    },
    send: function (text) {
      if (!state.ws || state.ws.readyState !== 1) {
        return false;
      }
      state.ws.send(String(text));
      return true;
    },
    close: function () {
      var ws = state.ws;
      state.ws = null;
      state.open = false;
      if (ws) {
        ws.onopen = null;
        ws.onmessage = null;
        ws.onerror = null;
        ws.onclose = null;
        try {
          ws.close(1000);
        } catch (e) {}
      }
    },
    isOpen: function () {
      return !!state.open;
    },
    lastError: function () {
      return state.error || "";
    },
    defaultRelay: function () {
      return typeof window.CC_DEFAULT_RELAY === "string" ? window.CC_DEFAULT_RELAY : "";
    }
  };
})();
