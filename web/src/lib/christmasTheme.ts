/** The Christmas theme: its colours, when it is on by itself, and the script that applies it before the first paint. */

export const THEME_MODE_KEY = "ryurex-theme-mode";
export const CHRISTMAS_SNOW_KEY = "ryurex-christmas-snow";

export const CHRISTMAS_PALETTE = {
  bg: "#0a1a15",
  panel: "#12291f",
  panel2: "#18352a",
  hoverBg: "#1d4033",
  dashboardBg: "#0a1a15",
  navBg: "#0d221b",
  chartBg: "#0d211a",
  chartGrid: "#234236",
  chartAxis: "#a9c2b5",
  input: "#0f241c",
  text: "#f3f7f2",
  accent: "#f2c14e",
  border: "#2a4a3e",
  brand: "#f2c14e",
  muted: "#a9c2b5",
  ok: "#5fe0a0",
  warn: "#ffb454",
  bad: "#ff8f86",
  gold: "#f2c14e",
  radius: "0.75rem",
};

/** 1 December up to and including 6 January, in the visitor's own time zone. */
export function isChristmasSeason(date: Date = new Date()): boolean {
  const month = date.getMonth();
  return month === 11 || (month === 0 && date.getDate() <= 6);
}

/** The theme for someone who never picked one. A picked theme always wins over this. */
export function defaultThemeMode(date: Date = new Date()): "christmas" | "night" {
  return isChristmasSeason(date) ? "christmas" : "night";
}

/**
 * Inline script for <head>: sets the saved theme, or the seasonal one, before the first paint so nothing flashes.
 * It repeats the date rule above, because no module is loaded yet at that point.
 */
export const THEME_BOOTSTRAP_SCRIPT = `(function(){try{var m=localStorage.getItem('${THEME_MODE_KEY}');var d=new Date();if(!m&&(d.getMonth()===11||(d.getMonth()===0&&d.getDate()<=6))){m='christmas'}var P=JSON.parse(localStorage.getItem('ryurex-theme-palettes')||'null');var K={bg:'bg',panel:'panel',panel2:'panel-2',hoverBg:'hover-bg',dashboardBg:'dashboard-bg',navBg:'nav-bg',chartBg:'chart-bg',chartGrid:'chart-grid',chartAxis:'chart-axis',input:'input',text:'text',accent:'accent',border:'border',brand:'brand',muted:'muted',ok:'ok',warn:'warn',bad:'bad',gold:'gold',radius:'radius',footerBg:'footer-bg',footerCard:'footer-card-bg'};var r=document.documentElement;if(localStorage.getItem('${CHRISTMAS_SNOW_KEY}')==='0'){r.dataset.snow='off'}if(m&&/^[a-zA-Z0-9]+$/.test(m)){r.dataset.theme=m;var q=(P&&P[m])||(m==='christmas'?${JSON.stringify(CHRISTMAS_PALETTE)}:null);if(q&&typeof q==='object'){Object.keys(K).forEach(function(k){var v=q[k];if(typeof v==='string'&&/^(#[0-9a-fA-F]{3,8}|[0-9.]+rem)$/.test(v)){r.style.setProperty('--'+K[k],v)}});if(q.bg&&q.panel){r.style.setProperty('--bg-grad','radial-gradient(circle at 20% -10%, '+q.panel+', '+q.bg+' 45%)')}}}}catch(e){}})();`;
