// T-19: a barcode scanner types the digits and then presses Enter. In a form field marked
// data-scanner, Enter moves to the next field instead of submitting the half-filled form.
document.addEventListener("keydown", function (event) {
  var input = event.target;
  if (event.key !== "Enter" || !input.hasAttribute || !input.hasAttribute("data-scanner")) {
    return;
  }
  event.preventDefault();
  var fields = Array.prototype.slice.call(
    input.form.querySelectorAll("input:not([type=hidden]), select, textarea"));
  var next = fields[fields.indexOf(input) + 1];
  if (next) {
    next.focus();
  }
});
