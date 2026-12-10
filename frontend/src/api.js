// Empty string = same-origin, relative requests -- the browser talks to whatever
// origin actually served this page (the Vite dev proxy in dev, the reverse proxy in
// production), never directly to the backend's own host:port. This matters beyond
// convenience: the Google-login session cookie is SameSite=Lax, and a genuinely
// cross-origin fetch() would have it silently dropped by third-party-cookie
// blocking (on by default in current Chrome, always-on in Safari). Only set
// VITE_API_BASE to something else for a deployment that deliberately serves the
// frontend and backend from different origins with its own cookie strategy.
const API_BASE = import.meta.env.VITE_API_BASE || "";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    credentials: "include", // the session cookie is cross-origin (frontend/backend run on different ports) -- without this, sign-in state would never actually reach the backend
    ...options,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      /* ignore */
    }
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

async function uploadForm(path, form, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, { method: "POST", body: form, credentials: "include", ...options });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      /* ignore */
    }
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

export const api = {
  capabilities: () => request("/api/capabilities"),
  voices: () => request("/api/voices"),
  musicStylesWithAi: () => request("/api/music/styles?include_ai=true"),
  musicStyles: () => request("/api/music/styles"),
  captionStyles: () => request("/api/caption-styles"),
  templates: () => request("/api/templates"),

  createSlideshow: (payload) => request("/api/slideshow", { method: "POST", body: JSON.stringify(payload) }),

  stats: () => request("/api/stats"),

  brandKits: () => request("/api/brand-kits"),
  createBrandKit: (payload) => request("/api/brand-kits", { method: "POST", body: JSON.stringify(payload) }),
  updateBrandKit: (id, payload) => request(`/api/brand-kits/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteBrandKit: (id) => request(`/api/brand-kits/${id}`, { method: "DELETE" }),
  uploadBrandKitLogo: (id, file) => {
    const form = new FormData();
    form.append("file", file);
    return uploadForm(`/api/brand-kits/${id}/logo`, form);
  },

  recipes: () => request("/api/recipes"),
  saveRecipe: (payload) => request("/api/recipes", { method: "POST", body: JSON.stringify(payload) }),
  deleteRecipe: (id) => request(`/api/recipes/${id}`, { method: "DELETE" }),
  createVideo: (payload) => request("/api/videos", { method: "POST", body: JSON.stringify(payload) }),
  createBatch: (payload) => request("/api/videos/batch", { method: "POST", body: JSON.stringify(payload) }),
  makeThumbnail: (id, body) => request(`/api/videos/${id}/thumbnail`, { method: "POST", body: JSON.stringify(body) }),
  deleteJob: (id) => request(`/api/videos/${id}`, { method: "DELETE" }),
  getVideo: (id) => request(`/api/videos/${id}`),
  listVideos: (limit = 50) => request(`/api/videos?limit=${limit}`),
  getBatch: (batchId) => request(`/api/videos/batch/${batchId}`),
  batchZipUrl: (batchId) => `${API_BASE}/api/videos/batch/${batchId}/zip`,

  uploadForRepurpose: (file, onProgress, trimSilenceGaps = false) => {
    const form = new FormData();
    form.append("file", file);
    form.append("trim_silence_gaps", trimSilenceGaps ? "true" : "false");
    return uploadForm("/api/repurpose/upload", form);
  },
  createRepurposeBatch: (payload) => request("/api/repurpose", { method: "POST", body: JSON.stringify(payload) }),

  translateVideo: (payload) => request("/api/translate", { method: "POST", body: JSON.stringify(payload) }),

  generateAudio: (payload) => request("/api/audio", { method: "POST", body: JSON.stringify(payload) }),

  generateImage: (payload) => request("/api/images", { method: "POST", body: JSON.stringify(payload) }),
  getImage: (id) => request(`/api/images/${id}`),
  generateImageBatch: (payload) => request("/api/images/batch", { method: "POST", body: JSON.stringify(payload) }),
  getImageBatch: (batchId) => request(`/api/images/batch/${batchId}`),

  avatarVoices: () => request("/api/avatar/voices"),
  avatarPresets: () => request("/api/avatar/presets"),
  avatarCredits: () => request("/api/avatar/credits"),
  generateAvatar: (payload) => request("/api/avatar", { method: "POST", body: JSON.stringify(payload) }),
  getAvatar: (id) => request(`/api/avatar/${id}`),

  lipsyncConfigured: () => request("/api/lipsync/configured"),
  generateLipsync: (payload) => request("/api/lipsync", { method: "POST", body: JSON.stringify(payload) }),
  getLipsync: (id) => request(`/api/lipsync/${id}`),

  voiceCloningEligibility: () => request("/api/voices/clone/eligibility"),
  clonedVoices: () => request("/api/voices/cloned"),
  libraryVoices: () => request("/api/voices/library"),
  cloneVoice: (name, files) => {
    const form = new FormData();
    form.append("name", name);
    for (const f of files) form.append("files", f);
    return uploadForm("/api/voices/clone", form);
  },
  deleteClonedVoice: (voiceId) => request(`/api/voices/cloned/${voiceId}`, { method: "DELETE" }),

  generateSoundEffect: (payload) => request("/api/audio-tools/sound-effect", { method: "POST", body: JSON.stringify(payload) }),
  getSoundEffect: (id) => request(`/api/audio-tools/sound-effect/${id}`),
  isolateAudio: (file) => {
    const form = new FormData();
    form.append("file", file);
    return uploadForm("/api/audio-tools/isolate", form);
  },
  getIsolateJob: (id) => request(`/api/audio-tools/isolate/${id}`),
  changeVoice: (voiceId, file) => {
    const form = new FormData();
    form.append("voice_id", voiceId);
    form.append("file", file);
    return uploadForm("/api/audio-tools/voice-changer", form);
  },
  getVoiceChangerJob: (id) => request(`/api/audio-tools/voice-changer/${id}`),

  aiVideoOptions: () => request("/api/ai-video/options"),
  getAiVideo: (id) => request(`/api/ai-video/${id}`),
  createAiVideo: ({ prompt, aspectRatio, duration, resolution, file, imageId }) => {
    const form = new FormData();
    form.append("prompt", prompt);
    form.append("aspect_ratio", aspectRatio);
    form.append("duration", String(duration));
    form.append("resolution", resolution);
    if (file) form.append("file", file);
    if (imageId) form.append("image_id", imageId);
    return uploadForm("/api/ai-video", form);
  },
  imageTool: (tool, { file, imageId }) => {
    const form = new FormData();
    if (file) form.append("file", file);
    if (imageId) form.append("image_id", imageId);
    return uploadForm(`/api/images/tools/${tool}`, form);
  },
  uploadImage: (file) => {
    const form = new FormData();
    form.append("file", file);
    return uploadForm("/api/assets/upload-image", form);
  },

  // --- Accounts / auth -------------------------------------------------------
  authConfig: () => request("/api/auth/config"),
  me: () => request("/api/auth/me"),
  logout: () => request("/api/auth/logout", { method: "POST" }),
  verifyTurnstile: (token) => request("/api/auth/turnstile-verify", { method: "POST", body: JSON.stringify({ token }) }),
  googleLoginUrl: (ref) => `${API_BASE}/api/auth/google/login${ref ? `?ref=${encodeURIComponent(ref)}` : ""}`,
  adminListUsers: () => request("/api/auth/admin/users"),
  adminUpdateUser: (id, payload) => request(`/api/auth/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),

  // --- Billing / credits -------------------------------------------------------
  billingConfig: () => request("/api/billing/config"),
  billingPackages: () => request("/api/billing/packages"),
  billingCosts: () => request("/api/billing/costs"),
  apiKeys: () => request("/api/keys"),
  createApiKey: (body) => request("/api/keys", { method: "POST", body: JSON.stringify(body) }),
  updateApiKey: (id, body) => request(`/api/keys/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  revokeApiKey: (id) => request(`/api/keys/${id}`, { method: "DELETE" }),
  billingQuote: (body) => request("/api/billing/quote", { method: "POST", body: JSON.stringify(body) }),
  billingBalance: () => request("/api/billing/balance"),
  accountSummary: () => request("/api/account/summary"),
  deleteAccount: (confirm_email) => request("/api/account/delete", { method: "POST", body: JSON.stringify({ confirm_email }) }),
  billingHistory: () => request("/api/billing/history"),
  paddleConfirm: (transactionId) => request("/api/billing/paddle/confirm", { method: "POST", body: JSON.stringify({ transaction_id: transactionId }) }),
  requestRefund: (purchaseId) => request(`/api/billing/purchases/${purchaseId}/refund`, { method: "POST" }),
  billingPortal: () => request("/api/billing/portal", { method: "POST" }),
  createCheckout: (packageId) => request("/api/billing/checkout", { method: "POST", body: JSON.stringify({ package_id: packageId }) }),

  // --- Referrals -----------------------------------------------------------------
  referralInfo: () => request("/api/referrals/me"),
};

export function mediaUrl(path) {
  if (!path) return null;
  return `${API_BASE}${path}`;
}

export { API_BASE };
