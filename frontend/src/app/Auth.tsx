import { zodResolver } from "@hookform/resolvers/zod";
import { AnimatePresence, motion } from "motion/react";
import {
  ArrowRight,
  BadgeCheck,
  Building2,
  Eye,
  EyeOff,
  KeyRound,
  Layers3,
  LogOut,
  Scale,
  ShieldCheck,
  Sparkles,
  Truck,
  Wheat,
} from "lucide-react";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { z } from "zod";

import { EnterpriseBackdrop, AnimatedNumber } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { Field, FormError, Input } from "@/components/ui/Form";
import { ProblemAlert } from "@/components/ui/Feedback";
import { useAuth } from "@/app/providers";
import { ApiError } from "@/lib/api";

const loginSchema = z.object({
  identity: z.string().trim().min(1, "Enter your login identity"),
  password: z.string().min(1, "Enter your password"),
});

type LoginValues = z.infer<typeof loginSchema>;

const CAPABILITIES = [
  { icon: Truck, title: "Gate to weighbridge", copy: "Arrival, tare, gross and reweigh — one auditable ticket." },
  { icon: Scale, title: "Quality to settlement", copy: "Specifications, deduction policies and payable value without spreadsheets." },
  { icon: ShieldCheck, title: "Evidence by default", copy: "Versioned records, idempotent commands and a complete audit trail." },
];

