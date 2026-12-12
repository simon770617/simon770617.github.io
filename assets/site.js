(() => {
  "use strict";
  const doc = document;
  const body = doc.body;
  const page = body.dataset.page;
  const lang = body.dataset.language;
  const anchorMap = {
    game: "game-studies", film: "genre-film-studies", troll: "internet-trolling",
    religion: "religion-communication", disaster: "disaster-risk-communication",
  };
  const navigation = doc.querySelector("#navigation");
  const journalRoute = navigation.querySelector('a[href$="/journal/"]') ? "journal" : "profile";
  const legacy = {home:"",profile:"profile",research:"research",works:"publications",
    projects:"projects",teaching:"teaching",engage:"engagement",journal:journalRoute,cv:"cv"};
  const legacyTabs = new Set(["topics","methods","projects","works"]);
  function stored(area, key, value) {
    try {
      const store = window[area];
      if (value !== undefined) store.setItem(key, value);
      return store.getItem(key);
    } catch {
      return null;
    }
  }
  function localHash() {
    try { return decodeURIComponent(location.hash.slice(1)); } catch { return ""; }
  }

  let legacyRedirectPending = false;
  function redirectLegacy() {
    if (legacyRedirectPending) return true;
    const old = localHash().split("/");
    if (page !== "home" || !Object.hasOwn(legacy, old[0])
        || (old.length !== 1 && (old[0] !== "research" || old.length > 3))) return false;
    const slug = legacy[old[0]];
    const preferred = stored("localStorage","play-care-language");
    const to = new URL(location.href);
    to.pathname = (lang === "en" || preferred === "en" ? "/en/" : "/") + (slug ? slug+"/" : "");
    to.hash = old[0] === "research" && anchorMap[old[1]] ? anchorMap[old[1]] : "";
    if (to.hash && legacyTabs.has(old[2])) to.searchParams.set("tab",old[2]);
    if (to.href !== location.href) {
      legacyRedirectPending = true;
      location.replace(to);
      return true;
    }
    return false;
  }
  if (redirectLegacy()) return;

  const trigger = doc.querySelector(".menu");
  function closeMenu(refocus = false) {
    navigation.classList.remove("open");
    trigger.setAttribute("aria-expanded","false");
    if (refocus) trigger.focus();
  }
  trigger.addEventListener("click", () => {
    const active = navigation.classList.toggle("open");
    trigger.setAttribute("aria-expanded", String(active));
  });
  navigation.addEventListener("click", e => { if (e.target.closest("a")) closeMenu(); });
  doc.addEventListener("keydown", e => {
    if (e.key === "Escape" && trigger.getAttribute("aria-expanded") === "true") closeMenu(true);
  });
  const switcher = doc.querySelector("#language-switch");
  function updateLanguageLink() {
    const target = new URL(body.dataset.otherPath,location.origin);
    target.search = location.search;
    target.hash = location.hash;
    switcher.href = target.pathname + target.search + target.hash;
  }
  switcher.addEventListener("click", () => {
    stored("localStorage","play-care-language",lang === "en" ? "zh" : "en");
  });

  const tabs = [...doc.querySelectorAll("[data-tabs]")];
  function selectTab(control, key) {
    const buttons = [...control.querySelectorAll("[data-tab]")];
    const chosen = buttons.find(b => b.dataset.tab === key) || buttons[0];
    for (const button of buttons) {
      const active = button === chosen;
      button.setAttribute("aria-selected",String(active));
      button.tabIndex=active ? 0 : -1;
    }
    for (const panel of control.querySelectorAll("[data-tab-panel]")) {
      panel.hidden = panel.dataset.tabPanel !== chosen.dataset.tab;
    }
  }
  function updateTab(control, button, method="pushState") {
    selectTab(control, button.dataset.tab);
    const url = new URL(location.href);
    url.searchParams.set("tab",button.dataset.tab);
    history[method](null,"",url);
    updateLanguageLink();
  }
  for (const control of tabs) {
    control.addEventListener("click", e => {
      const b=e.target.closest("[data-tab]");
      if (b) updateTab(control,b);
    });
    control.addEventListener("keydown", e => {
      const b=e.target.closest("[data-tab]");
      if (!b || !["ArrowLeft","ArrowRight","Home","End"].includes(e.key)) return;
      e.preventDefault();
      const buttons=[...control.querySelectorAll("[data-tab]")];
      const index = e.key === "Home" ? 0 : e.key === "End" ? buttons.length-1
        : (buttons.indexOf(b) + (e.key === "ArrowLeft" ? buttons.length-1 : 1)) % buttons.length;
      updateTab(control,buttons[index]);
      buttons[index].focus();
    });
  }
  const domains=[...doc.querySelectorAll("[data-domain-panel]")];
  const domainLinks=[...doc.querySelectorAll(".map-node,.domain-choice")];
  for (const link of domainLinks) {
    link.addEventListener("click", e => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      const url=new URL(link.href);
      url.searchParams.delete("tab");
      history.pushState(null,"",url);
      sync();
      doc.getElementById(url.hash.slice(1))?.scrollIntoView({block:"start"});
      doc.getElementById(url.hash.slice(1))?.focus({preventScroll:true});
    });
  }

  const filters = doc.querySelector("[data-filters]");
  const records = [...doc.querySelectorAll("[data-record]")];
  const grouped = [...doc.querySelectorAll("[data-record-group]")];
  const empty = doc.querySelector("[data-empty]");
  const key = "play-care-v2-" + page + "-open";
  function values() {
    const url = new URL(location.href);
    return Object.fromEntries([...filters.querySelectorAll("select")].map(x => [
      x.name,[...x.options].some(o=>o.value===url.searchParams.get(x.name)) ? url.searchParams.get(x.name) : ""
    ]));
  }
  function matches(record, value) {
    return (!value.domain || record.dataset.domainList.split(" ").includes(value.domain))
      && (!(value.type || value.status) || record.dataset.kind === (value.type || value.status));
  }
  function selectFilters(next) {
    const url = new URL(location.href);
    for (const [name,value] of Object.entries(next)) {
      if (value) url.searchParams.set(name,value);
      else url.searchParams.delete(name);
    }
    if (url.hash) {
      const linked = doc.getElementById(url.hash.slice(1));
      if (linked?.matches("[data-record]") && !matches(linked,next)) url.hash="";
    }
    history.pushState(null,"",url);
    sync();
  }
  if (filters) {
    filters.addEventListener("submit",e=>e.preventDefault());
    filters.addEventListener("change",()=>selectFilters(Object.fromEntries(new FormData(filters))));
    filters.addEventListener("reset",event=>{
      event.preventDefault();
      selectFilters(Object.fromEntries([...filters.querySelectorAll("select")].map(x=>[x.name,""])));
    });
    let saved=[];
    try { saved=JSON.parse(stored("sessionStorage",key)||"[]"); } catch {}
    if (!Array.isArray(saved)) saved=[];
    const saveOpen = () => stored("sessionStorage",key,JSON.stringify(records.filter(r=>r.open).map(r=>r.id)));
    for (const record of records) {
      record.open=saved.includes(record.id);
      record.addEventListener("toggle",saveOpen);
    }
    window.addEventListener("pagehide",saveOpen);
  }

  function sync() {
    if (redirectLegacy()) return;
    const url=new URL(location.href);
    const wanted=localHash();
    const active=domains.find(p=>p.id===wanted || p.dataset.domainPanel===wanted);
    for (const p of domains) p.hidden=p!==active;
    for (const a of domainLinks) {
      const isActive=a.dataset.domain===active?.dataset.domainPanel;
      a.classList.toggle("active",isActive);
      if (isActive) a.setAttribute("aria-current","location");
      else a.removeAttribute("aria-current");
    }
    for (const t of tabs) selectTab(t,url.searchParams.get("tab"));
    if (filters) {
      const current=values();
      const linked=records.find(r=>r.id===wanted);
      if (linked && !matches(linked,current)) {
        if (current.domain && !linked.dataset.domainList.split(" ").includes(current.domain)) current.domain="";
        if (current.type && linked.dataset.kind!==current.type) current.type="";
        if (current.status && linked.dataset.kind!==current.status) current.status="";
        for (const [name,value] of Object.entries(current)) {
          if (!value) url.searchParams.delete(name);
        }
        history.replaceState(null,"",url);
      }
      for (const [name,val] of Object.entries(current)) filters.elements.namedItem(name).value=val;
      for (const r of records) r.hidden=!matches(r,current);
      for (const g of grouped) g.hidden=![...g.querySelectorAll("[data-record]")].some(r=>!r.hidden);
      if (empty) empty.hidden=records.some(r=>!r.hidden);
      if (linked) linked.open=true;
    }
    updateLanguageLink();
  }
  addEventListener("popstate",sync);
  addEventListener("hashchange",sync);
  sync();
  if (localHash()) requestAnimationFrame(()=>doc.getElementById(localHash())?.scrollIntoView({block:"start"}));

  const emailCopy = doc.querySelector("[data-copy-email]");
  if (emailCopy) {
    const contact = emailCopy.closest(".home-contact");
    const address = contact.querySelector(".home-contact-email");
    const status = contact.querySelector("[role=status]");
    emailCopy.hidden = false;
    emailCopy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(address.textContent);
        status.textContent = lang === "en" ? "Email copied." : "已複製電子郵件地址。";
      } catch {
        status.textContent = lang === "en" ? "Copy unavailable. Select the email address above." : "無法自動複製。請選取上方地址。";
      }
    });
  }

  doc.addEventListener("click", async e => {
    const b=e.target.closest("[data-copy]");
    if (!b) return;
    const out=b.parentElement.querySelector(".copy-status");
    try {
      await navigator.clipboard.writeText(b.dataset.copy);
      out.textContent=lang === "en" ? "Copied." : "已複製。";
    } catch {
      const before=document.activeElement;
      const field=doc.createElement("textarea");
      field.value=b.dataset.copy;
      field.setAttribute("aria-label",lang==="en"?"Citation":"引用文字");
      field.style.position="fixed";
      field.style.left="-10000px";
      doc.body.append(field);
      field.select();
      try {
        if (!doc.execCommand("copy")) throw Error("Copy unavailable");
        out.textContent=lang==="en"?"Copied.":"已複製。";
      } catch {
        out.textContent=lang==="en"?"Copy unavailable. Select the citation above.":"無法複製。可選取上方書目。";
      } finally {
        field.remove();
        before?.focus();
      }
    }
  });

  const gallery=doc.querySelector("#gallery");
  const choices=[...doc.querySelectorAll("[data-lightbox]")];
  if (gallery && choices.length) {
    let which=0;
    let returnFocus;
    const art=gallery.querySelector("img");
    const caption=gallery.querySelector("figcaption");
    function display(index) {
      which=(index+choices.length)%choices.length;
      art.src=choices[which].href;
      art.alt=choices[which].dataset.alt;
      caption.textContent=choices[which].dataset.caption;
    }
    choices.forEach((link,index)=>link.addEventListener("click",e=>{
      if (!gallery.showModal || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      returnFocus=link;
      display(index);
      gallery.showModal();
      gallery.querySelector("[data-gallery-close]").focus();
    }));
    for (const [key,step] of [["back",-1],["next",1]]) {
      const b=gallery.querySelector("[data-gallery-"+key+"]");
      b.hidden=choices.length < 2;
      b.addEventListener("click",()=>display(which+step));
    }
    gallery.querySelector("[data-gallery-close]").addEventListener("click",()=>gallery.close());
    gallery.addEventListener("keydown",e=>{
      if (e.key==="ArrowLeft" || e.key==="ArrowRight") display(which+(e.key==="ArrowLeft"?-1:1));
    });
    gallery.addEventListener("close",()=>returnFocus?.focus());
  }
})();

