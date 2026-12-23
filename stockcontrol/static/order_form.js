// T-28: preview the total and the default delivery date while the clerk types.
// The server calculates both again when the draft is saved.
(function () {
  var form = document.querySelector("[data-order-form]");
  if (!form) { return; }
  var total = form.querySelector("[data-total]");
  var expected = form.elements.expected_delivery_date;
  var chosenByClerk = expected.value !== "";

  function number(input) { return parseFloat((input.value || "").replace(",", ".")); }

  function refresh() {
    var kurus = 0, leadTime = -1;
    form.querySelectorAll("tr[data-lead-time]").forEach(function (row) {
      var quantity = number(row.querySelector("[data-quantity]"));
      var cost = number(row.querySelector("[data-cost]"));
      if (!(quantity > 0)) { return; }
      leadTime = Math.max(leadTime, Number(row.dataset.leadTime));
      if (cost > 0) { kurus += Math.round(quantity * Math.round(cost * 100)); }
    });
    total.textContent = (kurus / 100).toLocaleString("en-US",
      { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " TRY";
    if (!chosenByClerk) {
      var day = new Date(form.dataset.orderDate + "T00:00:00Z");
      day.setUTCDate(day.getUTCDate() + leadTime);
      expected.value = leadTime < 0 || isNaN(day) ? "" : day.toISOString().slice(0, 10);
    }
  }

  expected.addEventListener("input", function () { chosenByClerk = expected.value !== ""; });
  form.addEventListener("input", refresh);
  refresh();
})();
