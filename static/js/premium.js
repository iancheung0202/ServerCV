(() => {
  const pay = document.getElementById('pay');
  const error = document.getElementById('pay-error');
  const fail = (text) => {
    error.textContent = text;
    error.hidden = false;
  };

  paypal.Buttons({
    style: { layout: 'vertical', color: 'blue', shape: 'rect', label: 'pay' },
    createOrder: (data, actions) => actions.order.create({
      purchase_units: [{
        description: 'ServerCV Premium',
        custom_id: pay.dataset.user,
        amount: { currency_code: pay.dataset.currency, value: pay.dataset.price },
      }],
    }),
    onApprove: async (data, actions) => {
      await actions.order.capture();
      const response = await fetch('/payment/activate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': pay.dataset.csrf },
        body: JSON.stringify({ order_id: data.orderID }),
      });
      if (response.ok) return window.location.reload();
      const body = await response.json().catch(() => ({}));
      fail(`${body.error || 'Something went wrong.'} Your PayPal order is ${data.orderID}.`);
    },
    onError: () => fail('PayPal could not start the payment. Try again.'),
  }).render('#paypal-buttons');
})();
