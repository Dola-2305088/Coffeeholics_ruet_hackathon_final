// Every call to our own server. The session cookie travels by itself.
export async function call(path, body, method) {
  const answer = await fetch("/api" + path, {
    method: method || (body ? "POST" : "GET"),
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body && JSON.stringify(body),
  });
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) {
    const detail = typeof data.detail === "string" ? data.detail : "Please check what you typed.";
    throw Object.assign(new Error(detail), { status: answer.status });
  }
  return data;
}
