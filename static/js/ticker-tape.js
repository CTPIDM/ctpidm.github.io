/* Ticker tape: loads the TradingView Ticker Tape widget and feeds it the
   UFOD + top-holdings config. The config lives here (not in a template)
   because Hugo's template parser rejects bare JSON inside a <script> tag.
   Symbols are UFOD (Tuttle Capital UFO Disclosure ETF) plus its top
   publicly traded holdings, in fund weight order. SpaceX is held by the
   fund but is private, so it has no ticker and is not listed. Edit the
   symbols array below to change what scrolls. */
(function () {
  function loadTicker() {
    var container = document.querySelector(".ticker-tape .tradingview-widget-container");
    if (!container) return;
    if (container.querySelector("script[src*='embed-widget-ticker-tape']")) return;
    var config = {
      symbols: [
        { proName: "BATS:UFOD", title: "UFOD" },
        { proName: "NASDAQ:PLTR", title: "Palantir" },
        { proName: "NYSE:AMTM", title: "Amentum" },
        { proName: "NYSE:TDY", title: "Teledyne" },
        { proName: "NYSE:COHR", title: "Coherent" },
        { proName: "NYSE:MTRN", title: "Materion" },
        { proName: "NYSE:CACI", title: "CACI" },
        { proName: "NYSE:LHX", title: "L3Harris" },
        { proName: "NYSE:KEYS", title: "Keysight" },
        { proName: "NYSE:RTX", title: "RTX" }
      ],
      colorTheme: "dark",
      isTransparent: false,
      displayMode: "adaptive",
      locale: "en"
    };
    var s = document.createElement("script");
    s.type = "text/javascript";
    s.async = true;
    s.src = "https://s3.tradingview.com/external-embedding/embed-widget-ticker-tape.js";
    s.textContent = JSON.stringify(config);
    container.appendChild(s);
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", loadTicker);
  } else {
    loadTicker();
  }
})();
