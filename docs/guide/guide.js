// De handleiding: inhoud links uit de koppen, zoeken in de tekst, en waar je bent in de inhoud.
// Werkt zonder netwerk (site en Help in de app). Zonder JavaScript staat de tekst er gewoon, zonder zijbalk.
(() => {
  const nl = document.documentElement.lang === "nl";
  const T = nl ? { search: "Zoek in de handleiding", none: "Niets gevonden", hits: n => n === 1 ? "1 hoofdstuk" : `${n} hoofdstukken`,
                   other: "English", otherHref: "en.html", title: "Handleiding" }
               : { search: "Search the guide", none: "Nothing found", hits: n => n === 1 ? "1 chapter" : `${n} chapters`,
                   other: "Nederlands", otherHref: "nl.html", title: "Guide" };
  const page = document.querySelector(".page");
  const slug = s => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

  // Elke h2 (en elke h1 van een deel) begint een section; die verbergt het zoeken in zijn geheel.
  const sections = [];
  let current = null;
  for (const node of [...page.childNodes]) {
    if (node.nodeType === 1 && (node.tagName === "H2" || node.tagName === "H1")) {
      current = document.createElement("section");
      page.insertBefore(current, node);
      if (!node.id) node.id = slug(node.textContent);
      sections.push({ el: current, head: node });
    }
    if (current && node !== current) current.appendChild(node);
  }

  // Zijbalk
  const side = document.createElement("nav");
  side.id = "side";
  side.innerHTML = `<div class="top"><div class="brand"><img src="images/icon.png" alt="">Local Transcribe
      <a class="lang" href="${T.otherHref}">${T.other}</a></div>
      <input id="search" type="search" placeholder="${T.search}" autocomplete="off" spellcheck="false">
      <div id="count"></div></div><div id="toc"></div>`;
  document.body.prepend(side);
  const toc = side.querySelector("#toc");
  for (const s of sections) {
    const a = document.createElement("a");
    a.href = "#" + s.head.id;
    a.textContent = s.head.tagName === "H1" && s === sections[0] ? T.title : s.head.textContent;
    if (s.head.tagName === "H1") a.className = "part";
    s.link = a;
    toc.appendChild(a);
  }

  // Zoeken: alle woorden moeten in het hoofdstuk staan; treffers gemarkeerd waar de browser dat kan.
  const box = side.querySelector("#search"), count = side.querySelector("#count");
  const mark = "highlights" in CSS;
  const textNodes = el => { const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); const out = []; while (w.nextNode()) out.push(w.currentNode); return out; };
  const fold = s => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  let timer = 0;
  const run = () => {
    const words = fold(box.value).split(/\s+/).filter(Boolean);
    const ranges = [];
    let shown = 0;
    for (const s of sections) {
      const text = fold(s.el.textContent);
      const hit = !words.length || words.every(w => text.includes(w));
      s.el.classList.toggle("gone", !hit);
      s.link.classList.toggle("gone", !hit);
      if (hit) shown++;
      if (hit && words.length && mark) {
        for (const n of textNodes(s.el)) {
          const t = fold(n.data);   // NFD+strip kan de lengte veranderen; alleen markeren als die gelijk blijft
          if (t.length !== n.data.length) continue;
          for (const w of words) {
            let i = t.indexOf(w);
            while (i >= 0) { const r = new Range(); r.setStart(n, i); r.setEnd(n, i + w.length); ranges.push(r); i = t.indexOf(w, i + w.length); }
          }
        }
      }
    }
    if (mark) { CSS.highlights.delete("hit"); if (ranges.length) CSS.highlights.set("hit", new Highlight(...ranges)); }
    count.textContent = !words.length ? "" : shown ? T.hits(shown) : T.none;
  };
  box.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 120); });
  box.addEventListener("keydown", e => {
    if (e.key === "Escape") { box.value = ""; run(); }
    if (e.key === "Enter") { const first = sections.find(s => !s.el.classList.contains("gone")); if (first) first.head.scrollIntoView(); }
  });
  document.addEventListener("keydown", e => {
    if ((e.metaKey || e.ctrlKey) && e.key === "f") { e.preventDefault(); box.focus(); box.select(); }
  });

  // Waar je bent: de laatste kop boven een kwart van het venster
  let here = null, queued = false;
  const spy = () => {
    queued = false;
    const line = innerHeight / 4;
    let s = sections.find(x => !x.el.classList.contains("gone")) || sections[0];
    for (const x of sections) if (!x.el.classList.contains("gone") && x.head.getBoundingClientRect().top <= line) s = x;
    if (s === here) return;
    if (here) here.link.classList.remove("here");
    here = s; s.link.classList.add("here");
    s.link.scrollIntoView({ block: "nearest" });
  };
  addEventListener("scroll", () => { if (!queued) { queued = true; requestAnimationFrame(spy); } }, { passive: true });
  addEventListener("load", spy);
  spy();
})();