export function LoginPage() {
  const { status, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<unknown>(null);
  const from = (location.state as { from?: string } | null)?.from ?? "/";

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({ resolver: zodResolver(loginSchema), defaultValues: { identity: "", password: "" } });

  if (status === "authenticated") return <Navigate to={from} replace />;

  const onSubmit = handleSubmit(async (values) => {
    setServerError(null);
    try {
      await login(values.identity, values.password);
      navigate(from, { replace: true });
    } catch (err) {
      setServerError(err);
    }
  });

  return (
    <div className="relative min-h-dvh overflow-hidden bg-[var(--paper)] lg:grid lg:grid-cols-[1.08fr_0.92fr]">
      {/* Editorial panel */}
      <section className="relative hidden overflow-hidden bg-[#15100c] text-[#f6f0e5] lg:flex lg:flex-col lg:justify-between">
        <div aria-hidden className="pointer-events-none absolute inset-0">
          <div className="absolute -left-32 top-1/3 size-[34rem] rounded-full bg-[#e2452b]/25 blur-[130px]" />
          <div className="absolute -right-20 -top-24 size-[26rem] rounded-full bg-[#0f5b4c]/45 blur-[120px]" />
          <div
            className="absolute inset-0 opacity-[0.07]"
            style={{
              backgroundImage:
                "radial-gradient(circle at 1px 1px, #f6f0e5 1px, transparent 1px)",
              backgroundSize: "26px 26px",
            }}
          />
          <svg className="absolute -bottom-20 left-0 w-full opacity-[0.12]" viewBox="0 0 800 420" fill="none">
            {Array.from({ length: 11 }).map((_, i) => (
              <path
                key={i}
                d={`M-40 ${300 + i * 16} C 180 ${150 + i * 12}, 360 ${390 - i * 18}, 620 ${220 + i * 9} S 840 ${180 + i * 10}, 880 ${190 + i * 12}`}
                stroke="#f6f0e5"
                strokeWidth="1"
              />
            ))}
          </svg>
        </div>

        <header className="relative z-10 flex items-center justify-between px-10 pt-9 xl:px-14">
          <div className="flex items-center gap-3">
            <span className="flex size-10 items-center justify-center rounded-[0.85rem] bg-[#e2452b] text-white shadow-[0_10px_30px_-10px_rgba(226,69,43,0.9)]">
              <Wheat className="size-5" />
            </span>
            <div className="leading-none">
              <p className="font-display text-[1.25rem] font-semibold tracking-[-0.04em]">PackYoRiceBag</p>
              <p className="mt-1 text-[0.62rem] font-bold uppercase tracking-[0.24em] text-[#b7a895]">
                Mill Operations Ledger
              </p>
            </div>
          </div>
          <span className="rounded-full border border-white/15 bg-white/[0.04] px-3 py-1.5 text-[0.68rem] font-semibold uppercase tracking-[0.16em] text-[#d7c8b5]">
            Built for the 2027 mill floor
          </span>
        </header>

        <div className="relative z-10 px-10 py-10 xl:px-14">
          <motion.div
            initial={{ opacity: 0, y: 22 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
            className="max-w-xl"
          >
            <p className="mb-5 inline-flex items-center gap-2 text-[0.72rem] font-bold uppercase tracking-[0.2em] text-[#ff8d75]">
              <Sparkles className="size-3.5" /> Procure · Weigh · Inspect · Receive · Settle
            </p>
            <h1 className="font-display text-[3.4rem] font-semibold leading-[0.98] tracking-[-0.045em] xl:text-[4.1rem]">
              Every sack
              <br />
              accounted for.
              <span className="block text-[#ff8d75]">Every rupee defended.</span>
            </h1>
            <p className="mt-6 max-w-md text-[0.98rem] leading-relaxed text-[#cbbcab]">
              One calm operating picture for the gate, the weighbridge, the lab and the ledger — engineered so
              paddy arrives, quality is proven, and suppliers are paid on evidence.
            </p>
          </motion.div>

          <div className="mt-10 grid max-w-xl grid-cols-3 gap-3">
            {[
              { label: "Weighment capture", value: 2, suffix: "×", hint: "gross · tare", icon: Scale },
              { label: "Permission gates", value: 135, suffix: "+", hint: "least privilege", icon: KeyRound },
              { label: "Audit coverage", value: 100, suffix: "%", hint: "immutable trail", icon: BadgeCheck },
            ].map((stat, index) => (
              <motion.div
                key={stat.label}
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.18 + index * 0.08, duration: 0.5 }}
                className="rounded-2xl border border-white/10 bg-white/[0.045] p-4 backdrop-blur-md"
              >
                <stat.icon className="mb-2 size-4 text-[#ff8d75]" />
                <p className="font-display-clean text-[1.65rem] font-semibold leading-none text-white">
                  <AnimatedNumber value={stat.value} suffix={stat.suffix} />
                </p>
                <p className="mt-1.5 text-[0.74rem] font-semibold text-[#f0e6da]">{stat.label}</p>
                <p className="text-[0.68rem] text-[#a2937f]">{stat.hint}</p>
              </motion.div>
            ))}
          </div>
        </div>

        <footer className="relative z-10 flex items-end justify-between gap-6 px-10 pb-9 xl:px-14">
          <div className="space-y-2.5">
            {CAPABILITIES.map((item) => (
              <div key={item.title} className="flex items-center gap-2.5 text-[0.78rem] text-[#cbbcab]">
                <item.icon className="size-3.5 shrink-0 text-[#ff8d75]" />
                <span>
                  <span className="font-semibold text-[#f6f0e5]">{item.title}</span>
                  <span className="mx-1.5 text-[#6f6255]">/</span>
                  {item.copy}
                </span>
              </div>
            ))}
          </div>
        </footer>

        <div className="relative z-10 border-t border-white/10 px-10 py-4 text-[0.7rem] text-[#a2937f] xl:px-14">
          Crafted with intent by <span className="font-semibold text-[#f6f0e5]">P. Aman</span> · PackYoRiceBag © {new Date().getFullYear()}
        </div>
      </section>

      {/* Login form */}
      <section className="relative flex min-h-dvh flex-col justify-center px-5 py-10 sm:px-10 lg:px-14 xl:px-20">
        <EnterpriseBackdrop />
        <div className="relative z-10 mx-auto w-full max-w-[26rem]">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <span className="flex size-10 items-center justify-center rounded-[0.85rem] bg-[var(--primary)] text-[var(--primary-ink)]">
              <Wheat className="size-5" />
            </span>
            <div>
              <p className="font-display text-[1.25rem] font-semibold leading-none">PackYoRiceBag</p>
              <p className="mt-1 text-[0.6rem] font-bold uppercase tracking-[0.22em] text-[var(--muted)]">
                Mill Operations Ledger
              </p>
            </div>
          </div>

          <div className="mb-7">
            <p className="text-[0.7rem] font-bold uppercase tracking-[0.2em] text-[var(--primary)]">Welcome back</p>
            <h2 className="mt-2 font-display text-[2.35rem] font-semibold leading-[1.05] tracking-[-0.04em] text-[var(--ink)]">
              Sign in to the mill.
            </h2>
            <p className="mt-2.5 text-[0.88rem] leading-relaxed text-[var(--muted)]">
              Use the credentials issued by your organization administrator. Sessions are protected by an
              HttpOnly cookie and a rotating CSRF token.
            </p>
          </div>

          <form onSubmit={onSubmit} className="space-y-4" noValidate>
            <AnimatePresence initial={false}>
              {serverError ? (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: "auto" }}
                  exit={{ opacity: 0, height: 0 }}
                  className="overflow-hidden"
                >
                  {serverError instanceof ApiError && serverError.status >= 500 ? (
                    <ProblemAlert error={serverError} />
                  ) : (
                    <FormError
                      message={
                        serverError instanceof ApiError
                          ? serverError.detail || serverError.title
                          : "Sign in failed. Check your credentials and try again."
                      }
                    />
                  )}
                </motion.div>
              ) : null}
            </AnimatePresence>

            <Field label="Login identity" htmlFor="identity" error={errors.identity?.message} required>
              <Input
                id="identity"
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                placeholder="e.g. admin@packyooricebag.pk"
                invalid={!!errors.identity}
                className="!min-h-12 !text-[0.95rem]"
                {...register("identity")}
              />
            </Field>

            <Field label="Password" htmlFor="password" error={errors.password?.message} required>
              <div className="relative">
                <Input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  invalid={!!errors.password}
                  className="!min-h-12 !pr-12 !text-[0.95rem]"
                  {...register("password")}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2 top-1/2 flex size-9 -translate-y-1/2 items-center justify-center rounded-xl text-[var(--muted)] transition-colors hover:bg-[color-mix(in_srgb,var(--ink)_7%,transparent)] hover:text-[var(--ink)]"
                >
                  {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              </div>
            </Field>

            <Button
              type="submit"
              variant="primary"
              size="lg"
              loading={isSubmitting}
              className="mt-2 w-full"
              rightIcon={<ArrowRight className="size-4" />}
            >
              {isSubmitting ? "Verifying…" : "Enter workspace"}
            </Button>
          </form>

          <div className="mt-7 rounded-2xl border border-[var(--line)] bg-[var(--panel)]/70 p-4 text-[0.76rem] leading-relaxed text-[var(--muted)] backdrop-blur-sm">
            <div className="flex items-start gap-2.5">
              <Building2 className="mt-0.5 size-4 shrink-0 text-[var(--pine)]" />
              <p>
                <span className="font-semibold text-[var(--ink-soft)]">After sign-in</span> you will connect to your
                organization using its workspace ID. Ask your administrator if you do not have it.
              </p>
            </div>
          </div>

          <p className="mt-8 text-center text-[0.72rem] text-[var(--muted)] lg:hidden">
            Created by <span className="font-semibold text-[var(--ink-soft)]">P. Aman</span>
          </p>
        </div>
      </section>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/*  Organization gate                                                          */
/* -------------------------------------------------------------------------- */

const orgSchema = z.object({
  orgId: z
    .string()
    .trim()
    .regex(/^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/, "Enter a valid organization UUID"),
});

export function OrgGatePage() {
  const { user, orgId, setOrgId, logout } = useAuth();
  const navigate = useNavigate();
  const [checking, setChecking] = useState(false);
  const [checkError, setCheckError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<z.infer<typeof orgSchema>>({ resolver: zodResolver(orgSchema), defaultValues: { orgId: "" } });

  useEffect(() => {
    setCheckError(null);
  }, [orgId]);

  if (orgId) return <Navigate to="/" replace />;

  const onSubmit = handleSubmit(async (values) => {
    setChecking(true);
    setCheckError(null);
    try {
      // Validate by asking the backend for the organization's branches with this org id.
      const res = await fetch(`/api/v1/org/branches?org_id=${encodeURIComponent(values.orgId.trim())}`, {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      });
      if (res.status === 401) {
        setCheckError("Your session expired. Sign in again.");
        return;
      }
      if (res.status === 403) {
        setCheckError("This workspace exists, but your user does not have access to it. Choose another or ask an administrator.");
        return;
      }
      if (!res.ok) {
        setCheckError("We could not find an organization with that workspace ID.");
        return;
      }
      setOrgId(values.orgId.trim());
      navigate("/", { replace: true });
    } catch {
      setCheckError("Cannot reach the server to verify this workspace.");
    } finally {
      setChecking(false);
    }
  });

  return (
    <div className="relative flex min-h-dvh flex-col">
      <EnterpriseBackdrop />
      <header className="relative z-10 flex items-center justify-between px-5 py-5 sm:px-8">
        <div className="flex items-center gap-2.5">
          <span className="flex size-9 items-center justify-center rounded-xl bg-[var(--primary)] text-[var(--primary-ink)]">
            <Wheat className="size-4.5" />
          </span>
          <span className="font-display text-[1.15rem] font-semibold">PackYoRiceBag</span>
        </div>
        <Button variant="ghost" size="sm" onClick={() => void logout()} leftIcon={<LogOut className="size-3.5" />}>
          Sign out
        </Button>
      </header>

      <main className="relative z-10 flex flex-1 items-center justify-center px-5 py-10">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
          className="panel w-full max-w-lg overflow-hidden !rounded-[1.6rem]"
        >
          <div className="border-b border-[var(--line)] bg-[var(--surface)] px-7 py-6">
            <span className="mb-3 inline-flex items-center gap-2 rounded-full bg-[var(--primary-soft)] px-2.5 py-1 text-[0.68rem] font-bold uppercase tracking-[0.14em] text-[var(--primary)]">
              <Layers3 className="size-3.5" /> Step 2 of 2
            </span>
            <h1 className="font-display text-[1.9rem] font-semibold leading-tight tracking-[-0.035em] text-[var(--ink)]">
              Which mill are we opening?
            </h1>
            <p className="mt-2 text-[0.86rem] leading-relaxed text-[var(--muted)]">
              Signed in as <span className="font-semibold text-[var(--ink-soft)]">{user?.display_name}</span>. Enter your
              organization's workspace ID to scope every branch, ledger and permission to the right business.
            </p>
          </div>
          <form onSubmit={onSubmit} className="space-y-4 px-7 py-6" noValidate>
            {checkError ? <FormError message={checkError} /> : null}
            <Field
              label="Organization workspace ID"
              htmlFor="org-id"
              error={errors.orgId?.message}
              hint="A UUID shared by your administrator, for example 3f1c… . You can also open a link ending in ?org_id=…"
              required
            >
              <Input
                id="org-id"
                placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
                className="mono !text-[0.86rem]"
                autoComplete="off"
                spellCheck={false}
                invalid={!!errors.orgId}
                {...register("orgId")}
              />
            </Field>
            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <p className="text-[0.74rem] text-[var(--muted)]">Stored only in this browser.</p>
              <Button type="submit" variant="primary" loading={checking} rightIcon={<ArrowRight className="size-4" />}>
                Open workspace
              </Button>
            </div>
          </form>
        </motion.div>
      </main>
      <footer className="relative z-10 pb-6 text-center text-[0.72rem] text-[var(--muted)]">
        Created by <span className="font-semibold text-[var(--ink-soft)]">P. Aman</span>
      </footer>
    </div>
  );
}
