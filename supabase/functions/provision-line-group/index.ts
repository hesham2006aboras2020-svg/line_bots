const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });

const identifier = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/;

function constantTimeEqual(a: string, b: string): boolean {
  const encoder = new TextEncoder();
  const left = encoder.encode(a);
  const right = encoder.encode(b);
  let diff = left.length ^ right.length;
  const length = Math.max(left.length, right.length);
  for (let i = 0; i < length; i++) {
    diff |= (left[i] ?? 0) ^ (right[i] ?? 0);
  }
  return diff === 0;
}

Deno.serve(async (req: Request) => {
  if (req.method !== "POST") return json({ error: "Method not allowed." }, 405);

  const expectedToken = Deno.env.get("LINE_GUARD_PROVISION_TOKEN") ?? "";
  const suppliedToken = req.headers.get("x-provision-token") ?? "";
  if (!expectedToken || !suppliedToken || !constantTimeEqual(expectedToken, suppliedToken)) {
    return json({ error: "Unauthorized." }, 401);
  }

  const projectUrl = Deno.env.get("SUPABASE_URL") ?? "";
  const serviceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "";
  if (!projectUrl || !serviceKey) {
    return json({ error: "Server provisioning is not configured." }, 503);
  }

  const declaredLength = Number(req.headers.get("content-length") ?? "0");
  if (declaredLength > 16_384) return json({ error: "Request is too large." }, 413);

  let parsed: unknown;
  try {
    parsed = await req.json();
  } catch {
    return json({ error: "Invalid JSON request." }, 400);
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed) ||
      new TextEncoder().encode(JSON.stringify(parsed)).length > 16_384) {
    return json({ error: "Invalid or oversized JSON request." }, 400);
  }

  const body = parsed as Record<string, unknown>;
  const actorId = typeof body.actor_id === "string" ? body.actor_id.trim() : "";
  const tenantId = typeof body.tenant_id === "string" ? body.tenant_id.trim() : "";
  const groupId = typeof body.group_id === "string" ? body.group_id.trim() : "";
  const ownerUserId = typeof body.owner_user_id === "string" ? body.owner_user_id.trim() : "";
  const accountId = typeof body.account_id === "string" ? body.account_id.trim() : "";
  const groupName = typeof body.group_name === "string" ? body.group_name.trim() : "";

  if (!identifier.test(actorId) || !identifier.test(tenantId) ||
      !identifier.test(groupId) || !identifier.test(ownerUserId) ||
      !identifier.test(accountId) || groupName.length > 120) {
    return json({ error: "Invalid group registration fields." }, 400);
  }

  const base = projectUrl.replace(/\/$/, "");
  const serviceHeaders = {
    apikey: serviceKey,
    Authorization: `Bearer ${serviceKey}`,
    "Content-Type": "application/json",
  };

  let response: Response;
  try {
    response = await fetch(`${base}/rest/v1/rpc/provision_line_group`, {
      method: "POST",
      headers: serviceHeaders,
      body: JSON.stringify({
        p_actor_id: actorId,
        p_tenant_id: tenantId,
        p_group_id: groupId,
        p_owner_user_id: ownerUserId,
        p_group_name: groupName,
        p_account_id: accountId,
      }),
    });
  } catch {
    return json({ error: "Supabase group provisioning endpoint is unreachable." }, 502);
  }

  if (!response.ok) {
    let message = "Group registration failed.";
    try {
      const details = await response.json();
      const raw = typeof details.message === "string" ? details.message : "";
      if (raw.includes("Platform owner permission")) {
        return json({ error: "Forbidden: platform owner permission required." }, 403);
      }
      if (raw.includes("already registered")) {
        return json({ error: "This group is already registered." }, 409);
      }
      if (raw.includes("does not exist in this tenant")) {
        return json({ error: "Selected bot account was not found in this tenant." }, 400);
      }
    } catch {
      // Keep the response generic; never expose database details.
    }
    return json({ error: message }, 502);
  }

  return json({
    status: "registered",
    tenant_id: tenantId,
    group_id: groupId,
    account_id: accountId,
    owner_user_id: ownerUserId,
  });
});
