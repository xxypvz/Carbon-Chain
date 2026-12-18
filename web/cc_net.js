/* 《碳链》网页版联机桥接：把浏览器 WebSocket 封装成 window.ccNet，
   供 src/modules/net.py 的 JsWsConnection 在 pygbag 中调用。

   两种传输：
   1) 普通中继 server/relay.py：直连 ws:// / wss://，协议见 relay.py；
   2) 免服务器模式：地址形如 wss://<broker>/mqtt 时，用内置的最小 MQTT 3.1.1
      客户端把同一套中继协议映射到公共 MQTT 主题（房间码即主题后缀），
      不需要自己部署中继，任何设备都能互连。 */
(function () {
  "use strict";

  var state = {
    ws: null,
    queue: [],
    open: false,
    error: null
  };

  var MQTT_PATH = /^wss?:\/\/[^/]+\/mqtt\/?$/i;
  var ROOM_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
  var ROOM_CODE_LEN = 6;
  var TOPIC_PREFIX = "carbonchain/v1/r/";

  var mq = {
    active: false,
    ws: null,
    buf: new Uint8Array(0),
    clientId: "",
    topic: "",
    room: "",
    role: "",
    pingTimer: 0,
    packetId: 1
  };

  function push(obj) {
    state.queue.push(JSON.stringify(obj));
  }

  function enc(s) {
    return new TextEncoder().encode(s);
  }

  function utf8Len(s) {
    return enc(s).length;
  }

  function strBytes(s) {
    var b = enc(s);
    var out = [b.length >> 8, b.length & 0xff];
    for (var i = 0; i < b.length; i += 1) {
      out.push(b[i]);
    }
    return out;
  }

  function remLen(n) {
    var out = [];
    do {
      var d = n % 128;
      n = Math.floor(n / 128);
      if (n > 0) {
        d = d | 128;
      }
      out.push(d);
    } while (n > 0);
    return out;
  }

  function buildPacket(type, body) {
    var head = [type].concat(remLen(body.length));
    var out = new Uint8Array(head.length + body.length);
    out.set(head, 0);
    out.set(body, head.length);
    return out;
  }

  function concat(a, b) {
    var out = new Uint8Array(a.length + b.length);
    out.set(a, 0);
    out.set(b, a.length);
    return out;
  }

  function sendPacket(bytes) {
    if (!mq.ws || mq.ws.readyState !== 1) {
      return false;
    }
    try {
      mq.ws.send(bytes);
      return true;
    } catch (e) {
      return false;
    }
  }

  function randomCode() {
    var out = "";
    for (var i = 0; i < ROOM_CODE_LEN; i += 1) {
      out += ROOM_ALPHABET.charAt(
        Math.floor(Math.random() * ROOM_ALPHABET.length)
      );
    }
    return out;
  }

  function randomId() {
    var out = "cc";
    for (var i = 0; i < 10; i += 1) {
      out += Math.floor(Math.random() * 16).toString(16);
    }
    return out;
  }

  function mqttSubscribe() {
    if (!mq.topic) {
      return;
    }
    var pid = mq.packetId;
    mq.packetId = (mq.packetId % 65535) + 1;
    var body = [pid >> 8, pid & 0xff].concat(strBytes(mq.topic), [0]);
    sendPacket(buildPacket(0x82, body));
  }

  function mqttPublish(payloadObj) {
    if (!mq.topic) {
      return;
    }
    var body = strBytes(mq.topic);
    var text = JSON.stringify(payloadObj);
    var data = enc(text);
    var all = new Uint8Array(body.length + data.length);
    all.set(body, 0);
    all.set(data, body.length);
    sendPacket(buildPacket(0x30, all));
  }

  function mqttPing() {
    sendPacket(new Uint8Array([0xc0, 0x00]));
  }

  function handleMqttPayload(text) {
    var msg;
    try {
      msg = JSON.parse(text);
    } catch (e) {
      return;
    }
    if (!msg || typeof msg !== "object") {
      return;
    }
    if (msg.f && msg.f === mq.clientId) {
      return; // broker 会把消息回显给自己，跳过
    }
    if (msg.k === "join") {
      if (mq.role === "host") {
        push({ t: "peer_joined" });
        mqttPublish({ f: mq.clientId, k: "here" });
      }
      return;
    }
    if (msg.k === "here") {
      return;
    }
    if (msg.k === "leave") {
      push({ t: "peer_left" });
      return;
    }
    if (msg.k === "peer") {
      push({ t: "peer", data: msg.d });
    }
  }

  function handleMqttBytes(chunk) {
    mq.buf = concat(mq.buf, new Uint8Array(chunk));
    for (;;) {
      if (mq.buf.length < 2) {
        return;
      }
      var type = mq.buf[0];
      var mul = 1;
      var len = 0;
      var i = 1;
      var digit = 0;
      do {
        if (i >= mq.buf.length) {
          return;
        }
        digit = mq.buf[i];
        len += (digit & 127) * mul;
        mul *= 128;
        i += 1;
      } while (digit & 128);
      if (mq.buf.length < i + len) {
        return;
      }
      var body = mq.buf.slice(i, i + len);
      mq.buf = mq.buf.slice(i + len);
      if (type === 0x20) {
        if (body.length >= 2 && body[1] === 0) {
          state.open = true;
          state.error = null;
          push({ t: "__open" });
          if (mq.pingTimer) {
            clearInterval(mq.pingTimer);
          }
          mq.pingTimer = setInterval(mqttPing, 30000);
        } else {
          state.error = "mqtt refused " + (body.length > 1 ? body[1] : "?");
          push({ t: "__error" });
          closeMqtt();
        }
      } else if (type === 0x30) {
        if (body.length < 2) {
          continue;
        }
        var tlen = (body[0] << 8) | body[1];
        var rest = body.slice(2 + tlen);
        try {
          handleMqttPayload(new TextDecoder().decode(rest));
        } catch (e) {}
      }
    }
  }

  function closeMqtt() {
    if (mq.pingTimer) {
      clearInterval(mq.pingTimer);
      mq.pingTimer = 0;
    }
    var ws = mq.ws;
    mq.ws = null;
    mq.active = false;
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
  }

  function connectMqtt(url) {
    closeMqtt();
    mq.active = true;
    mq.buf = new Uint8Array(0);
    mq.clientId = randomId();
    mq.topic = "";
    mq.room = "";
    mq.role = "";
    state.open = false;
    state.error = null;
    var ws;
    try {
      ws = new WebSocket(url, "mqtt");
    } catch (e) {
      state.error = String(e);
      push({ t: "__error" });
      return;
    }
    ws.binaryType = "arraybuffer";
    mq.ws = ws;
    ws.onopen = function () {
      var body = strBytes("MQTT").concat(
        [4, 0x02, 0x00, 60],
        strBytes(mq.clientId)
      );
      sendPacket(buildPacket(0x10, body));
    };
    ws.onmessage = function (ev) {
      if (ev.data && typeof ev.data !== "string") {
        handleMqttBytes(ev.data);
      }
    };
    ws.onerror = function () {
      state.error = "network error";
      if (!state.open) {
        push({ t: "__error" });
      }
    };
    ws.onclose = function () {
      state.open = false;
      push({ t: "__close" });
    };
  }

  function mqttSend(text) {
    var msg;
    try {
      msg = JSON.parse(String(text));
    } catch (e) {
      return true;
    }
    if (!msg || typeof msg !== "object") {
      return true;
    }
    var kind = msg.t;
    if (kind === "create") {
      mq.room = randomCode();
      mq.topic = TOPIC_PREFIX + mq.room;
      mq.role = "host";
      mqttSubscribe();
      push({ t: "created", room: mq.room });
      return true;
    }
    if (kind === "join") {
      var code = String(msg.room || "").toUpperCase();
      var ok = true;
      for (var i = 0; i < code.length; i += 1) {
        if (ROOM_ALPHABET.indexOf(code.charAt(i)) < 0) {
          ok = false;
        }
      }
      if (!ok || code.length !== ROOM_CODE_LEN) {
        push({ t: "error", code: "bad_request" });
        return true;
      }
      mq.room = code;
      mq.topic = TOPIC_PREFIX + code;
      mq.role = "guest";
      mqttSubscribe();
      push({ t: "joined", room: code });
      mqttPublish({ f: mq.clientId, k: "join" });
      return true;
    }
    if (kind === "leave") {
      if (mq.room) {
        mqttPublish({ f: mq.clientId, k: "leave" });
      }
      mq.room = "";
      mq.topic = "";
      mq.role = "";
      return true;
    }
    if (kind === "ping") {
      push({ t: "pong" });
      return true;
    }
    if (kind === "to_peer") {
      mqttPublish({ f: mq.clientId, k: "peer", d: msg.data });
      return true;
    }
    return true;
  }

  window.ccNet = {
    connect: function (url) {
      try {
        this.close();
      } catch (e) {}
      state.queue = [];
      state.open = false;
      state.error = null;
      if (MQTT_PATH.test(String(url || ""))) {
        connectMqtt(String(url));
        return;
      }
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
        state.open = false;
        if (state.ws === ws) {
          state.ws = null;
        }
        push({ t: "__close" });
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
      if (mq.active) {
        return mqttSend(text);
      }
      if (!state.ws || state.ws.readyState !== 1) {
        return false;
      }
      state.ws.send(String(text));
      return true;
    },
    close: function () {
      if (mq.active) {
        try {
          if (mq.room) {
            mqttPublish({ f: mq.clientId, k: "leave" });
          }
        } catch (e) {}
        closeMqtt();
        return;
      }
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
      return typeof window.CC_DEFAULT_RELAY === "string"
        ? window.CC_DEFAULT_RELAY
        : "";
    }
  };
})();
