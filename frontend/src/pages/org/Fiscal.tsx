import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarDays,
  CalendarRange,
  CalendarSearch,
  CheckCircle2,
  Clock,
  Infinity as InfinityIcon,
  Lock,
  Plus,
  RefreshCw,
  Save,
  Sparkles,
  Unlock,
} from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormGrid, Input, Select } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { PERIOD_TYPES } from "@/lib/constants";
import { fmtDate, fmtDateTime, todayInput } from "@/lib/format";

export function FiscalPage() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [selectedYearId, setSelectedYearId] = useState<string | null>(null);
  const [createYearOpen, setCreateYearOpen] = useState(false);
  const [createPeriodOpen, setCreatePeriodOpen] = useState(false);
  const [generateOpen, setGenerateOpen] = useState(false);
  const [periodAction, setPeriodAction] = useState<{ type: "close" | "reopen"; period: any } | null>(null);
  const [closeYearTarget, setCloseYearTarget] = useState<any | null>(null);

  const canRead = can("fiscal:years.read") || can("fiscal:periods.read");

  const years = useQuery({
    queryKey: ["fiscal-years"],
    queryFn: () => api.get<any[]>("/fiscal/years"),
    enabled: canRead,
  });

  const yearsData: any[] = years.data ?? [];
  const activeYearId = selectedYearId ?? yearsData.find((y) => y.status === "active")?.id ?? yearsData[0]?.id ?? null;
  const selectedYear = yearsData.find((y) => y.id === activeYearId) ?? null;

  const periods = useQuery({
    queryKey: ["fiscal-periods", activeYearId],
    queryFn: () => api.get<any[]>(`/fiscal/years/${activeYearId}/periods`),
    enabled: !!activeYearId && can("fiscal:periods.read"),
  });

  const periodsData: any[] = periods.data ?? [];

  const stats = useMemo(
    () => ({
      open: periodsData.filter((p) => p.status === "open").length,
      closed: periodsData.filter((p) => p.status === "closed").length,
      yearsActive: yearsData.filter((y) => y.status === "active").length,
    }),
    [periodsData, yearsData],
  );

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["fiscal-years"] });
    void queryClient.invalidateQueries({ queryKey: ["fiscal-periods"] });
    void queryClient.invalidateQueries({ queryKey: ["fiscal-lookup"] });
  };

  if (!canRead) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view fiscal calendars." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Organization"
        title="Fiscal calendar"
        description="Fiscal years and accounting periods govern when documents may be posted. End dates are exclusive: a year ending 2027-07-01 includes 2026-07-01 through 2027-06-30."
        icon={CalendarRange}
        actions={
          can("fiscal:years.create") ? (
            <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => setCreateYearOpen(true)}>
              New fiscal year
            </Button>
          ) : null
        }
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SpotlightCard className="p-4">
          <SectionLabel>Fiscal years</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--ink)]">{yearsData.length}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">{stats.yearsActive} active</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Open periods</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--pine)]">{stats.open}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">In {selectedYear?.label ?? "selected year"}</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Closed periods</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--info)]">{stats.closed}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Locked against posting</p>
        </SpotlightCard>
        <FiscalLookupCard />
      </div>

      <div className="grid gap-4 xl:grid-cols-[20rem_1fr]">
        <Card className="h-fit p-5">
          <div className="flex items-center justify-between gap-2">
            <SectionLabel>Years</SectionLabel>
            {can("fiscal:years.create") ? (
              <Button size="sm" variant="ghost" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateYearOpen(true)}>
                Add
              </Button>
            ) : null}
          </div>
          {years.isLoading ? (
            <div className="skeleton mt-3 h-40 rounded-2xl" />
          ) : years.error ? (
            <div className="mt-3">
              <ProblemAlert error={years.error} onRetry={() => void years.refetch()} />
            </div>
          ) : yearsData.length === 0 ? (
            <EmptyState
              compact
              icon={CalendarDays}
              title="No fiscal years"
              description="Create a fiscal year to begin defining accounting periods."
              className="mt-3 !border-[var(--line)] !bg-[var(--surface)]"
            />
          ) : (
            <div className="mt-3 space-y-1.5">
              {yearsData.map((year) => {
                const selected = year.id === activeYearId;
                return (
                  <button
                    key={year.id}
                    type="button"
                    onClick={() => setSelectedYearId(year.id)}
                    className={`w-full rounded-xl border p-3 text-left transition-colors ${
                      selected
                        ? "border-[var(--primary)] bg-[var(--primary-soft)]"
                        : "border-[var(--line)] bg-[var(--surface)] hover:border-[var(--line-strong)]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[0.86rem] font-semibold text-[var(--ink)]">{year.label}</span>
                      <StatusPill status={year.status} />
                    </div>
                    <p className="mt-1 text-[0.72rem] text-[var(--muted)]">
                      {fmtDate(year.start_date)} → {fmtDate(year.end_date)} <span className="opacity-70">(exclusive)</span>
                    </p>
                  </button>
                );
              })}
            </div>
          )}
        </Card>

        <div className="space-y-4">
          {selectedYear ? (
            <>
              <Card className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="text-[0.68rem] font-bold uppercase tracking-[0.16em] text-[var(--primary)]">Selected year</p>
                    <h2 className="mt-1 font-display text-[1.5rem] font-semibold text-[var(--ink)]">{selectedYear.label}</h2>
                    <p className="mt-1 text-[0.82rem] text-[var(--muted)]">
                      {fmtDate(selectedYear.start_date)} to {fmtDate(selectedYear.end_date)} (exclusive) ·{" "}
                      <StatusBadge status={selectedYear.status} />
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {can("fiscal:periods.generate") && selectedYear.status === "active" ? (
                      <Button size="sm" variant="secondary" leftIcon={<Sparkles className="size-3.5" />} onClick={() => setGenerateOpen(true)}>
                        Generate periods
                      </Button>
                    ) : null}
                    {can("fiscal:periods.create") && selectedYear.status === "active" ? (
                      <Button size="sm" variant="secondary" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreatePeriodOpen(true)}>
                        Custom period
                      </Button>
                    ) : null}
                    {can("fiscal:years.close") && selectedYear.status === "active" ? (
                      <Button size="sm" variant="ghost" leftIcon={<Lock className="size-3.5" />} onClick={() => setCloseYearTarget(selectedYear)}>
                        Close year
                      </Button>
                    ) : null}
                  </div>
                </div>
              </Card>

              <Card className="overflow-hidden">
                <div className="flex items-center justify-between gap-2 border-b border-[var(--line)] px-5 py-3.5">
                  <SectionLabel>Periods ({periodsData.length})</SectionLabel>
                  <Button size="sm" variant="ghost" leftIcon={<RefreshCw className="size-3.5" />} onClick={() => void periods.refetch()}>
                    Refresh
                  </Button>
                </div>
                {periods.isLoading ? (
                  <div className="space-y-2 p-5">
                    {Array.from({ length: 4 }).map((_, i) => (
                      <div key={i} className="skeleton h-14 rounded-xl" />
                    ))}
                  </div>
                ) : periods.error ? (
                  <div className="p-5">
                    <ProblemAlert error={periods.error} onRetry={() => void periods.refetch()} />
                  </div>
                ) : periodsData.length === 0 ? (
                  <div className="p-5">
                    <EmptyState
                      compact
                      icon={CalendarDays}
                      title="No periods defined"
                      description="Generate a monthly, quarterly or annual calendar, or add custom periods aligned to the mill's cycle."
                      action={
                        can("fiscal:periods.generate") ? (
                          <Button size="sm" variant="primary" leftIcon={<Sparkles className="size-3.5" />} onClick={() => setGenerateOpen(true)}>
                            Generate periods
                          </Button>
                        ) : undefined
                      }
                    />
                  </div>
                ) : (
                  <div className="divide-y divide-[var(--line)]">
                    {periodsData.map((period) => (
                      <div key={period.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
                        <div className="flex min-w-0 items-center gap-3">
                          <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-[var(--surface)] font-display-clean text-[0.86rem] font-semibold text-[var(--ink-soft)]">
                            {period.sequence}
                          </span>
                          <div className="min-w-0">
                            <p className="flex flex-wrap items-center gap-2 text-[0.86rem] font-semibold text-[var(--ink)]">
                              {period.label}
                              <span className="rounded-full bg-[var(--info-soft)] px-2 py-0.5 text-[0.62rem] font-bold uppercase tracking-wide text-[var(--info)]">
                                {period.period_type}
                              </span>
                              <StatusBadge status={period.status} />
                            </p>
                            <p className="mt-0.5 text-[0.74rem] text-[var(--muted)]">
                              {fmtDate(period.start_date)} → {fmtDate(period.end_date)} (exclusive)
                              {period.closed_at ? ` · closed ${fmtDateTime(period.closed_at)}` : ""}
                              {period.reopened_at ? ` · reopened ${fmtDateTime(period.reopened_at)}` : ""}
                            </p>
                          </div>
                        </div>
                        <div className="flex flex-wrap gap-1">
                          {period.status === "open" && can("fiscal:periods.close") ? (
                            <Button
                              size="sm"
                              variant="ghost"
                              leftIcon={<Lock className="size-3.5" />}
                              onClick={() => setPeriodAction({ type: "close", period })}
                            >
                              Close
                            </Button>
                          ) : null}
                          {period.status === "closed" && can("fiscal:periods.reopen") ? (
                            <Button
                              size="sm"
                              variant="ghost"
                              leftIcon={<Unlock className="size-3.5" />}
                              onClick={() => setPeriodAction({ type: "reopen", period })}
                            >
                              Reopen
                            </Button>
                          ) : null}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </>
          ) : (
            <EmptyState
              icon={CalendarDays}
              title="Create a fiscal year to get started"
              description="Fiscal years bound the periods available for posting. Most mills run July–June aligned to the crop cycle, but any range is allowed."
              className="!border-[var(--line)] !bg-[var(--panel)]"
            />
          )}
        </div>
      </div>

      {createYearOpen ? (
        <CreateYearSheet
          onClose={() => setCreateYearOpen(false)}
          onSaved={(year) => {
            setCreateYearOpen(false);
            setSelectedYearId(year.id);
            refresh();
          }}
        />
      ) : null}

      {createPeriodOpen && selectedYear ? (
        <CreatePeriodSheet
          year={selectedYear}
          onClose={() => setCreatePeriodOpen(false)}
          onSaved={() => {
            setCreatePeriodOpen(false);
            refresh();
          }}
        />
      ) : null}

      {generateOpen && selectedYear ? (
        <GeneratePeriodsSheet
          year={selectedYear}
          onClose={() => setGenerateOpen(false)}
          onSaved={() => {
            setGenerateOpen(false);
            refresh();
          }}
        />
      ) : null}

      <ActionDialog
        open={!!periodAction}
        onOpenChange={(next) => !next && setPeriodAction(null)}
        title={
          periodAction?.type === "close"
            ? `Close ${periodAction?.period.label}?`
            : `Reopen ${periodAction?.period.label}?`
        }
        description={
          periodAction?.type === "close"
            ? "Closed periods reject new postings. Existing documents remain visible and auditable."
            : "Reopening makes the period available for posting again. A reason is required and recorded in the audit trail."
        }
        confirmLabel={periodAction?.type === "close" ? "Close period" : "Reopen period"}
        tone={periodAction?.type === "close" ? "danger" : "primary"}
        requireReason={periodAction?.type === "reopen"}
        reasonLabel="Reopen reason"
        onConfirm={async (reason) => {
          if (!periodAction) return;
          try {
            if (periodAction.type === "close") {
              await api.post(`/fiscal/periods/${periodAction.period.id}/close`);
              toast.success(`${periodAction.period.label} closed`);
            } else {
              await api.post(`/fiscal/periods/${periodAction.period.id}/reopen`, { body: { reason } });
              toast.success(`${periodAction.period.label} reopened`);
            }
            refresh();
          } catch (err) {
            toast.error(errorMessage(err));
            throw err;
          }
        }}
      />

      <ActionDialog
        open={!!closeYearTarget}
        onOpenChange={(next) => !next && setCloseYearTarget(null)}
        title={`Close fiscal year ${closeYearTarget?.label ?? ""}?`}
        description="Closing a year locks its calendar. All periods in the year should be closed first. This is recorded in the audit trail."
        confirmLabel="Close fiscal year"
        tone="danger"
        onConfirm={async () => {
          if (!closeYearTarget) return;
          try {
            await api.post(`/fiscal/years/${closeYearTarget.id}/close`);
            toast.success("Fiscal year closed");
            setCloseYearTarget(null);
            refresh();
          } catch (err) {
            toast.error(errorMessage(err));
            throw err;
          }
        }}
      />
    </div>
  );
}

function FiscalLookupCard() {
  const [onDate, setOnDate] = useState(todayInput());
  const [lookupDate, setLookupDate] = useState<string | null>(null);

  const lookup = useQuery({
    queryKey: ["fiscal-lookup", lookupDate],
    queryFn: () => api.get<any>("/fiscal/periods/lookup", { query: { on_date: lookupDate } }),
    enabled: !!lookupDate,
    retry: false,
  });

  return (
    <SpotlightCard className="p-4 xl:col-span-1">
      <div className="flex items-center gap-2">
        <CalendarSearch className="size-4 text-[var(--primary)]" />
        <SectionLabel>Date lookup</SectionLabel>
      </div>
      <div className="mt-2 flex items-center gap-2">
        <Input type="date" value={onDate} onChange={(event) => setOnDate(event.target.value)} className="!h-9 text-[0.8rem]" />
        <Button size="sm" variant="secondary" disabled={!onDate} onClick={() => setLookupDate(onDate)}>
          Find
        </Button>
      </div>
      {lookup.isLoading ? <p className="mt-2 text-[0.76rem] text-[var(--muted)]">Looking up…</p> : null}
      {lookup.isError ? (
        <p className="mt-2 text-[0.76rem] leading-snug text-[var(--amber)]">{errorMessage(lookup.error)}</p>
      ) : null}
      {lookup.data ? (
        <div className="mt-2.5 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-2.5">
          <p className="text-[0.82rem] font-semibold text-[var(--ink)]">{lookup.data.label}</p>
          <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">
            {fmtDate(lookup.data.start_date)} → {fmtDate(lookup.data.end_date)} · period #{lookup.data.sequence}
          </p>
          <p className="mt-1 inline-flex items-center gap-1 text-[0.72rem] font-semibold" style={{ color: lookup.data.is_open ? "var(--pine)" : "var(--amber)" }}>
            {lookup.data.is_open ? <CheckCircle2 className="size-3.5" /> : <Lock className="size-3.5" />}
            {lookup.data.is_open ? "Open for posting" : "Closed for posting"}
          </p>
        </div>
      ) : null}
      {!lookupDate && !lookup.data ? (
        <p className="mt-2 text-[0.74rem] text-[var(--muted)]">Check which period covers a given date.</p>
      ) : null}
    </SpotlightCard>
  );
}

function CreateYearSheet({ onClose, onSaved }: { onClose: () => void; onSaved: (year: any) => void }) {
  const [label, setLabel] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const valid = !!label.trim() && !!startDate && !!endDate && endDate > startDate;

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<any>("/fiscal/years", {
        body: { label: label.trim(), start_date: startDate, end_date: endDate },
      });
      toast.success("Fiscal year created", { description: created.label });
      onSaved(created);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title="New fiscal year"
      description="A year is inclusive of its start date and exclusive of its end date. Periods must stay inside the year window."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!valid} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Create year
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Label" required hint="e.g. FY 2026–27.">
          <Input value={label} onChange={(event) => setLabel(event.target.value)} placeholder="e.g. FY 2026-27" />
        </Field>
        <FormGrid cols={2}>
          <Field label="Start date" required>
            <Input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
          </Field>
          <Field label="End date (exclusive)" required>
            <Input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} />
          </Field>
        </FormGrid>
        {startDate && endDate && endDate <= startDate ? (
          <InlineNote tone="amber">The end date must be after the start date because the upper bound is exclusive.</InlineNote>
        ) : null}
      </div>
    </Sheet>
  );
}

function CreatePeriodSheet({ year, onClose, onSaved }: { year: any; onClose: () => void; onSaved: () => void }) {
  const [label, setLabel] = useState("");
  const [startDate, setStartDate] = useState(year.start_date ?? "");
  const [endDate, setEndDate] = useState(year.end_date ?? "");
  const [periodType, setPeriodType] = useState("custom");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const valid = !!label.trim() && !!startDate && !!endDate && endDate > startDate;

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/fiscal/years/${year.id}/periods`, {
        body: { label: label.trim(), start_date: startDate, end_date: endDate, period_type: periodType },
      });
      toast.success("Period created");
      onSaved();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={`Add period to ${year.label}`}
      description="Periods must not overlap existing periods in the same year. The end date is exclusive."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!valid} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Create period
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Label" required>
            <Input value={label} onChange={(event) => setLabel(event.target.value)} placeholder="e.g. Jul 2026" />
          </Field>
          <Field label="Period type" required>
            <Select value={periodType} onChange={(event) => setPeriodType(event.target.value)}>
              {PERIOD_TYPES.map((type) => (
                <option key={type} value={type}>
                  {type.charAt(0).toUpperCase() + type.slice(1)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Start date" required>
            <Input type="date" value={startDate} min={year.start_date} max={year.end_date} onChange={(event) => setStartDate(event.target.value)} />
          </Field>
          <Field label="End date (exclusive)" required>
            <Input type="date" value={endDate} min={year.start_date} max={year.end_date} onChange={(event) => setEndDate(event.target.value)} />
          </Field>
        </FormGrid>
      </div>
    </Sheet>
  );
}

function GeneratePeriodsSheet({ year, onClose, onSaved }: { year: any; onClose: () => void; onSaved: () => void }) {
  const [periodType, setPeriodType] = useState("monthly");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const description: Record<string, string> = {
    monthly: "Splits the year into calendar months. The year must align to month boundaries.",
    quarterly: "Splits the year into three-month quarters aligned to the year start.",
    annual: "Creates a single period covering the whole year.",
    custom: "Use custom periods when the cycle does not match a standard cadence.",
  };

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<any[]>(`/fiscal/years/${year.id}/periods/generate`, {
        body: { period_type: periodType },
      });
      toast.success(`${created.length} period${created.length === 1 ? "" : "s"} generated`);
      onSaved();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={`Generate periods for ${year.label}`}
      description="The generator creates non-overlapping periods from the first day of the year to the exclusive end date."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} leftIcon={<Sparkles className="size-4" />} onClick={() => void submit()}>
            Generate
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <div className="grid grid-cols-2 gap-2.5">
          {(["monthly", "quarterly", "annual", "custom"] as const).map((type) => (
            <button
              key={type}
              type="button"
              onClick={() => setPeriodType(type)}
              className={`flex items-center gap-2.5 rounded-2xl border p-3 text-left transition-colors ${
                periodType === type
                  ? "border-[var(--primary)] bg-[var(--primary-soft)]"
                  : "border-[var(--line)] bg-[var(--surface)] hover:border-[var(--line-strong)]"
              }`}
            >
              {type === "monthly" ? (
                <CalendarDays className="size-4 text-[var(--primary)]" />
              ) : type === "quarterly" ? (
                <CalendarRange className="size-4 text-[var(--primary)]" />
              ) : type === "annual" ? (
                <InfinityIcon className="size-4 text-[var(--primary)]" />
              ) : (
                <Clock className="size-4 text-[var(--primary)]" />
              )}
              <span className="text-[0.84rem] font-semibold capitalize text-[var(--ink)]">{type}</span>
            </button>
          ))}
        </div>
        <InlineNote tone="primary">{description[periodType]}</InlineNote>
        <KeyValue
          items={[
            { label: "Year", value: year.label },
            { label: "Window", value: `${fmtDate(year.start_date)} → ${fmtDate(year.end_date)} (exclusive)` },
          ]}
        />
      </div>
    </Sheet>
  );
}
