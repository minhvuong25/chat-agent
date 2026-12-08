/*! Shop chat widget. Add to any page:
 *   <script src="https://YOUR-CHAT-HOST/widget.js" data-token="SIGNED_TOKEN" data-name="Customer name"></script>
 * data-shop="my-shop" picks the shop (tenant); omitted = the default shop. Name, colour and greeting come from that shop's settings.
 * data-token is optional: without it the visitor chats as an anonymous guest (no orders/profile).
 * The chat always knows the page title and URL the visitor is on (sent each time the chat opens).
 * Optional: data-color="#0E7C86"  data-label="Chat with us"
 * API: ShopChat.open() | close() | toggle() | setToken(token, name)
 * Icons: paths from @ant-design/icons-svg (MessageOutlined, CloseOutlined).
 */
(function () {
  if (window.ShopChat) return;
  var script = document.currentScript;
  if (!script) return;
  var origin = new URL(script.src).origin;
  var cfg = { token: script.dataset.token || "", name: script.dataset.name || "",
              color: script.dataset.color || "#0E7C86", label: script.dataset.label || "Chat với trợ lý",
              shop: script.dataset.shop || "default" };
  var MSG = "M464 512a48 48 0 1096 0 48 48 0 10-96 0zm200 0a48 48 0 1096 0 48 48 0 10-96 0zm-400 0a48 48 0 1096 0 48 48 0 10-96 0zm661.2-173.6c-22.6-53.7-55-101.9-96.3-143.3a444.35 444.35 0 00-143.3-96.3C630.6 75.7 572.2 64 512 64h-2c-60.6.3-119.3 12.3-174.5 35.9a445.35 445.35 0 00-142 96.5c-40.9 41.3-73 89.3-95.2 142.8-23 55.4-34.6 114.3-34.3 174.9A449.4 449.4 0 00112 714v152a46 46 0 0046 46h152.1A449.4 449.4 0 00510 960h2.1c59.9 0 118-11.6 172.7-34.3a444.48 444.48 0 00142.8-95.2c41.3-40.9 73.8-88.7 96.5-142 23.6-55.2 35.6-113.9 35.9-174.5.3-60.9-11.5-120-34.8-175.6zm-151.1 438C704 845.8 611 884 512 884h-1.7c-60.3-.3-120.2-15.3-173.1-43.5l-8.4-4.5H188V695.2l-4.5-8.4C155.3 633.9 140.3 574 140 513.7c-.4-99.7 37.7-193.3 107.6-263.8 69.8-70.5 163.1-109.5 262.8-109.9h1.7c50 0 98.5 9.7 144.2 28.9 44.6 18.7 84.6 45.6 119 80 34.3 34.3 61.3 74.4 80 119 19.4 46.2 29.1 95.2 28.9 145.8-.6 99.6-39.7 192.9-110.1 262.7z", CLOSE = "M799.86 166.31c.02 0 .04.02.08.06l57.69 57.7c.04.03.05.05.06.08a.12.12 0 010 .06c0 .03-.02.05-.06.09L569.93 512l287.7 287.7c.04.04.05.06.06.09a.12.12 0 010 .07c0 .02-.02.04-.06.08l-57.7 57.69c-.03.04-.05.05-.07.06a.12.12 0 01-.07 0c-.03 0-.05-.02-.09-.06L512 569.93l-287.7 287.7c-.04.04-.06.05-.09.06a.12.12 0 01-.07 0c-.02 0-.04-.02-.08-.06l-57.69-57.7c-.04-.03-.05-.05-.06-.07a.12.12 0 010-.07c0-.03.02-.05.06-.09L454.07 512l-287.7-287.7c-.04-.04-.05-.06-.06-.09a.12.12 0 010-.07c0-.02.02-.04.06-.08l57.7-57.69c.03-.04.05-.05.07-.06a.12.12 0 01.07 0c.03 0 .05.02.09.06L512 454.07l287.7-287.7c.04-.04.06-.05.09-.06a.12.12 0 01.07 0z";
  function icon(d) {
    return '<svg viewBox="64 64 896 896" width="24" height="24" fill="currentColor" aria-hidden="true" focusable="false"><path d="' + d + '"></path></svg>';
  }

  var css = document.createElement("style");
  css.textContent =
    "#shopchat-launcher{position:fixed;right:20px;bottom:20px;z-index:2147483000;width:56px;height:56px;border-radius:50%;border:0;cursor:pointer;" +
    "background:" + cfg.color + ";color:#fff;display:flex;align-items:center;justify-content:center;box-shadow:0 6px 20px rgba(0,0,0,.22);}" +
    "#shopchat-launcher:focus-visible{outline:3px solid #17202B;outline-offset:3px}" +
    "#shopchat-panel{position:fixed;right:20px;bottom:88px;z-index:2147483000;width:380px;height:min(640px,calc(100vh - 108px));display:none;" +
    "border-radius:16px;overflow:hidden;background:#fff;box-shadow:0 12px 40px rgba(0,0,0,.28);}" +
    "#shopchat-panel iframe{width:100%;height:100%;border:0;display:block}" +
    "@media (max-width:480px){#shopchat-panel{inset:0;width:100%;height:100%;border-radius:0}#shopchat-launcher.is-open{display:none}}";
  document.head.appendChild(css);

  var btn = document.createElement("button");
  btn.id = "shopchat-launcher"; btn.type = "button";
  btn.setAttribute("aria-label", cfg.label); btn.setAttribute("aria-expanded", "false"); btn.setAttribute("aria-controls", "shopchat-panel");
  btn.innerHTML = icon(MSG);
  var panel = document.createElement("div");
  panel.id = "shopchat-panel"; panel.setAttribute("role", "dialog"); panel.setAttribute("aria-label", cfg.label);
  btn.style.display = "none";  // shown once we know the shop's colour (or that the shop is switched off)
  document.body.appendChild(panel); document.body.appendChild(btn);
  function showLauncher() { btn.style.display = ""; }  // back to the stylesheet (its mobile rule hides the button while open)
  fetch(origin + "/api/brand?shop=" + encodeURIComponent(cfg.shop)).then(function (r) { return r.json(); }).then(function (b) {
    if (b.enabled === false) return;  // unknown shop or switched off: no launcher at all
    if (b.color && !script.dataset.color) { cfg.color = b.color; btn.style.background = b.color; }
    if (b.bot_name && !script.dataset.label) { cfg.label = "Chat với " + b.bot_name; btn.setAttribute("aria-label", cfg.label); panel.setAttribute("aria-label", cfg.label); }
    showLauncher();
  }).catch(showLauncher);  // network trouble: show the default launcher rather than nothing

  var frame = null;
  function src() {
    var h = [];
    if (cfg.token) h.push("t=" + encodeURIComponent(cfg.token));
    if (cfg.name) h.push("n=" + encodeURIComponent(cfg.name));
    return origin + "/embed?shop=" + encodeURIComponent(cfg.shop) + (h.length ? "#" + h.join("&") : "");
  }
  function build() {
    frame = document.createElement("iframe");
    frame.title = cfg.label; frame.src = src();
    frame.setAttribute("allow", "clipboard-write");
    frame.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox");
    panel.appendChild(frame);
  }
  // tell the chat which page the visitor is on (sent when the chat loads and every time it is opened)
  function sendPage() {
    // visible text of the page (first ~3000 chars): lets the bot answer about ANY page without crawling it
    var text = ((document.body && document.body.innerText) || "").replace(/\s+/g, " ").trim().slice(0, 3000);
    if (frame && frame.contentWindow) frame.contentWindow.postMessage({ type: "shopchat:page", url: location.href, title: document.title, text: text }, origin);
  }
  var isOpen = false;
  function open() {
    if (!frame) build(); else sendPage();
    panel.style.display = "block"; btn.classList.add("is-open"); btn.setAttribute("aria-expanded", "true");
    btn.innerHTML = icon(CLOSE); isOpen = true;
    setTimeout(function () { try { frame.focus(); } catch (e) {} }, 50);
  }
  function close() {
    panel.style.display = "none"; btn.classList.remove("is-open"); btn.setAttribute("aria-expanded", "false");
    btn.innerHTML = icon(MSG); isOpen = false; btn.focus();
  }
  btn.addEventListener("click", function () { isOpen ? close() : open(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && isOpen) close(); });
  window.addEventListener("message", function (e) {
    if (e.origin !== origin || !e.data) return;
    if (e.data.type === "shopchat:close") close();
    if (e.data.type === "shopchat:ready") sendPage();
  });

  window.ShopChat = {
    open: open, close: close, toggle: function () { isOpen ? close() : open(); },
    setToken: function (token, name) {
      cfg.token = token || ""; cfg.name = name || cfg.name;
      if (frame) { frame.src = src(); }  // reload with the new customer
    },
  };
})();
