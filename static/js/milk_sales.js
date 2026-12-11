const prices = JSON.parse(document.getElementById('milk-price-data').textContent);
const day = document.getElementById('sale_date');
const cups = document.getElementById('cups_sold');
function calculate() {
  const p = prices.find(p => day.value && p.effective_from <= day.value);
  const n = Number(cups.value);
  const valid = !!p && day.validity.valid && Number.isInteger(n) && n > 0 && n <= 1000000;
  document.getElementById('unit_price').value = p ? p.price_per_cup.toLocaleString('en-UG') : 'Not set';
  document.getElementById('total_amount').textContent = 'UGX ' + (valid ? n*p.price_per_cup : 0).toLocaleString('en-UG');
  document.getElementById('price_warning').hidden = !!p;
  document.getElementById('save_sale').disabled = !valid;
}
day.addEventListener('change',calculate); cups.addEventListener('input',calculate); calculate();
