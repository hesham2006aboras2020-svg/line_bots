const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });

const identifier = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/;
const moduleIds = new Set([
  "guardian", "anti_spam", "link_guard", "flood_control", "keyword_guard",
  "welcome", "rules", "member_report", "trusted_members", "admin_assistant",
  "announcements", "scheduler", "faq", "polls", "incident_manager",
  "behavior_analytics", "risk_monitor", "group_analytics", "subscriptions",
  "master_control",
]);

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
  if (declaredLength > 2_000_000) return json({ error: "Request is too large." }, 413);

  let parsed: unknown;
  try {
    parsed = await req.json();
  } catch {
    return json({ error: "Invalid JSON request." }, 400);
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return json({ error: "Invalid JSON request." }, 400);
  }
  if (new TextEncoder().encode(JSON.stringify(parsed)).length > 2_000_000) {
    return json({ error: "Request is too large." }, 413);
  }
  const body = parsed as Record<string, unknown>;

  const actorId = typeof body.actor_id === "string" ? body.actor_id.trim() : "";
  if (!actorId || actorId.length > 128) return json({ error: "Invalid actor ID." }, 400);

  const headers = {
    apikey: serviceKey,
    Authorization: `Bearer ${serviceKey}`,
    "Content-Type": "application/json",
  };
  const base = projectUrl.replace(/\/$/, "");

  if (body.action === "bootstrap_owner") {
    const check = await fetch(`${base}/rest/v1/platform_control?id=eq.1&select=id,owner_user_id`, { headers });
    if (!check.ok) return json({ error: "Owner configuration check failed." }, 502);
    const rows = await check.json();
    if (Array.isArray(rows) && rows.length > 0) {
      return json({ error: "Platform owner is already configured." }, 409);
    }
    const insert = await fetch(`${base}/rest/v1/platform_control`, {
      method: "POST",
      headers: { ...headers, Prefer: "return=minimal" },
      body: JSON.stringify({ id: 1, owner_user_id: actorId }),
    });
    if (!insert.ok) return json({ error: "Platform owner could not be initialized." }, 409);
    return json({ status: "owner_initialized" });
  }

  if (body.action !== "register_account") {
    return json({ error: "Unsupported action." }, 400);
  }

  const accountId = typeof body.account_id === "string" ? body.account_id.trim() : "";
  const tenantId = typeof body.tenant_id === "string" ? body.tenant_id.trim() : "";
  const displayName = typeof body.display_name === "string" ? body.display_name.trim() : "";
  const externalRef = typeof body.external_account_ref === "string" ? body.external_account_ref.trim() : null;
  const hasModuleId = Object.prototype.hasOwnProperty.call(body, "module_id");
  const moduleId = typeof body.module_id === "string" ? body.module_id.trim() : null;
  const session = body.session;

  if (!identifier.test(accountId) || !identifier.test(tenantId) ||
      !displayName || displayName.length > 120 ||
      (hasModuleId && (moduleId === null || !moduleIds.has(moduleId))) ||
      !session || typeof session !== "object" || Array.isArray(session) ||
      Object.keys(session).length === 0) {
    return json({ error: "Invalid account details or session payload." }, 400);
  }

  const sessionData = session as Record<string, unknown>;
  const lineMid = typeof sessionData.mid === "string" ? sessionData.mid.trim() : "";
  const hasRequiredCredentials =
    typeof sessionData.accessToken === "string" && sessionData.accessToken.length > 0 &&
    typeof sessionData.refreshToken === "string" && sessionData.refreshToken.length > 0 &&
    typeof sessionData.certificate === "string" && sessionData.certificate.length > 0 &&
    !!sessionData.e2ee && typeof sessionData.e2ee === "object" &&
    !Array.isArray(sessionData.e2ee);

  if (!lineMid || lineMid.length > 128 || !hasRequiredCredentials) {
    return json({ error: "OkLine session is missing required identity or credential fields." }, 400);
  }
  if (externalRef !== null && externalRef !== lineMid) {
    return json({ error: "External account reference does not match the session MID." }, 400);
  }

  const ownerResponse = await fetch(
    `${base}/rest/v1/platform_control?id=eq.1&select=owner_user_id`,
    { headers },
  );
  if (!ownerResponse.ok) return json({ error: "Owner authorization check failed." }, 502);
  const ownerRows = await ownerResponse.json();
  if (!Array.isArray(ownerRows) || ownerRows.length !== 1) {
    return json({ error: "Platform owner is not initialized. Run owner bootstrap first." }, 409);
  }
  if (ownerRows[0].owner_user_id !== actorId) return json({ error: "Forbidden." }, 403);

  const bucket = Deno.env.get("SUPABASE_SESSION_BUCKET") ?? "line-account-sessions";
  const storageKey = `${tenantId}/${accountId}/session.json`;
  const storageUrl = `${base}/storage/v1/object/${encodeURIComponent(bucket)}/${storageKey.split("/").map(encodeURIComponent).join("/")}`;
  const sessionBytes = new TextEncoder().encode(JSON.stringify(session));

  const upload = await fetch(storageUrl, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json", "x-upsert": "false" },
    body: sessionBytes,
  });
  if (!upload.ok) return json({ error: "Session upload failed." }, 502);

  const sessionPath = `/tmp/line_guard_sessions/${tenantId}/${accountId}/session.json`;
  let insert: Response | null = null;
  try {
    insert = await fetch(`${base}/rest/v1/bot_accounts`, {
      method: "POST",
      headers: { ...headers, Prefer: "return=minimal" },
      body: JSON.stringify({
        account_id: accountId,
        tenant_id: tenantId,
        display_name: displayName,
        integration: "okline",
        session_storage_key: storageKey,
        session_path: sessionPath,
        external_account_ref: externalRef,
      }),
    });
  } catch {
    insert = null;
  }

  if (!insert || !insert.ok) {
    let rolledBack = false;
    try {
      const deletion = await fetch(storageUrl, { method: "DELETE", headers });
      rolledBack = deletion.ok;
    } catch {
      rolledBack = false;
    }
    if (insert?.status === 409) return json({ error: "Account ID already exists." }, 409);
    return json({
      error: rolledBack
        ? "Account registration failed; uploaded session was rolled back."
        : "Account registration failed and session cleanup needs attention.",
    }, 502);
  }

  if (moduleId !== null) {
    let assignment: Response | null = null;
    try {
      assignment = await fetch(`${base}/rest/v1/bot_module_assignments`, {
        method: "POST",
        headers: { ...headers, Prefer: "return=minimal" },
        body: JSON.stringify({
          account_id: accountId,
          tenant_id: tenantId,
          module_id: moduleId,
          enabled: true,
          settings: {},
        }),
      });
    } catch {
      assignment = null;
    }

    if (!assignment || !assignment.ok) {
      let accountRolledBack = false;
      let sessionRolledBack = false;
      try {
        const deletion = await fetch(
          `${base}/rest/v1/bot_accounts?account_id=eq.${encodeURIComponent(accountId)}&tenant_id=eq.${encodeURIComponent(tenantId)}`,
          { method: "DELETE", headers: { ...headers, Prefer: "return=minimal" } },
        );
        accountRolledBack = deletion.ok;
      } catch {
        accountRolledBack = false;
      }
      try {
        const deletion = await fetch(storageUrl, { method: "DELETE", headers });
        sessionRolledBack = deletion.ok;
      } catch {
        sessionRolledBack = false;
      }
      if (assignment?.status === 409) {
        return json({ error: "This module is already assigned to another account in this tenant." }, 409);
      }
      return json({
        error: accountRolledBack && sessionRolledBack
          ? "Module assignment failed; account and session were rolled back."
          : "Module assignment failed and rollback needs attention.",
      }, 502);
    }
  }

  return json({
    status: "registered",
    account_id: accountId,
    session_storage_key: storageKey,
    module_id: moduleId,
  });
});
