const DATE_TIME = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

const DATE_ONLY = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "short",
  year: "numeric",
});

const RELATIVE = new Intl.RelativeTimeFormat("en", { numeric: "auto" });

export function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return DATE_TIME.format(d).replace(",", " ·");
}

export function fmtDate(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value.length <= 10 ? `${value}T00:00:00` : value);
  if (Number.isNaN(d.getTime())) return String(value);
  return DATE_ONLY.format(d);
}

export function fmtRelative(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  const diffSeconds = Math.round((d.getTime() - Date.now()) / 1000);
  const abs = Math.abs(diffSeconds);
  if (abs < 60) return RELATIVE.format(diffSeconds, "second");
  if (abs < 3600) return RELATIVE.format(Math.round(diffSeconds / 60), "minute");
  if (abs < 86400) return RELATIVE.format(Math.round(diffSeconds / 3600), "hour");
  if (abs < 86400 * 30) return RELATIVE.format(Math.round(diffSeconds / 86400), "day");
  if (abs < 86400 * 365) return RELATIVE.format(Math.round(diffSeconds / (86400 * 30)), "month");
  return RELATIVE.format(Math.round(diffSeconds / (86400 * 365)), "year");
}

export function toNumber(value: string | number | null | undefined): number {
  if (value === null || value === undefined || value === "") return 0;
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : 0;
}

export function fmtDecimal(
  value: string | number | null | undefined,
  maxFrac = 3,
  minFrac = 0,
): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = toNumber(value);
  return new Intl.NumberFormat("en-US", {
    maximumFractionDigits: maxFrac,
    minimumFractionDigits: minFrac,
  }).format(n);
}

export function fmtMoney(
  value: string | number | null | undefined,
  currency = "PKR",
  options?: { compact?: boolean },
): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = toNumber(value);
  const safeCurrency = /^[A-Za-z]{3}$/.test(currency) ? currency.toUpperCase() : "PKR";
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: safeCurrency,
      currencyDisplay: "narrowSymbol",
      notation: options?.compact ? "compact" : "standard",
      maximumFractionDigits: options?.compact ? 1 : 2,
      minimumFractionDigits: options?.compact ? 0 : 2,
    }).format(n);
  } catch {
    return `${safeCurrency} ${fmtDecimal(n, 2, 2)}`;
  }
}

export function fmtCompact(value: number): string {
  return new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(
    value,
  );
}

export function shortId(value: string | null | undefined): string {
  if (!value) return "—";
  return value.length > 10 ? `${value.slice(0, 8)}…` : value;
}

export function titleCase(value: string | null | undefined): string {
  if (!value) return "—";
  return value
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase())
    .replace(/\bPo\b/g, "PO").replace(/\bId\b/g, "ID");
}

const PERMISSION_ACRONYMS: Record<string, string> = {
  iam: "IAM",
  mdm: "MDM",
};

function humanizePermissionWords(value: string): string {
  return value
    .split("_")
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
    .join(" ");
}

export function fmtPermissionModule(module: string | null | undefined): string {
  if (!module) return "Other";
  const key = module.trim().toLowerCase();
  return PERMISSION_ACRONYMS[key] ?? humanizePermissionWords(module);
}

/**
 * Render a permission code as a readable label, e.g.
 * `procurement:contracts.read` -> `Procurement: Contracts (read)`.
 * Unknown or malformed codes are returned unchanged.
 */
export function fmtPermission(code: string | null | undefined): string {
  if (!code) return "—";
  const trimmed = code.trim();
  if (!trimmed) return "—";
  const separator = trimmed.indexOf(":");
  if (separator <= 0 || separator === trimmed.length - 1) return trimmed;
  const moduleName = trimmed.slice(0, separator);
  const rest = trimmed.slice(separator + 1);
  const actionSeparator = rest.lastIndexOf(".");
  if (actionSeparator <= 0 || actionSeparator === rest.length - 1) {
    return `${fmtPermissionModule(moduleName)}: ${humanizePermissionWords(rest)}`;
  }
  const resource = rest
    .slice(0, actionSeparator)
    .split(".")
    .filter(Boolean)
    .map(humanizePermissionWords)
    .join(" / ");
  const action = rest.slice(actionSeparator + 1).replace(/_/g, " ").toLowerCase();
  return `${fmtPermissionModule(moduleName)}: ${resource} (${action})`;
}

export function todayInput(): string {
  const d = new Date();
  const offset = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - offset).toISOString().slice(0, 10);
}

export function nowLocalInput(): string {
  const d = new Date();
  const offset = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - offset).toISOString().slice(0, 16);
}

export function localInputToIso(value: string | null | undefined): string | undefined {
  if (!value) return undefined;
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return undefined;
  return d.toISOString();
}

export function isoToLocalInput(value: string | null | undefined): string {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "";
  const offset = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - offset).toISOString().slice(0, 16);
}

export function dateDaysFromNow(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  const offset = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - offset).toISOString().slice(0, 10);
}

export function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `idem-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export function truncate(value: string, max = 80): string {
  if (value.length <= max) return value;
  return `${value.slice(0, max - 1)}…`;
}

export function sum(values: Array<string | number | null | undefined>): number {
  return values.reduce<number>((acc, v) => acc + toNumber(v), 0);
}

export function pct(part: number, whole: number): number {
  if (!whole) return 0;
  return Math.max(0, Math.min(100, (part / whole) * 100));
}
