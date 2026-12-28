// The only link between the interface and the macro.
const key = location.hash.slice(1);

export async function call(action, args = {}) {
  const res = await fetch("/call", {
    method: "POST", headers: { "X-Key": key }, body: JSON.stringify({ do: action, with: args }),
  });
  const reply = await res.json();
  if (reply.error) throw new Error(reply.error);
  return reply.ok;
}

export async function picture() {
  const res = await fetch("/picture", { headers: { "X-Key": key } });
  if (!res.ok) throw new Error("The picture is no longer available. Take a new one.");
  return createImageBitmap(await res.blob());
}
