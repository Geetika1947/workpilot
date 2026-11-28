/* ============================================================================
 * File: static/auth.js
 * Project: WorkPilot (AI Work Planner)
 * Purpose:
 *     Phase 1 & Phase 5 frontend authentication & incremental Google OAuth
 *     manager:
 *       - Loads /api/config to detect Firebase Auth Google sign-in availability
 *       - Handles "Continue with Google" via Firebase Auth Web SDK (loaded
 *         dynamically only when configured)
 *       - Falls back gracefully to "Local profile" (name + email) with a small
 *         notice if Firebase config is missing or sign-in fails
 *       - Handles "Try demo" ('demo' bearer token) isolated to data/demo/
 *       - Requests minimal Google API OAuth scopes incrementally via Google
 *         Identity Services only when a user turns on Calendar, Gmail, or Tasks.
 * ========================================================================== */

(function initAuthModule() {
  "use strict";

  const STORAGE_TOKEN_KEY = "workpilot_auth_token";
  const STORAGE_MODE_KEY = "workpilot_auth_mode";

  let publicConfig = null;
  let firebaseAuth = null;
  let activeMode = sessionStorage.getItem(STORAGE_MODE_KEY) || localStorage.getItem(STORAGE_MODE_KEY) || "";
  let activeToken = sessionStorage.getItem(STORAGE_TOKEN_KEY) || localStorage.getItem(STORAGE_TOKEN_KEY) || "";
  const googleScopeTokens = {};

  /**
   * Dynamically inject an external Google/Firebase script tag once.
   *
   * @param {string} src - Script URL.
   * @returns {Promise<void>}
   */
  function loadExternalScript(src) {
    return new Promise((resolve, reject) => {
      if (document.querySelector(`script[src="${src}"]`)) {
        resolve();
        return;
      }
      const script = document.createElement("script");
      script.src = src;
      script.async = true;
      script.onload = () => resolve();
      script.onerror = () => reject(new Error(`Failed to load ${src}`));
      document.head.appendChild(script);
    });
  }

  /**
   * Display a calm informational notice on the Login screen.
   *
   * @param {string} message - Notice message text.
   */
  function showLoginNotice(message) {
    const el = document.getElementById("login-notice");
    if (!el) {
      return;
    }
    if (!message) {
      el.classList.add("hidden");
      return;
    }
    el.textContent = message;
    el.classList.remove("hidden");
  }

  /**
   * Reveal the Local Profile fallback form on the Login screen.
   */
  function showLocalFallbackForm() {
    const panel = document.getElementById("local-login-panel");
    if (panel) {
      panel.classList.remove("hidden");
    }
  }

  /**
   * Initialize Firebase Auth compat SDK when /api/config reports it configured.
   *
   * @returns {Promise<boolean>} True if Firebase Auth is ready.
   */
  async function ensureFirebaseInitialized() {
    if (firebaseAuth) {
      return true;
    }
    if (!publicConfig || !publicConfig.firebase_configured || !publicConfig.firebase) {
      return false;
    }
    try {
      await loadExternalScript("https://www.gstatic.com/firebasejs/10.12.2/firebase-app-compat.js");
      await loadExternalScript("https://www.gstatic.com/firebasejs/10.12.2/firebase-auth-compat.js");
      if (!window.firebase.apps.length) {
        window.firebase.initializeApp(publicConfig.firebase);
      }
      firebaseAuth = window.firebase.auth();
      return true;
    } catch (_err) {
      return false;
    }
  }

  /**
   * Persist active authentication mode and bearer token in browser storage.
   *
   * @param {"google"|"local"|"demo"} mode - Session mode.
   * @param {string} token - Bearer token string.
   */
  function setSession(mode, token) {
    activeMode = mode;
    activeToken = token;
    if (mode === "demo") {
      sessionStorage.setItem(STORAGE_MODE_KEY, mode);
      sessionStorage.setItem(STORAGE_TOKEN_KEY, token);
      localStorage.removeItem(STORAGE_MODE_KEY);
      localStorage.removeItem(STORAGE_TOKEN_KEY);
    } else {
      localStorage.setItem(STORAGE_MODE_KEY, mode);
      localStorage.setItem(STORAGE_TOKEN_KEY, token);
      sessionStorage.removeItem(STORAGE_MODE_KEY);
      sessionStorage.removeItem(STORAGE_TOKEN_KEY);
    }
  }

  /**
   * Clear active authentication session and sign out of Firebase if active.
   */
  async function clearSession() {
    activeMode = "";
    activeToken = "";
    Object.keys(googleScopeTokens).forEach((k) => delete googleScopeTokens[k]);
    localStorage.removeItem(STORAGE_MODE_KEY);
    localStorage.removeItem(STORAGE_TOKEN_KEY);
    sessionStorage.removeItem(STORAGE_MODE_KEY);
    sessionStorage.removeItem(STORAGE_TOKEN_KEY);
    if (firebaseAuth && firebaseAuth.currentUser) {
      try {
        await firebaseAuth.signOut();
      } catch (_err) {
        // Ignore sign-out errors when offline.
      }
    }
  }

  /**
   * Return the current bearer token for API calls (refreshing Firebase ID token if needed).
   *
   * @returns {Promise<string>} Bearer token or empty string.
   */
  async function getActiveBearerToken() {
    if (activeMode === "google" && firebaseAuth && firebaseAuth.currentUser) {
      try {
        activeToken = await firebaseAuth.currentUser.getIdToken();
        return activeToken;
      } catch (_err) {
        return activeToken;
      }
    }
    return activeToken || "";
  }

  /**
   * Return loaded public /api/config metadata.
   *
   * @returns {Object|null}
   */
  function getPublicConfig() {
    return publicConfig;
  }

  /**
   * Request a single minimal Google OAuth access token via Google Identity Services.
   * Called ONLY when the user explicitly enables Calendar, Gmail, or Tasks.
   *
   * @param {"calendar"|"gmail"|"tasks"} sourceKey - Target Google connector key.
   * @returns {Promise<string>} Short-lived OAuth access token.
   */
  async function requestGoogleScopeToken(sourceKey) {
    if (googleScopeTokens[sourceKey]) {
      return googleScopeTokens[sourceKey];
    }
    const clientId = publicConfig && publicConfig.google_oauth_client_id;
    const scope = publicConfig && publicConfig.google_scopes && publicConfig.google_scopes[sourceKey];
    if (!clientId || !scope) {
      throw new Error(
        "Google OAuth Client ID is not configured in .env. Paste/upload/manual workflows continue to work."
      );
    }
    await loadExternalScript("https://accounts.google.com/gsi/client");
    if (!window.google || !window.google.accounts || !window.google.accounts.oauth2) {
      throw new Error("Google Identity Services could not load. Check network access or use paste/upload.");
    }

    return new Promise((resolve, reject) => {
      const tokenClient = window.google.accounts.oauth2.initTokenClient({
        client_id: clientId,
        scope,
        callback: (resp) => {
          if (resp && resp.access_token) {
            googleScopeTokens[sourceKey] = resp.access_token;
            resolve(resp.access_token);
          } else {
            reject(new Error((resp && resp.error) || "Google permission was cancelled or blocked."));
          }
        },
        error_callback: () => {
          reject(new Error("Google sign-in popup was blocked or closed."));
        },
      });
      tokenClient.requestAccessToken({ prompt: "consent" });
    });
  }

  /**
   * Return a cached OAuth access token for a Google source if connected in this tab.
   *
   * @param {"calendar"|"gmail"|"tasks"} sourceKey
   * @returns {string}
   */
  function getCachedGoogleToken(sourceKey) {
    return googleScopeTokens[sourceKey] || "";
  }

  /**
   * Initialize Login screen handlers and check for an existing valid session.
   *
   * @param {Function} onAuthenticated - Callback invoked once a user or demo session is ready.
   */
  async function initAuth(onAuthenticated) {
    try {
      publicConfig = await window.WorkPilotAPI.fetchPublicConfig();
    } catch (_err) {
      publicConfig = { firebase_configured: false };
    }

    if (!publicConfig.firebase_configured) {
      showLoginNotice(
        "Firebase Auth config is not set in .env — you can use a Local profile below or click Try demo."
      );
      showLocalFallbackForm();
    }

    const googleBtn = document.getElementById("btn-google-login");
    googleBtn.addEventListener("click", async () => {
      if (!publicConfig || !publicConfig.firebase_configured) {
        showLoginNotice(
          "Firebase Google sign-in needs FIREBASE_* variables in .env. Using Local profile fallback below."
        );
        showLocalFallbackForm();
        return;
      }
      googleBtn.disabled = true;
      try {
        const ready = await ensureFirebaseInitialized();
        if (!ready) {
          throw new Error("Firebase SDK could not initialize.");
        }
        const provider = new window.firebase.auth.GoogleAuthProvider();
        const result = await firebaseAuth.signInWithPopup(provider);
        const idToken = await result.user.getIdToken();
        setSession("google", idToken);
        await onAuthenticated();
      } catch (err) {
        showLoginNotice(
          `Google sign-in unavailable (${err.message}). You can sign in with Local profile below or Try demo.`
        );
        showLocalFallbackForm();
      } finally {
        googleBtn.disabled = false;
      }
    });

    const demoBtn = document.getElementById("btn-try-demo");
    demoBtn.addEventListener("click", async () => {
      setSession("demo", "demo");
      await onAuthenticated();
    });

    const localForm = document.getElementById("local-login-form");
    localForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const nameVal = document.getElementById("local-name-input").value.trim();
      const emailVal = document.getElementById("local-email-input").value.trim();
      if (!nameVal || !emailVal) {
        return;
      }
      try {
        const res = await window.WorkPilotAPI.loginLocalProfile(nameVal, emailVal);
        setSession("local", res.token);
        await onAuthenticated();
      } catch (err) {
        showLoginNotice(`Local login error: ${err.message}`);
      }
    });

    // Restore an existing session if present and valid.
    if (activeToken && activeMode) {
      if (activeMode === "google") {
        await ensureFirebaseInitialized();
      }
      try {
        await onAuthenticated();
      } catch (_err) {
        await clearSession();
      }
    }
  }

  window.WorkPilotAuth = {
    initAuth,
    getActiveBearerToken,
    getPublicConfig,
    clearSession,
    requestGoogleScopeToken,
    getCachedGoogleToken,
  };
})();
