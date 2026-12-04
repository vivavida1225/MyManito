const stateKey = "mymanito.kakao_oauth_state";
const redirectKey = "redirectPath";

function internalPath(value) {
  const path = Array.isArray(value) ? value[0] : value;
  if (typeof path !== "string" || !path.startsWith("/")) return null;
  try {
    const url = new URL(path, window.location.origin);
    return url.origin === window.location.origin ? url.pathname + url.search + url.hash : null;
  } catch {
    return null;
  }
}

export function storedLoginPath() {
  return internalPath(sessionStorage.getItem(redirectKey) ?? localStorage.getItem(redirectKey));
}

export function clearLoginPath() {
  sessionStorage.removeItem(redirectKey);
  localStorage.removeItem(redirectKey);
}

export function consumeKakaoState(returnedState) {
  const expected = sessionStorage.getItem(stateKey);
  if (!expected || returnedState !== expected) return false;
  sessionStorage.removeItem(stateKey);
  return true;
}

export function startKakaoLogin(redirect, requestMessageConsent = false) {
  const clientId = import.meta.env.VITE_KAKAO_REST_API_KEY;
  const redirectUri = import.meta.env.VITE_KAKAO_REDIRECT_URI;
  if (!clientId || !redirectUri) return "카카오 로그인 환경 설정을 확인해 주세요.";

  const bytes = window.crypto.getRandomValues(new Uint32Array(4));
  const state = Array.from(bytes, (n) => n.toString(16).padStart(8, "0")).join("");
  sessionStorage.setItem(stateKey, state);
  const path = internalPath(redirect);
  clearLoginPath();
  if (path) sessionStorage.setItem(redirectKey, path);
  const scope = requestMessageConsent ? "talk_message" : "profile_nickname,profile_image,account_email";
  const params = new URLSearchParams({ client_id: clientId, redirect_uri: redirectUri, response_type: "code", scope, state });
  window.location.assign(`https://kauth.kakao.com/oauth/authorize?${params}`);
  return "";
}
