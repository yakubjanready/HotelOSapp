// Browser-side endpoints. The browser runs on the host, so it reaches the
// published gateway/realtime ports on localhost. Override via NEXT_PUBLIC_* at
// build time if the stack is exposed elsewhere.
export const GATEWAY =
  process.env.NEXT_PUBLIC_GATEWAY_URL ?? "http://localhost:8080";
export const REALTIME =
  process.env.NEXT_PUBLIC_REALTIME_URL ?? "ws://localhost:8000";
