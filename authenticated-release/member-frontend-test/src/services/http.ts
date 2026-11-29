import { previewAuth } from "./config";
const env = (import.meta as ImportMeta & { env: Record<string, string> }).env;
const baseUrl = (env.VITE_API_BASE_URL || env.VITE_API_URL || "/api").replace(
  /\/$/,
  "",
);
export const SESSION_EXPIRED = "medtek:session-expired";
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}
export async function request<T>(
  path: string,
  body?: unknown,
  sessionRequest = false,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      method: body === undefined ? "GET" : "POST",
      credentials: "include",
      headers: {
        Accept: "application/json",
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(30000),
    });
  } catch {
    throw new ApiError("Service unavailable. Please try again.", 0);
  }
  if (response.status === 401 && !sessionRequest && !previewAuth)
    window.dispatchEvent(new Event(SESSION_EXPIRED));
  if (response.status === 204) return undefined as T;
  const isJson = response.headers
    .get("content-type")
    ?.includes("application/json");
  if (!isJson)
    throw new ApiError(
      "Service unavailable. Please try again.",
      response.status,
    );
  let data: unknown;
  try {
    data = await response.json();
  } catch {
    throw new ApiError("Unable to read the server response.", response.status);
  }
  if (!response.ok) {
    const message =
      data &&
      typeof data === "object" &&
      "message" in data &&
      typeof data.message === "string"
        ? data.message
        : response.status === 401
          ? "Please sign in again."
          : "Request failed. Please try again.";
    throw new ApiError(message, response.status);
  }
  return data as T;
}
