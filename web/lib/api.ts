// API client. Identity = a signed token from /auth (staff: password + one-time code; citizen: phone OTP).
// Citizens can also file without signing in; each complaint then gets a private tracking token kept on this device.
export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Role = "citizen" | "officer" | "reviewer" | "supervisor" | "admin";
export type Session = { token: string; role: Role; name: string; department?: string | null; username?: string; expiresAt: number };

// Demo accounts seeded by the API when DEMO_STAFF_PASSWORD is set (local demo only).
export const DEMO_ACCOUNTS = [
  { username: "reviewer.patil", label: "S. Patil — Grievance reviewer" },
  { username: "officer.water", label: "R. Deshmukh — Water Supply officer (D002)" },
  { username: "officer.pwd", label: "M. Shaikh — Public Works officer (D001)" },
  { username: "supervisor.water", label: "A. Kulkarni — Water Supply supervisor (D002)" },
  { username: "admin", label: "District admin" },
];
export const DEPARTMENT_NAMES: Record<string, string> = { D001: "Public Works", D002: "Water Supply" };

const KEY = "nivaran.session";
const TRACK = "nivaran.track";

export function getSession(): Session | null {
  if (typeof window === "undefined") return null;
  try {
    const s = JSON.parse(localStorage.getItem(KEY) ?? "null") as Session | null;
    if (!s || s.expiresAt * 1000 < Date.now()) return null;
    return s;
  } catch {
    return null;
  }
}
export function setSession(s: Session | null) {
  if (s) localStorage.setItem(KEY, JSON.stringify(s));
  else localStorage.removeItem(KEY);
  window.dispatchEvent(new Event("nivaran-session"));
}
export const isStaff = (s: Session | null) => !!s && s.role !== "citizen";

export function saveTrack(ref: string, token: string) {
  const all = JSON.parse(localStorage.getItem(TRACK) ?? "{}");
  all[ref] = token;
  localStorage.setItem(TRACK, JSON.stringify(all));
}
export function getTrack(ref: string): string | null {
  if (typeof window === "undefined") return null;
  return JSON.parse(localStorage.getItem(TRACK) ?? "{}")[ref] ?? null;
}

export class ApiError extends Error {
  constructor(public status: number, public rule: string | null, message: string) {
    super(message);
  }
}

/** `citizen: true` = a citizen screen: send only a citizen sign-in (never a staff token), plus the tracking token. */
export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; citizen?: boolean; track?: string | null } = {}): Promise<T> {
  const s = getSession();
  const headers: Record<string, string> = {};
  if (s && (!opts.citizen || s.role === "citizen")) headers["Authorization"] = `Bearer ${s.token}`;
  if (opts.track) headers["X-Track-Token"] = opts.track;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  const r = await fetch(`${API}${path}`, { method: opts.method ?? "GET", headers, body: opts.body === undefined ? undefined : JSON.stringify(opts.body) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (r.status === 401 && s && !path.startsWith("/auth")) setSession(null); // expired or revoked
    const d = data?.detail;
    const msg = typeof d === "string" ? d : d?.message ?? (Array.isArray(d) ? d.map((e: any) => e.msg).join("; ") : r.statusText);
    throw new ApiError(r.status, d?.rule ?? null, msg);
  }
  return data as T;
}

export function timeAgo(iso?: string | null): string {
  if (!iso) return "";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

export function dueIn(iso?: string | null): string {
  if (!iso) return "—";
  const h = (new Date(iso).getTime() - Date.now()) / 3600000;
  if (h < 0) return `overdue ${Math.ceil(-h / 24)} d`;
  if (h < 24) return `due in ${Math.ceil(h)} h`;
  return `due in ${Math.ceil(h / 24)} d`;
}

export function fmtDate(iso?: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
