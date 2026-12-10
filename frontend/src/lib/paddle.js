// Loads Paddle.js on demand and opens Paddle's payment box for a server-created transaction.
// The payment itself happens inside Paddle's own overlay -- card details never touch this app.

const SCRIPT_URL = "https://cdn.paddle.com/paddle/v2/paddle.js";

let scriptPromise = null;
let initializedFor = null; // `${environment}:${token}` so a config change re-initializes
let completedHandler = null;

function loadScript() {
  if (window.Paddle) return Promise.resolve();
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = SCRIPT_URL;
      s.async = true;
      s.onload = () => resolve();
      s.onerror = () => {
        scriptPromise = null; // allow a retry
        reject(new Error("Couldn't load the payment form. Check your connection and try again."));
      };
      document.head.appendChild(s);
    });
  }
  return scriptPromise;
}

/** Opens the payment box. `onCompleted(transactionId)` fires once Paddle reports the payment done. */
export async function openPaddleCheckout({ transactionId, clientToken, environment, email, onCompleted, onClosed }) {
  await loadScript();
  const key = `${environment}:${clientToken}`;
  if (initializedFor !== key) {
    if (environment === "sandbox") window.Paddle.Environment.set("sandbox");
    window.Paddle.Initialize({
      token: clientToken,
      eventCallback: (event) => {
        if (event.name === "checkout.completed") completedHandler?.(event.data?.transaction_id);
        if (event.name === "checkout.closed") closedHandler?.();
      },
    });
    initializedFor = key;
  }
  completedHandler = onCompleted;
  closedHandler = onClosed;
  window.Paddle.Checkout.open({
    transactionId,
    ...(email ? { customer: { email } } : {}),
    settings: { displayMode: "overlay", theme: "dark", locale: "en" },
  });
}

let closedHandler = null;
