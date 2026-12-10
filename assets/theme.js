/* v0.27 decision: device-local day 06:00–17:59, night 18:00–05:59. */
document.documentElement.classList.add("js");
function syncTheme() {
  const hours = new Date().getHours();
  document.documentElement.dataset.theme = hours >= 6 && hours < 18 ? "light" : "dark";
}
syncTheme();
setInterval(syncTheme, 1000);
document.addEventListener("visibilitychange", syncTheme);
window.addEventListener("pageshow", syncTheme);

