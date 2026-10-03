const env = (import.meta as ImportMeta & { env: Record<string, string> }).env;
// Temporary UI access. Set VITE_AUTH_MODE=api to restore backend authentication.
export const previewAuth = env.VITE_AUTH_MODE !== "api";
