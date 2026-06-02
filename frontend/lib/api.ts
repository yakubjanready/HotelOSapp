import { GATEWAY } from "./config";

export type ApiResult = { ok: boolean; status: number; data: any };

// Call the API gateway with the caller's bearer token. The gateway verifies the
// JWT, applies coarse RBAC, and proxies to the owning service (which re-checks
// fine-grained permission).
export async function api(
  path: string,
  opts: { method?: string; body?: unknown; token: string | null } = { token: null }
): Promise<ApiResult> {
  const res = await fetch(`${GATEWAY}${path}`, {
    method: opts.method ?? "GET",
    headers: {
      "Content-Type": "application/json",
      ...(opts.token ? { Authorization: `Bearer ${opts.token}` } : {}),
    },
    body: opts.body != null ? JSON.stringify(opts.body) : undefined,
  });
  let data: any = null;
  try {
    data = await res.json();
  } catch {
    /* empty/non-JSON body */
  }
  return { ok: res.ok, status: res.status, data };
}
