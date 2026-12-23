/* Show a GitHub-style "Type / to search" control in the top bar and add
 * Ctrl+K / Cmd+K as an alias for mdBook's built-in "/" search shortcut.
 */
(function () {
    "use strict";

    var btn = document.getElementById("mdbook-search-toggle");
    if (!btn) {
        return;
    }

    var rightButtons = document.querySelector("#mdbook-menu-bar .right-buttons");
    if (rightButtons) {
        rightButtons.insertBefore(btn, rightButtons.firstChild);
    }

    btn.classList.add("mb-search-pill");
    btn.title = "Search (/ or Ctrl+K)";
    btn.setAttribute("aria-keyshortcuts", "/ s Control+k");

    var hint = document.createElement("span");
    hint.className = "mb-search-hint";
    hint.appendChild(document.createTextNode("Type "));
    var keycap = document.createElement("kbd");
    keycap.textContent = "/";
    hint.appendChild(keycap);
    hint.appendChild(document.createTextNode(" to search"));
    btn.appendChild(hint);

    var searchbar = document.getElementById("mdbook-searchbar");
    if (searchbar) {
        searchbar.placeholder = "Search MainBus docs... (Esc to close)";
    }

    document.addEventListener("keydown", function (e) {
        if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") {
            e.preventDefault();
            var wrap = document.getElementById("mdbook-search-wrapper");
            if (wrap && wrap.classList.contains("hidden")) {
                btn.click();
            } else if (searchbar) {
                searchbar.focus();
                searchbar.select();
            }
        }
    });
})();
