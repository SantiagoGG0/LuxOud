/* Admin "inteligente" para Compras, Ventas y Traslados.
 *
 * Usa /admin/catalog/product/product-info/ (ver catalog/admin.py) para que
 * el formulario ya sepa, apenas se elige una fragancia: qué tamaños tiene
 * definidos (con su precio de compra/venta ya cargado en Fragancias), y si
 * el formulario tiene bodega, cuánto hay disponible de cada tamaño ahí.
 *
 * Todo lo que autorrellena queda editable — es una sugerencia, no un
 * bloqueo. La validación real de "esto no se puede hacer" sigue viviendo
 * en el servidor (clean() de cada modelo / el formset de Traslados).
 */
(function () {
    "use strict";
    const $ = django.jQuery;

    function currentWarehouseId() {
        const el = document.getElementById("id_origin_warehouse") || document.getElementById("id_warehouse");
        return el && el.value ? el.value : "";
    }

    function isPurchaseForm() {
        return !!document.getElementById("id_unit_cost");
    }

    function formatThousands(n) {
        const num = Math.round(Number(n) || 0);
        return String(num).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    }

    function parseThousands(value) {
        return parseInt(String(value || "").replace(/\./g, "").replace(/\s/g, ""), 10) || 0;
    }

    // Reenvía la bodega elegida al autocomplete de Fragancia, para que solo
    // ofrezca perfumes con existencias ahí (catalog/admin.py:get_search_results).
    // Select2 ya serializó `data` a querystring para cuando corre el prefilter
    // (jQuery.ajax primero hace `s.data = jQuery.param(s.data)` y solo después
    // llama a los prefiltros), así que se concatena como texto.
    $.ajaxPrefilter(function (options) {
        if (typeof options.data === "string" && /(^|&)field_name=product(&|$)/.test(options.data)) {
            const warehouseId = currentWarehouseId();
            if (warehouseId) {
                options.data += "&warehouse_id=" + encodeURIComponent(warehouseId);
            }
        }
    });

    function showAvailableHint(quantityField, available) {
        quantityField.dataset.available = String(available);
        let hint = quantityField.parentElement && quantityField.parentElement.querySelector(".lux-stock-hint");
        if (!hint && quantityField.parentElement) {
            hint = document.createElement("span");
            hint.className = "lux-stock-hint";
            hint.style.cssText = "display:block;font-size:11px;color:#8a8a8a;margin-top:2px;";
            quantityField.insertAdjacentElement("afterend", hint);
        }
        if (hint) {
            hint.textContent = "Disponible: " + formatThousands(available);
        }
    }

    function applySizeSelection(select) {
        const opt = select.options[select.selectedIndex];
        if (!opt || !opt.value) return;
        const prefix = select.id.replace(/size$/, "");
        const unitCost = document.getElementById("id_unit_cost");
        const unitPrice = document.getElementById("id_unit_price");
        const quantity = document.getElementById(prefix + "quantity");

        if (unitCost && opt.dataset.purchasePrice) {
            unitCost.value = formatThousands(opt.dataset.purchasePrice);
        }
        if (unitPrice && opt.dataset.salePrice) {
            unitPrice.value = formatThousands(opt.dataset.salePrice);
        }
        if (quantity && opt.dataset.available !== undefined && !isPurchaseForm()) {
            const available = parseInt(opt.dataset.available, 10) || 0;
            showAvailableHint(quantity, available);
            if (!parseThousands(quantity.value)) {
                quantity.value = formatThousands(available);
            }
        }
    }

    function applySizes(sizeFieldId, sizes) {
        const field = document.getElementById(sizeFieldId);
        if (!field) return;
        let select = field;
        if (field.tagName !== "SELECT") {
            select = document.createElement("select");
            select.name = field.name;
            select.id = field.id;
            select.className = field.className;
            field.replaceWith(select);
        }
        const previousValue = select.value;
        select.innerHTML = "";
        const blank = document.createElement("option");
        blank.value = "";
        blank.textContent = "---------";
        select.appendChild(blank);
        sizes.forEach(function (s) {
            const option = document.createElement("option");
            option.value = String(s.size);
            option.textContent = s.size + "ml";
            option.dataset.purchasePrice = s.purchase_price;
            option.dataset.salePrice = s.sale_price;
            if (s.available !== undefined) {
                option.dataset.available = s.available;
            }
            select.appendChild(option);
        });
        if (sizes.some(function (s) { return String(s.size) === previousValue; })) {
            select.value = previousValue;
        }
        select.onchange = function () {
            applySizeSelection(select);
        };
        if (select.value) {
            applySizeSelection(select);
        }
    }

    function fetchProductInfo(productSelect) {
        const productId = productSelect.value;
        const prefix = productSelect.id.replace(/product$/, "");
        const sizeFieldId = prefix + "size";
        if (!productId) return;

        let url = "/admin/catalog/product/product-info/?product_id=" + encodeURIComponent(productId);
        const warehouseId = currentWarehouseId();
        if (warehouseId && !isPurchaseForm()) {
            url += "&warehouse_id=" + encodeURIComponent(warehouseId);
        }

        fetch(url, { credentials: "same-origin" })
            .then(function (r) { return r.json(); })
            .then(function (data) { applySizes(sizeFieldId, data.sizes || []); })
            .catch(function () {});
    }

    $(document).on("change", 'select[data-field-name="product"]', function () {
        fetchProductInfo(this);
    });

    // Si cambia la bodega después de ya elegir producto/tamaño, refresca la
    // disponibilidad de las filas que ya tienen producto elegido.
    $(document).on("change", "#id_origin_warehouse, #id_warehouse", function () {
        document.querySelectorAll('select[data-field-name="product"]').forEach(function (productSelect) {
            if (productSelect.value) {
                fetchProductInfo(productSelect);
            }
        });
    });

    document.addEventListener("input", function (e) {
        const name = e.target.name || "";
        if (!/(^|-)quantity$/.test(name)) return;
        const available = e.target.dataset.available;
        if (available === undefined) return;
        const typed = parseThousands(e.target.value);
        e.target.style.outline = typed > parseInt(available, 10) ? "2px solid #c0392b" : "";
    });
})();
