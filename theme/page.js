/* The page around the text: the section's name above the title, and the
 * previous and next pages as cards.
 */
(function () {
    "use strict";

    var content = document.getElementById("mdbook-content");
    var main = content && content.querySelector("main");
    var title = main && main.querySelector("h1");
    if (!title || /\/print(\.html)?$/.test(location.pathname)) {
        return;
    }

    /* The two palettes of this site, under plain names. */
    var dark = document.getElementById("mdbook-theme-coal");
    if (dark) {
        dark.textContent = "Dark";
    }
    ["rust", "navy", "ayu"].forEach(function (name) {
        var button = document.getElementById("mdbook-theme-" + name);
        if (button) {
            button.parentNode.remove();
        }
    });

    /* The first paragraph is the page's lead. */
    var lead = title.nextElementSibling;
    if (lead && lead.tagName === "P") {
        lead.classList.add("mb-lead");
    }

    function text(node) {
        return node.textContent.trim();
    }

    function pageName(link) {
        var path = new URL(link.href).pathname;
        var found = Array.prototype.find.call(
            document.querySelectorAll("#mdbook-sidebar li.chapter-item a[href]"),
            function (a) {
                var url = new URL(a.href);
                return url.pathname === path && !url.hash;
            }
        );
        return found ? text(found) : "";
    }

    function section() {
        var active = document.querySelector("#mdbook-sidebar li.chapter-item a.active");
        var item = active && active.closest("ol.chapter > li");
        while (item && !item.classList.contains("part-title")) {
            item = item.previousElementSibling;
        }
        return item ? text(item) : "";
    }

    var part = section();
    if (part) {
        var crumb = document.createElement("p");
        crumb.className = "mb-section";
        crumb.textContent = part;
        main.insertBefore(crumb, title);
    }

    /* Previous and next, with the pages' names. */
    var links = document.querySelectorAll(".nav-wide-wrapper a[rel]");
    if (links.length) {
        var pager = document.createElement("nav");
        pager.className = "mb-pager";
        pager.setAttribute("aria-label", "Previous and next page");
        Array.prototype.forEach.call(links, function (link) {
            var name = pageName(link);
            if (!name) {
                return;
            }
            var next = /\bnext\b/.test(link.rel);
            var card = document.createElement("a");
            card.href = link.href;
            card.className = next ? "mb-next" : "mb-previous";
            var label = document.createElement("span");
            label.textContent = next ? "Next" : "Previous";
            var strong = document.createElement("strong");
            strong.textContent = name;
            card.appendChild(label);
            card.appendChild(strong);
            pager.appendChild(card);
        });
        if (pager.children.length) {
            main.appendChild(pager);
            document.documentElement.classList.add("mb-has-pager");
        }
    }
})();
