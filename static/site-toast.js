(function () {
    "use strict";

    var SCROLL_KEY = "siteScrollY";

    if ("scrollRestoration" in history) {
        history.scrollRestoration = "manual";
    }

    function restoreScroll() {
        var saved = sessionStorage.getItem(SCROLL_KEY);
        if (saved === null) {
            return;
        }
        sessionStorage.removeItem(SCROLL_KEY);
        var y = parseInt(saved, 10);
        if (isNaN(y)) {
            return;
        }
        function apply() {
            window.scrollTo(0, y);
        }
        apply();
        requestAnimationFrame(apply);
    }

    function saveScrollOnSubmit(event) {
        var form = event.target;
        if (!form || form.tagName !== "FORM") {
            return;
        }
        var method = (form.getAttribute("method") || "get").toLowerCase();
        if (method !== "post") {
            return;
        }
        sessionStorage.setItem(SCROLL_KEY, String(window.scrollY));
    }

    function positionToastsBelowHeader() {
        var header = document.querySelector("body.site-body .header, body.admin-body .header");
        if (!header) {
            return;
        }
        document.documentElement.style.setProperty(
            "--site-header-height",
            header.offsetHeight + "px"
        );
    }

    function initToasts() {
        var container = document.querySelector(".flash-toast-container");
        if (!container) {
            return;
        }
        var toasts = container.querySelectorAll(".flash-toast");
        toasts.forEach(function (toast) {
            window.setTimeout(function () {
                toast.classList.add("flash-toast-hide");
                window.setTimeout(function () {
                    if (toast.parentNode) {
                        toast.parentNode.removeChild(toast);
                    }
                    if (container.children.length === 0 && container.parentNode) {
                        container.parentNode.removeChild(container);
                    }
                }, 320);
            }, 4000);
        });
    }

    if (!document.body.classList.contains("site-body") &&
        !document.body.classList.contains("admin-body")) {
        return;
    }

    document.body.addEventListener("submit", saveScrollOnSubmit, true);
    positionToastsBelowHeader();
    window.addEventListener("resize", positionToastsBelowHeader);
    restoreScroll();
    initToasts();
})();
