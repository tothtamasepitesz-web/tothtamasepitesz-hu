/* Látogatottságmérés (Google Analytics 4) – csak hozzájárulás után töltődik be.
   A döntés ugyanabban a kulcsban tárolódik, mint az ajánlatkérő oldalon (tt_consent),
   így a látogatónak a honlapon csak egyszer kell választania. */
(function () {
  var GA = "G-DWF0TDQXNE", KEY = "tt_consent", YEAR = 31536000000;
  window.dataLayer = window.dataLayer || [];
  function gtag() { dataLayer.push(arguments); }
  if (typeof window.gtag !== "function") window.gtag = gtag;

  function stored() {
    try {
      var v = JSON.parse(localStorage.getItem(KEY) || "null");
      if (v && Date.now() - v.t < YEAR) return v.s;
    } catch (e) {}
    return null;
  }
  function start() {
    if (window.ttGA) return;
    window.ttGA = true;
    gtag("consent", "default", { ad_storage: "granted", ad_user_data: "granted", ad_personalization: "granted", analytics_storage: "granted" });
    var s = document.createElement("script");
    s.async = true;
    s.src = "https://www.googletagmanager.com/gtag/js?id=" + GA;
    document.head.appendChild(s);
    gtag("js", new Date());
    gtag("config", GA);
  }
  var bar = null;
  function decide(s) {
    try { localStorage.setItem(KEY, JSON.stringify({ s: s, t: Date.now() })); } catch (e) {}
    window.ttConsent = s;
    if (bar) { bar.parentNode.removeChild(bar); bar = null; }
    if (s === "granted") start();
    else if (window.ttGA) gtag("consent", "update", { ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied", analytics_storage: "denied" });
    if (location.hash === "#sutik" && history.replaceState) history.replaceState(null, "", location.pathname + location.search);
  }
  function show() {
    if (bar) return;
    bar = document.createElement("div");
    bar.setAttribute("role", "dialog");
    bar.setAttribute("aria-label", "Sütik és látogatottságmérés");
    bar.style.cssText = "position:fixed;left:12px;right:12px;bottom:12px;max-width:560px;margin:0 auto;background:#fff;color:#3a3a3a;border-radius:12px;box-shadow:0 12px 40px rgba(14,16,17,.22);padding:16px 18px;z-index:9999;font-size:14px;line-height:1.5";
    bar.innerHTML = '<b style="display:block;margin-bottom:6px;color:#0e1011">Sütik és látogatottságmérés</b>' +
      'Az oldal látogatottságát a Google Analytics sütikkel méri, hogy lássuk, mely tartalmak hasznosak. Ehhez az Ön hozzájárulása szükséges; elutasítás esetén az oldal ugyanúgy működik. Részletek: ' +
      '<a href="/adatkezelesi-tajekoztato/" style="color:#1f3a5f">Adatkezelési tájékoztató</a>.' +
      '<div style="display:flex;gap:10px;justify-content:flex-end;margin-top:12px">' +
      '<button type="button" data-c="denied" style="font:inherit;padding:9px 16px;border-radius:8px;cursor:pointer;border:1px solid #1f3a5f;background:#fff;color:#1f3a5f">Elutasítom</button>' +
      '<button type="button" data-c="granted" style="font:inherit;padding:9px 16px;border-radius:8px;cursor:pointer;border:1px solid #1f3a5f;background:#1f3a5f;color:#fff">Elfogadom</button></div>';
    bar.addEventListener("click", function (e) {
      var c = e.target && e.target.getAttribute && e.target.getAttribute("data-c");
      if (c) decide(c);
    });
    document.body.appendChild(bar);
  }
  function ready(fn) { if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", fn); else fn(); }

  var s = stored();
  window.ttConsent = s || "denied";
  if (s === "granted") start();
  else if (s === null) ready(show);
  /* A döntés bármikor módosítható: az oldal címe után írt #sutik újra megjeleníti a sávot. */
  function hash() { if (location.hash === "#sutik") ready(show); }
  window.addEventListener("hashchange", hash); hash();
})();
