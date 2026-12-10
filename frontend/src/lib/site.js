// The marketing website (also home of the Terms, Privacy and Refund pages). Override with VITE_SITE_URL.
export const SITE_URL = (import.meta.env.VITE_SITE_URL || "https://quorvid.com").replace(/\/$/, "");
export const LEGAL_LINKS = {
  terms: `${SITE_URL}/terms/`,
  privacy: `${SITE_URL}/privacy/`,
  refund: `${SITE_URL}/refund/`,
};
