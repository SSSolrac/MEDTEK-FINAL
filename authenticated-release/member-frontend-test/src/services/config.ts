const env = (import.meta as ImportMeta & { env: Record<string, string> }).env;
// Preview access requires explicit development opt-in; default/build access uses API auth.
export const previewAuth = env.VITE_AUTH_MODE === "preview" && import.meta.env.DEV;
