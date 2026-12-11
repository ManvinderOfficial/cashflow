/* Profile page: link the donut chart and its legend.
 * Progressive enhancement only. The totals and legend are already in the HTML,
 * so the page still works if this script does not run.
 */
(function () {
    "use strict";

    var card = document.querySelector("[data-donut]");
    if (!card) {
        return;
    }

    var centreLabel = card.querySelector(".donut-label");
    var centreAmount = card.querySelector(".donut-amount");
    var linked = card.querySelectorAll("[data-cat]");
    var defaultLabel = centreLabel.getAttribute("data-default");
    var defaultAmount = centreAmount.getAttribute("data-default");

    function legendFor(slug) {
        return card.querySelector('.legend-item[data-cat="' + slug + '"]');
    }

    function highlight(slug) {
        var legend = legendFor(slug);
        card.classList.add("has-active");

        for (var i = 0; i < linked.length; i++) {
            linked[i].classList.toggle(
                "is-active",
                linked[i].getAttribute("data-cat") === slug
            );
        }

        if (legend) {
            centreLabel.textContent = legend.getAttribute("data-label");
            centreAmount.textContent = legend.getAttribute("data-amount");
        }
    }

    function reset() {
        card.classList.remove("has-active");

        for (var i = 0; i < linked.length; i++) {
            linked[i].classList.remove("is-active");
        }

        centreLabel.textContent = defaultLabel;
        centreAmount.textContent = defaultAmount;
    }

    for (var i = 0; i < linked.length; i++) {
        (function (el) {
            var slug = el.getAttribute("data-cat");
            el.addEventListener("mouseenter", function () { highlight(slug); });
            el.addEventListener("mouseleave", reset);
            el.addEventListener("focus", function () { highlight(slug); });
            el.addEventListener("blur", reset);
        })(linked[i]);
    }
})();
