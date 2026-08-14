/* Lux Oud — interacción del rediseño. Vanilla JS, sin frameworks:
   scroll reveal + barras animadas, parallax del hero, canvas ambiente de
   respaldo, familias olfativas, tabs de selección, detalle de producto
   (tamaño/cantidad/pirámide/acordeones) y el panel de carrito por fetch. */
(function () {
  "use strict";

  function qs(sel, root) { return (root || document).querySelector(sel); }
  function qsa(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function csrfToken() {
    var input = qs('input[name="csrfmiddlewaretoken"]');
    return input ? input.value : "";
  }

  /* ---------------------------------------------------------------- */
  /* Banner superior: empuja el nav fijo hacia abajo según su alto real */
  /* ---------------------------------------------------------------- */
  (function initTopBanner() {
    var banner = qs(".lo-top-banner");
    if (!banner) return;
    function measure() {
      document.documentElement.style.setProperty("--banner-h", banner.offsetHeight + "px");
    }
    measure();
    window.addEventListener("resize", measure);
  })();

  /* ---------------------------------------------------------------- */
  /* Scroll: barra de progreso, nav sólido, parallax del hero          */
  /* ---------------------------------------------------------------- */
  var nav = qs("[data-site-nav]");
  var progress = qs("[data-scroll-progress]");
  var heroBg = qs("[data-hero-bg]");
  var heroContent = qs("[data-hero-content]");

  function applyScroll() {
    var y = window.scrollY || 0;
    if (nav) {
      var solid = y > 40 || !document.body.classList.contains("is-home");
      nav.classList.toggle("is-solid", solid);
    }
    if (progress) {
      var max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      progress.style.width = Math.min(100, (y / max) * 100) + "%";
    }
    if (heroContent) {
      var t = Math.min(1, y / 620);
      heroContent.style.opacity = String(1 - t * 0.92);
      heroContent.style.transform = "translateY(" + (y * 0.1).toFixed(1) + "px)";
    }
    if (heroBg && y < 1600) {
      heroBg.style.transform = "translateY(" + (y * 0.2).toFixed(1) + "px)";
    }
  }
  var scrollPending = false;
  window.addEventListener("scroll", function () {
    if (scrollPending) return;
    scrollPending = true;
    requestAnimationFrame(function () { scrollPending = false; applyScroll(); });
  }, { passive: true });
  applyScroll();

  /* ---------------------------------------------------------------- */
  /* Reveal on scroll + barras animadas                                */
  /* ---------------------------------------------------------------- */
  var seen = new WeakSet();
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (!entry.isIntersecting) return;
      var el = entry.target;
      var kind = el.getAttribute("data-reveal");
      if (kind === "bar") {
        el.style.width = (el.getAttribute("data-w") || "0") + "%";
      } else {
        el.classList.add("is-visible");
      }
      io.unobserve(el);
    });
  }, { threshold: 0.12, rootMargin: "0px 0px -6% 0px" });

  function scanReveals() {
    qsa("[data-reveal]").forEach(function (el) {
      if (seen.has(el)) return;
      seen.add(el);
      io.observe(el);
    });
  }
  scanReveals();
  var revealRescan = setInterval(scanReveals, 400);
  setTimeout(function () { clearInterval(revealRescan); }, 15000);

  /* ---------------------------------------------------------------- */
  /* Overlays: menú móvil, buscador, carrito                           */
  /* ---------------------------------------------------------------- */
  var menuToggleBtn = qs('[data-toggle="menu"]');
  function closeOverlays() {
    document.body.classList.remove("search-open", "cart-open", "menu-open");
    if (menuToggleBtn) menuToggleBtn.setAttribute("aria-expanded", "false");
  }
  qsa('[data-toggle="menu"]').forEach(function (btn) {
    btn.addEventListener("click", function () {
      var opening = !document.body.classList.contains("menu-open");
      closeOverlays();
      if (opening) {
        document.body.classList.add("menu-open");
        btn.setAttribute("aria-expanded", "true");
      }
    });
  });
  qsa('[data-toggle="search"]').forEach(function (btn) {
    btn.addEventListener("click", function () {
      var opening = !document.body.classList.contains("search-open");
      closeOverlays();
      if (opening) {
        document.body.classList.add("search-open");
        var input = qs(".lo-search-form input");
        if (input) setTimeout(function () { input.focus(); }, 150);
      }
    });
  });
  qsa('[data-toggle="cart"]').forEach(function (btn) {
    btn.addEventListener("click", function () {
      var opening = !document.body.classList.contains("cart-open");
      closeOverlays();
      if (opening) document.body.classList.add("cart-open");
    });
  });
  qsa("[data-close-overlays]").forEach(function (el) {
    el.addEventListener("click", closeOverlays);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeOverlays();
  });

  /* ---------------------------------------------------------------- */
  /* Canvas ambiente del hero (respaldo si no hay video)                */
  /* ---------------------------------------------------------------- */
  (function initHeroCanvas() {
    var video = qs("[data-hero-video]");
    if (video) {
      var show = function () { video.style.opacity = "0.9"; };
      video.addEventListener("loadeddata", show);
      video.addEventListener("canplay", show);
      if (video.readyState >= 2) show();
      var playPromise = video.play && video.play();
      if (playPromise && playPromise.catch) playPromise.catch(function () {});
    }

    var canvas = qs("[data-hero-canvas]");
    if (!canvas) return;
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    function size() {
      var r = canvas.getBoundingClientRect();
      canvas.width = Math.max(2, r.width * dpr);
      canvas.height = Math.max(2, r.height * dpr);
    }
    size();
    window.addEventListener("resize", size);

    var blobs = [];
    for (var i = 0; i < 7; i++) {
      blobs.push({ x: 0.15 + Math.random() * 0.7, y: 0.15 + Math.random() * 0.7, r: 0.26 + Math.random() * 0.34, gold: i % 3 === 0, ph: Math.random() * 6.28 });
    }
    var reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var t = 0;
    function draw() {
      var w = canvas.width, h = canvas.height;
      ctx.globalCompositeOperation = "source-over";
      ctx.fillStyle = "#0B0A09";
      ctx.fillRect(0, 0, w, h);
      ctx.globalCompositeOperation = "lighter";
      try { ctx.filter = "blur(" + Math.round(34 * dpr) + "px)"; } catch (e) {}
      blobs.forEach(function (b, idx) {
        var x = (b.x + Math.sin(t * 0.0006 + b.ph) * 0.07) * w;
        var y = (b.y + Math.cos(t * 0.00045 + b.ph * 1.4) * 0.06) * h;
        var r = b.r * Math.min(w, h) * (0.92 + 0.08 * Math.sin(t * 0.0011 + idx));
        var g = ctx.createRadialGradient(x, y, 0, x, y, r);
        var base = b.gold ? "198,161,91" : "126,102,70";
        g.addColorStop(0, "rgba(" + base + "," + (b.gold ? 0.15 : 0.09) + ")");
        g.addColorStop(1, "rgba(" + base + ",0)");
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(x, y, r, 0, 6.2832);
        ctx.fill();
      });
      try { ctx.filter = "none"; } catch (e) {}
      if (!reduced) { t += 1; requestAnimationFrame(draw); }
    }
    draw();
  })();

  /* ---------------------------------------------------------------- */
  /* Familias olfativas (inicio): lista -> panel de detalle             */
  /* ---------------------------------------------------------------- */
  (function initFamilies() {
    var root = qs("[data-fam-root]");
    if (!root) return;
    var dataEl = qs("#families-data");
    if (!dataEl) return;
    var families = JSON.parse(dataEl.textContent);
    var byKey = {};
    families.forEach(function (f) { byKey[f.key] = f; });

    function render(key) {
      var f = byKey[key];
      if (!f) return;
      var color = f.color;
      root.style.setProperty("--fam-glow", "color-mix(in srgb, " + color + " 14%, transparent)");

      qs("[data-fam-watermark]", root).textContent = f.name;
      qs("[data-fam-name]", root).textContent = f.name;
      qs("[data-fam-desc]", root).textContent = f.desc;
      qs("[data-fam-count-link]", root).textContent = "Ver " + f.count + " fragancias";
      qs("[data-fam-go]", root).setAttribute("href", "/catalogo/?familia=" + f.key);

      var notesWrap = qs("[data-fam-notes]", root);
      notesWrap.innerHTML = "";
      f.notes.forEach(function (n) {
        var span = document.createElement("span");
        span.className = "lo-chip";
        span.style.color = color;
        span.innerHTML = '<span class="lo-chip__dot"></span>' + n;
        notesWrap.appendChild(span);
      });

      var moodsWrap = qs("[data-fam-moods]", root);
      moodsWrap.innerHTML = "";
      f.moods.forEach(function (m) {
        var span = document.createElement("span");
        span.textContent = m;
        moodsWrap.appendChild(span);
      });

      var dotsWrap = qs("[data-fam-dots]", root);
      qsa("span", dotsWrap).forEach(function (dot, idx) {
        dot.classList.toggle("is-on", idx < f.intensity);
        dot.style.background = idx < f.intensity ? color : "";
      });

      var photo = qs("[data-fam-photo]", root);
      photo.style.color = color;
      var photoBar = qs("[data-fam-photo-bar]", root);
      photoBar.style.width = (f.intensity / 5 * 100) + "%";
      photoBar.style.background = color;

      qsa("[data-family-pick]").forEach(function (row) {
        var active = row.getAttribute("data-key") === key;
        row.classList.toggle("is-active", active);
        row.style.color = active ? color : "";
        var bar = qs(".lo-family-row__bar", row);
        if (bar) { bar.style.width = active ? "52px" : "0px"; bar.style.background = color; }
      });
    }

    qsa("[data-family-pick]").forEach(function (row) {
      row.addEventListener("click", function () { render(row.getAttribute("data-key")); });
    });

    var initial = root.getAttribute("data-initial-family") || families[0].key;
    render(initial);
  })();

  /* ---------------------------------------------------------------- */
  /* Tabs de selección (inicio)                                        */
  /* ---------------------------------------------------------------- */
  (function initTabs() {
    var tabs = qsa("[data-tab]");
    if (!tabs.length) return;
    var items = qsa("[data-tab-item]");
    function apply(key) {
      tabs.forEach(function (t) { t.classList.toggle("is-active", t.getAttribute("data-tab") === key); });
      items.forEach(function (el) {
        var tags = (el.getAttribute("data-tags") || "").split(" ");
        el.hidden = key !== "all" && tags.indexOf(key) === -1;
      });
    }
    tabs.forEach(function (t) {
      t.addEventListener("click", function () { apply(t.getAttribute("data-tab")); });
    });
    apply("best");
  })();

  /* ---------------------------------------------------------------- */
  /* Detalle de producto: galería, tamaño, cantidad                    */
  /* ---------------------------------------------------------------- */
  (function initProductDetail() {
    var pd = qs("[data-pd]");
    if (!pd) return;

    qsa("[data-gallery-thumb]", pd).forEach(function (thumb) {
      thumb.addEventListener("click", function () {
        var src = thumb.getAttribute("data-src");
        var mainImg = qs("[data-pd-main-img]", pd);
        if (src && mainImg) mainImg.src = src;
        qsa("[data-gallery-thumb]", pd).forEach(function (t) { t.classList.remove("is-active"); });
        thumb.classList.add("is-active");
      });
    });

    var sizeInput = qs('input[name="size"]', pd);
    var priceEl = qs("[data-pd-price]", pd);
    qsa("[data-size-option]", pd).forEach(function (opt) {
      opt.addEventListener("click", function () {
        qsa("[data-size-option]", pd).forEach(function (o) { o.classList.remove("is-selected"); });
        opt.classList.add("is-selected");
        var size = opt.getAttribute("data-size");
        var price = opt.getAttribute("data-price");
        if (sizeInput) sizeInput.value = size;
        if (priceEl && price) priceEl.textContent = price;
        var qtyInput = qs('input[name="qty"]', pd);
        if (qtyInput) qtyInput.setAttribute("data-current-size", size);
      });
    });

    var qtyVal = qs("[data-qty-val]", pd);
    var qtyInputHidden = qs('input[name="qty"]', pd);
    function setQty(n) {
      n = Math.max(1, Math.min(9, n));
      if (qtyVal) qtyVal.textContent = n;
      if (qtyInputHidden) qtyInputHidden.value = n;
    }
    var decBtn = qs("[data-qty-dec]", pd), incBtn = qs("[data-qty-inc]", pd);
    if (decBtn) decBtn.addEventListener("click", function () { setQty(parseInt(qtyVal.textContent, 10) - 1); });
    if (incBtn) incBtn.addEventListener("click", function () { setQty(parseInt(qtyVal.textContent, 10) + 1); });

    function setStage(index) {
      qsa("[data-stage-index]", pd).forEach(function (el) {
        el.classList.toggle("is-active", el.getAttribute("data-stage-index") === String(index));
      });
    }
    qsa("[data-stage-trigger]", pd).forEach(function (el) {
      el.addEventListener("click", function () { setStage(el.getAttribute("data-stage-index")); });
    });

    qsa("[data-accordion-toggle]", pd).forEach(function (btn) {
      btn.addEventListener("click", function () {
        var item = btn.closest(".lo-accordion");
        var willOpen = !item.classList.contains("is-open");
        qsa(".lo-accordion", pd).forEach(function (a) { a.classList.remove("is-open"); });
        if (willOpen) item.classList.add("is-open");
      });
    });
  })();

  /* ---------------------------------------------------------------- */
  /* Catálogo: panel de filtros plegable en móvil                      */
  /* ---------------------------------------------------------------- */
  (function initFiltersToggle() {
    var toggle = qs("[data-filters-toggle]");
    var panel = qs("[data-filters-panel]");
    if (!toggle || !panel) return;
    toggle.addEventListener("click", function () {
      var open = panel.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", String(open));
      toggle.classList.toggle("is-open", open);
    });
  })();

  /* ---------------------------------------------------------------- */
  /* Catálogo: filtros/orden/precio se auto-envían                     */
  /* ---------------------------------------------------------------- */
  qsa("[data-catalog-filters]").forEach(function (form) {
    qsa('input[type="checkbox"], select', form).forEach(function (el) {
      el.addEventListener("change", function () { form.submit(); });
    });
    var range = qs('input[type="range"]', form);
    if (range) {
      var label = qs("[data-price-label]");
      range.addEventListener("input", function () {
        if (label) label.textContent = "$" + Number(range.value).toLocaleString("es-CO");
      });
      range.addEventListener("change", function () { form.submit(); });
    }
  });

  /* ---------------------------------------------------------------- */
  /* Carrito: fetch sin recargar + toast                                */
  /* ---------------------------------------------------------------- */
  var toastEl = qs("[data-toast]");
  var toastTimer = null;
  function flashToast(msg) {
    if (!toastEl || !msg) return;
    toastEl.textContent = msg;
    toastEl.hidden = false;
    toastEl.classList.remove("is-showing");
    void toastEl.offsetWidth;
    toastEl.classList.add("is-showing");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.hidden = true; }, 2200);
  }
  (function showServerMessages() {
    var box = qs("[data-server-messages]");
    if (!box) return;
    var msgs = qsa("li", box).map(function (li) { return li.textContent; });
    if (msgs.length) flashToast(msgs[0]);
  })();

  function updateCartChrome(data) {
    var badge = qs("[data-cart-count]");
    if (badge) {
      badge.textContent = data.count;
      badge.hidden = data.count === 0;
    }
    var body = qs("[data-cart-drawer-body]");
    if (body && typeof data.html === "string") body.innerHTML = data.html;
  }

  function postCart(url, params) {
    var body = new URLSearchParams(params);
    return fetch(url, {
      method: "POST",
      headers: { "X-CSRFToken": csrfToken(), "X-Requested-With": "XMLHttpRequest" },
      body: body,
    }).then(function (r) { return r.json().then(function (data) { return { ok: r.ok, data: data }; }); });
  }

  qsa("[data-add-to-cart]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var fd = new FormData(form);
      postCart(form.getAttribute("action"), fd).then(function (res) {
        if (!res.ok) { flashToast(res.data.error || "No se pudo añadir al producto."); return; }
        updateCartChrome(res.data);
        flashToast(res.data.message || "Añadido al carrito");
        document.body.classList.add("cart-open");
      });
    });
  });

  document.addEventListener("click", function (e) {
    var deltaBtn = e.target.closest("[data-cart-qty-delta]");
    if (deltaBtn) {
      var wrap = deltaBtn.closest("[data-cart-qty]");
      postCart("/carrito/api/actualizar/", { key: wrap.getAttribute("data-key"), delta: deltaBtn.getAttribute("data-cart-qty-delta") })
        .then(function (res) { updateCartChrome(res.data); });
      return;
    }
    var removeBtn = e.target.closest("[data-cart-remove]");
    if (removeBtn) {
      postCart("/carrito/api/eliminar/", { key: removeBtn.getAttribute("data-key") })
        .then(function (res) { updateCartChrome(res.data); flashToast(res.data.message); });
    }
  });
})();
