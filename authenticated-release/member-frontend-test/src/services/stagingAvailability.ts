const env = (import.meta as ImportMeta & { env: Record<string, string> }).env;

// The original verified package was recovered, but its release manifest keeps
// official selection and signoff pending. Keep the feature disabled until that
// baseline is approved and authenticated integration acceptance is complete.
export const stagingFeaturesEnabled = env.VITE_STAGING_FEATURES_ENABLED === "true";
export const stagingUnavailableMessage =
  "Staging unavailable: the verified package is marked PENDING and has not passed authenticated release acceptance.";
