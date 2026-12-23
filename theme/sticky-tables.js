/* Keep Markdown table headers visible while scrolling through long tables,
 * including wide tables inside mdBook's overflow-x: auto .table-wrapper.
 *
 * The header tracks the bottom of mdBook's sticky #mdbook-menu-bar and stops
 * right above the last body row so it never obscures the final row and
 * scrolls away naturally when the table ends.
 */
(function () {
    "use strict";

    var tables = document.querySelectorAll(".content main table");
    if (!tables.length) {
        return;
    }

    var entries = [];
    for (var i = 0; i < tables.length; i++) {
        var table = tables[i];
        var thead = table.tHead;
        var tbody = table.tBodies && table.tBodies[0];
        if (!thead || !tbody || tbody.rows.length < 2) {
            continue;
        }
        if (!thead.textContent || !thead.textContent.trim()) {
            continue;
        }
        entries.push({
            table: table,
            thead: thead,
            tbody: tbody,
            stuck: false,
            lastPx: ""
        });
    }

    if (!entries.length) {
        return;
    }

    var menuBar = document.getElementById("mdbook-menu-bar");

    function getStickyTop() {
        if (!menuBar) {
            return 0;
        }
        var rect = menuBar.getBoundingClientRect();
        if (rect.height <= 0) {
            return 0;
        }
        return Math.max(0, Math.floor(rect.bottom));
    }

    function reset(entry) {
        if (entry.stuck) {
            entry.table.classList.remove("mb-sticky-active");
            entry.table.style.removeProperty("--mb-thead-y");
            entry.stuck = false;
            entry.lastPx = "";
        }
    }

    function update() {
        var stickyTop = getStickyTop();
        var vh = window.innerHeight || document.documentElement.clientHeight || 0;

        for (var i = 0; i < entries.length; i++) {
            var entry = entries[i];
            var table = entry.table;
            var rect = table.getBoundingClientRect();

            if (rect.height <= 0 || rect.bottom <= stickyTop || rect.top >= vh) {
                reset(entry);
                continue;
            }

            var theadHeight = entry.thead.offsetHeight;
            if (!theadHeight) {
                reset(entry);
                continue;
            }

            var rows = entry.tbody.rows;
            var lastRow = rows[rows.length - 1];
            var headerTopNatural = rect.top + table.clientTop;
            var lastRowTop = lastRow.getBoundingClientRect().top;
            var desired = stickyTop - headerTopNatural;
            var maxOffset = Math.max(0, lastRowTop - headerTopNatural - theadHeight);

            if (desired <= 0 || maxOffset <= 0) {
                reset(entry);
                continue;
            }

            var offset = Math.min(desired, maxOffset);
            if (headerTopNatural + offset + theadHeight <= 0) {
                reset(entry);
                continue;
            }

            if (!entry.stuck) {
                table.classList.add("mb-sticky-active");
                entry.stuck = true;
            }

            var px = offset.toFixed(1) + "px";
            if (entry.lastPx !== px) {
                table.style.setProperty("--mb-thead-y", px);
                entry.lastPx = px;
            }
        }
    }

    var rafId = 0;
    function schedule() {
        if (rafId) {
            return;
        }
        rafId = window.requestAnimationFrame(function () {
            rafId = 0;
            update();
        });
    }

    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", schedule, { passive: true });
    document.addEventListener("change", schedule, { passive: true });
    window.addEventListener("load", schedule, { passive: true });
    if (window.ResizeObserver) {
        var main = document.querySelector(".content main");
        if (main) {
            new window.ResizeObserver(schedule).observe(main);
        }
    }
    update();
})();
