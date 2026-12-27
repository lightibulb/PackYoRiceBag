import * as Dialog from "@radix-ui/react-dialog";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Command } from "cmdk";
import { AnimatePresence, motion } from "motion/react";
import {
  Building2,
  Check,
  ChevronsUpDown,
  Command as CommandIcon,
  Copy,
  LogOut,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Sun,
  Wheat,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, Navigate, NavLink, useLocation, useNavigate, useOutlet } from "react-router-dom";
import { toast } from "sonner";

import { BranchProvider, PermissionsProvider, ThemeProvider, useAuth, useBranch, usePermissions, useTheme } from "@/app/providers";
import { cn } from "@/lib/cn";
import { shortId } from "@/lib/format";
import { ALL_NAV_ITEMS, NAV_GROUPS, findActiveNav } from "@/lib/nav";

function BrandMark({ compact = false }: { compact?: boolean }) {
  return (
    <Link to="/" className="group flex items-center gap-3 rounded-xl outline-none">
      <span className="relative flex size-9 shrink-0 items-center justify-center rounded-[0.8rem] bg-[var(--primary-bright)] text-[#1a0d08] shadow-[0_10px_26px_-12px_rgba(239,85,53,0.9)] transition-transform duration-300 group-hover:rotate-[-6deg]">
        <Wheat className="size-[1.15rem]" strokeWidth={2.2} />
      </span>
      {!compact ? (
        <span className="min-w-0 leading-none">
          <span className="block font-display text-[1.12rem] font-semibold tracking-[-0.03em] text-[#f8f2e8]">
            PackYoRiceBag
          </span>
          <span className="mt-1 block text-[0.56rem] font-bold uppercase tracking-[0.22em] text-[#9e8f7d]">
            Mill Operations
          </span>
        </span>
      ) : null}
    </Link>
  );
}

function OrgBadge({ orgId }: { orgId: string }) {
  return (
    <div className="rounded-2xl border border-white/[0.08] bg-white/[0.035] p-3">
      <div className="flex items-center gap-2">
        <Building2 className="size-3.5 shrink-0 text-[#ff8d75]" />
        <span className="text-[0.62rem] font-bold uppercase tracking-[0.16em] text-[#9e8f7d]">Workspace</span>
      </div>
      <div className="mt-1.5 flex items-center justify-between gap-2">
        <code className="mono truncate text-[0.72rem] text-[#e9dfd1]" title={orgId}>
          {shortId(orgId)}
        </code>
        <button
          type="button"
          aria-label="Copy workspace ID"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(orgId);
              toast.success("Workspace ID copied");
            } catch {
              toast.error("Clipboard unavailable");
            }
          }}
          className="rounded-md p-1 text-[#9e8f7d] transition-colors hover:bg-white/10 hover:text-white"
        >
          <Copy className="size-3.5" />
        </button>
      </div>
    </div>
  );
}

function BranchPicker({ dark = false }: { dark?: boolean }) {
  const { branches, branchId, branch, setBranchId, loading, error } = useBranch();
  const active = branches.filter((b) => b.status === "active");
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button
          type="button"
          className={cn(
            "inline-flex h-10 max-w-[15rem] items-center gap-2 rounded-xl border px-3 text-[0.82rem] font-semibold transition-colors",
            dark
              ? "border-white/10 bg-white/[0.05] text-[#f2e9dd] hover:bg-white/[0.09]"
              : "border-[var(--line)] bg-[var(--panel)] text-[var(--ink)] hover:border-[var(--line-strong)]",
          )}
        >
          <span
            className={cn(
              "size-1.5 shrink-0 rounded-full",
              branch ? "bg-[var(--pine)] dark:bg-[#67cdb8]" : "bg-[var(--amber)] dark:bg-[#ecb351]",
            )}
          />
          <span className="truncate">
            {error
              ? "Branch unavailable"
              : loading
                ? "Loading branches…"
                : branch
                  ? `${branch.code} · ${branch.name}`
                  : "All branches"}
          </span>
          <ChevronsUpDown className="size-3.5 shrink-0 opacity-55" />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={8}
          className="z-[80] min-w-[17rem] overflow-hidden rounded-2xl border border-[var(--line-strong)] bg-[var(--panel)] p-1.5 shadow-[var(--shadow-pop)]"
        >
          <DropdownMenu.Label className="px-2.5 py-1.5 text-[0.64rem] font-bold uppercase tracking-[0.14em] text-[var(--muted)]">
            Working branch
          </DropdownMenu.Label>
          <DropdownMenu.Item
            onSelect={() => setBranchId(null)}
            className="flex cursor-pointer items-center justify-between gap-3 rounded-xl px-2.5 py-2 text-[0.84rem] font-medium text-[var(--ink-soft)] outline-none data-[highlighted]:bg-[var(--primary-soft)] data-[highlighted]:text-[var(--ink)]"
          >
            <span>All branches</span>
            {branchId === null ? <Check className="size-4 text-[var(--primary)]" /> : null}
          </DropdownMenu.Item>
          {active.map((item) => (
            <DropdownMenu.Item
              key={item.id}
              onSelect={() => {
                setBranchId(item.id);
                toast.success(`Scope set to ${item.name}`, { description: `Branch ${item.code}` });
              }}
              className="flex cursor-pointer items-center justify-between gap-3 rounded-xl px-2.5 py-2 text-[0.84rem] font-medium text-[var(--ink-soft)] outline-none data-[highlighted]:bg-[var(--primary-soft)] data-[highlighted]:text-[var(--ink)]"
            >
              <span className="min-w-0">
                <span className="block truncate">{item.name}</span>
                <span className="mono block text-[0.68rem] text-[var(--muted)]">{item.code}</span>
              </span>
              {branchId === item.id ? <Check className="size-4 shrink-0 text-[var(--primary)]" /> : null}
            </DropdownMenu.Item>
          ))}
          {active.length === 0 && !loading ? (
            <p className="px-2.5 py-3 text-[0.78rem] text-[var(--muted)]">No active branches yet.</p>
          ) : null}
          <div className="my-1.5 h-px bg-[var(--line)]" />
          <DropdownMenu.Item
            onSelect={() => navigateTo("/org/network")}
            className="flex cursor-pointer items-center gap-2 rounded-xl px-2.5 py-2 text-[0.8rem] font-semibold text-[var(--primary)] outline-none data-[highlighted]:bg-[var(--primary-soft)]"
          >
            <Building2 className="size-3.5" /> Manage branches
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

let navigateTo: (path: string) => void = () => undefined;
function useBindNavigate() {
  const navigate = useNavigate();
  navigateTo = navigate;
}

function SidebarContent({
  onNavigate,
  collapsed,
  onToggleCollapse,
}: {
  onNavigate?: () => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
}) {
  const { user, orgId, logout } = useAuth();
  const { can } = usePermissions();

  const groups = useMemo(
    () =>
      NAV_GROUPS.map((group) => ({
        ...group,
        items: group.items.filter((item) => can(item.perm)),
      })).filter((group) => group.items.length > 0),
    [can],
  );

  return (
    <div className="flex h-full flex-col bg-[#15100c] text-[#f6f0e5]">
      <div className={cn("flex h-[4.4rem] shrink-0 items-center border-b border-white/[0.07]", collapsed ? "justify-center px-2" : "justify-between px-5")}>
        <BrandMark compact={collapsed} />
        {!collapsed ? (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Collapse sidebar"
            className="hidden rounded-lg p-1.5 text-[#8f8171] transition-colors hover:bg-white/[0.07] hover:text-white lg:block"
          >
            <PanelLeftClose className="size-4" />
          </button>
        ) : null}
      </div>

      <nav className={cn("min-h-0 flex-1 overflow-y-auto py-3.5", collapsed ? "px-2" : "px-3")}>
        {groups.map((group) => (
          <div key={group.label} className="mb-4 last:mb-1">
            {!collapsed ? (
              <p className="mb-1.5 px-3 text-[0.6rem] font-bold uppercase tracking-[0.2em] text-[#7d7062]">
                {group.label}
              </p>
            ) : (
              <div className="mx-auto mb-2 h-px w-6 bg-white/10" />
            )}
            <div className="space-y-0.5">
              {group.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={onNavigate}
                  title={collapsed ? item.label : undefined}
                  className={({ isActive }) =>
                    cn(
                      "group relative flex items-center rounded-xl py-2 text-[0.83rem] font-semibold tracking-[-0.005em] transition-all duration-200",
                      collapsed ? "justify-center px-2" : "gap-2.5 px-3",
                      isActive
                        ? "bg-white/[0.085] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]"
                        : "text-[#b7a998] hover:bg-white/[0.045] hover:text-[#f6f0e5]",
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive ? (
                        <motion.span
                          layoutId="sidebar-active-bar"
                          className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-[#ff6b4a]"
                          transition={{ type: "spring", stiffness: 480, damping: 36 }}
                        />
                      ) : null}
                      <item.icon
                        className={cn(
                          "size-[1.05rem] shrink-0 transition-colors",
                          isActive ? "text-[#ff8164]" : "text-[#8d7f6f] group-hover:text-[#d9cbb9]",
                        )}
                        strokeWidth={2}
                      />
                      {!collapsed ? <span className="truncate">{item.label}</span> : null}
                    </>
                  )}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>

      <div className={cn("shrink-0 space-y-2.5 border-t border-white/[0.07] p-3", collapsed && "px-2")}>
        {!collapsed ? (
          <>
            <OrgBadge orgId={orgId ?? ""} />
            <div className="flex items-center gap-2.5 rounded-2xl bg-white/[0.035] p-2.5">
              <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#ff6b4a] to-[#b9321d] text-[0.75rem] font-bold text-white">
                {(user?.display_name ?? "?").slice(0, 1).toUpperCase()}
              </span>
              <div className="min-w-0 flex-1 leading-tight">
                <p className="truncate text-[0.8rem] font-semibold text-[#f6f0e5]">{user?.display_name}</p>
                <p className="mt-0.5 text-[0.66rem] text-[#938575]">Signed in</p>
              </div>
              <button
                type="button"
                onClick={() => void logout()}
                aria-label="Sign out"
                title="Sign out"
                className="rounded-lg p-1.5 text-[#9e8f7d] transition-colors hover:bg-white/10 hover:text-[#ff9a84]"
              >
                <LogOut className="size-4" />
              </button>
            </div>
            <p className="px-2 text-[0.64rem] leading-relaxed text-[#7d7062]">
              Created by <span className="font-semibold text-[#c9b9a4]">P. Aman</span>
            </p>
          </>
        ) : (
          <>
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label="Expand sidebar"
              className="flex w-full items-center justify-center rounded-xl py-2 text-[#9e8f7d] hover:bg-white/[0.06] hover:text-white"
            >
              <PanelLeftOpen className="size-4" />
            </button>
            <button
              type="button"
              onClick={() => void logout()}
              aria-label="Sign out"
              className="flex w-full items-center justify-center rounded-xl py-2 text-[#9e8f7d] hover:bg-white/[0.06] hover:text-[#ff9a84]"
            >
              <LogOut className="size-4" />
            </button>
          </>
        )}
      </div>
    </div>
  );
}

function CommandPalette({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const navigate = useNavigate();
  const { can } = usePermissions();
  const { theme, toggle } = useTheme();
  const { setBranchId, branches } = useBranch();
  const { clearOrgId } = useAuth();

  const items = useMemo(() => ALL_NAV_ITEMS.filter((item) => can(item.perm)), [can]);

  const go = (to: string) => {
    onOpenChange(false);
    navigate(to);
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay-anim fixed inset-0 z-[90] bg-[var(--overlay)] backdrop-blur-[4px]" />
        <Dialog.Content
          aria-label="Command palette"
          className="modal-anim cmdk-dialog fixed left-1/2 top-[12vh] z-[91] w-[calc(100vw-1.5rem)] max-w-xl -translate-x-1/2 overflow-hidden"
        >
          <Dialog.Title className="sr-only">Command palette</Dialog.Title>
          <Dialog.Description className="sr-only">Jump to any workspace page or run a quick action.</Dialog.Description>
          <Command loop label="Command palette">
            <div className="flex items-center gap-3 border-b border-[var(--line)] px-4 py-3">
              <Search className="size-4 shrink-0 text-[var(--muted)]" />
              <Command.Input autoFocus placeholder="Search pages, branches and actions…" className="cmdk-input" />
              <kbd className="mono hidden rounded-md border border-[var(--line)] bg-[var(--surface)] px-1.5 py-0.5 text-[0.64rem] text-[var(--muted)] sm:block">
                ESC
              </kbd>
            </div>
            <Command.List className="max-h-[60vh] overflow-y-auto p-2">
              <Command.Empty className="px-3 py-8 text-center text-[0.84rem] text-[var(--muted)]">
                No page or action matches that search.
              </Command.Empty>
              <Command.Group heading="Pages" className="cmdk-group">
                {items.map((item) => (
                  <Command.Item
                    key={item.to}
                    value={`${item.label} ${item.group} ${item.description}`}
                    onSelect={() => go(item.to)}
                    className="cmdk-item"
                  >
                    <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-[color-mix(in_srgb,var(--ink)_6%,transparent)] text-[var(--ink-soft)]">
                      <item.icon className="size-4" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-semibold text-[var(--ink)]">{item.label}</span>
                      <span className="block truncate text-[0.72rem] text-[var(--muted)]">{item.description}</span>
                    </span>
                    <span className="hidden text-[0.64rem] font-bold uppercase tracking-[0.12em] text-[var(--muted)] sm:block">
                      {item.group}
                    </span>
                  </Command.Item>
                ))}
              </Command.Group>
              {branches.length > 0 ? (
                <Command.Group heading="Switch branch" className="cmdk-group">
                  {branches
                    .filter((b) => b.status === "active")
                    .map((b) => (
                      <Command.Item
                        key={b.id}
                        value={`branch ${b.name} ${b.code}`}
                        onSelect={() => {
                          setBranchId(b.id);
                          toast.success(`Scope set to ${b.name}`);
                          onOpenChange(false);
                        }}
                        className="cmdk-item"
                      >
                        <Building2 className="size-4 shrink-0" />
                        <span className="flex-1">{b.name}</span>
                        <span className="mono text-[0.7rem]">{b.code}</span>
                      </Command.Item>
                    ))}
                </Command.Group>
              ) : null}
              <Command.Group heading="Actions" className="cmdk-group">
                <Command.Item
                  value="toggle dark light theme appearance"
                  onSelect={() => {
                    toggle();
                    onOpenChange(false);
                  }}
                  className="cmdk-item"
                >
                  {theme === "dark" ? <Sun className="size-4" /> : <Moon className="size-4" />}
                  <span className="flex-1">Switch to {theme === "dark" ? "light" : "dark"} appearance</span>
                </Command.Item>
                <Command.Item
                  value="change workspace organization id switch"
                  onSelect={() => {
                    onOpenChange(false);
                    clearOrgId();
                  }}
                  className="cmdk-item"
                >
                  <Building2 className="size-4" />
                  <span className="flex-1">Switch organization workspace</span>
                </Command.Item>
              </Command.Group>
            </Command.List>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function ShellFrame() {
  const { status, orgId } = useAuth();
  const { theme, toggle } = useTheme();
  const location = useLocation();
  const outlet = useOutlet();
  const activeNav = findActiveNav(location.pathname);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  useBindNavigate();

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
  }, [location.pathname]);

  if (status === "anonymous") return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (!orgId) return <Navigate to="/gate/org" replace />;

  return (
    <div className="min-h-dvh bg-transparent">
      {/* desktop sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 hidden border-r border-black/40 transition-[width] duration-300 lg:block",
          collapsed ? "w-[4.65rem]" : "w-[16.5rem]",
        )}
      >
        <SidebarContent collapsed={collapsed} onToggleCollapse={() => setCollapsed((v) => !v)} />
      </aside>

      {/* mobile drawer */}
      <AnimatePresence>
        {mobileOpen ? (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileOpen(false)}
              className="fixed inset-0 z-50 bg-black/55 backdrop-blur-[3px] lg:hidden"
            />
            <motion.aside
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ type: "spring", stiffness: 380, damping: 38 }}
              className="fixed inset-y-0 left-0 z-50 w-[17.5rem] shadow-2xl lg:hidden"
            >
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation"
                className="absolute right-3 top-4 z-10 rounded-lg p-1.5 text-[#b7a998] hover:bg-white/10 hover:text-white"
              >
                <X className="size-4" />
              </button>
              <SidebarContent
                collapsed={false}
                onToggleCollapse={() => setMobileOpen(false)}
                onNavigate={() => setMobileOpen(false)}
              />
            </motion.aside>
          </>
        ) : null}
      </AnimatePresence>

      <div className={cn("flex min-h-dvh flex-col transition-[padding] duration-300", collapsed ? "lg:pl-[4.65rem]" : "lg:pl-[16.5rem]")}>
        <header className="sticky top-0 z-30 flex h-[4.1rem] shrink-0 items-center gap-2 border-b border-[var(--line)] bg-[color-mix(in_srgb,var(--paper)_84%,transparent)] px-4 backdrop-blur-xl sm:gap-3 sm:px-6">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
            className="flex size-9 shrink-0 items-center justify-center rounded-xl border border-[var(--line)] bg-[var(--panel)] text-[var(--ink-soft)] lg:hidden"
          >
            <Menu className="size-4.5" />
          </button>

          <div className="hidden min-w-0 flex-1 items-baseline gap-2.5 sm:flex">
            <span className="truncate text-[0.7rem] font-bold uppercase tracking-[0.16em] text-[var(--muted)]">
              {activeNav?.group ?? "Workspace"}
            </span>
            <span className="text-[var(--line-strong)]">/</span>
            <span className="truncate text-[0.86rem] font-semibold text-[var(--ink)]">
              {activeNav?.label ?? "PackYoRiceBag"}
            </span>
          </div>
          <div className="flex-1 sm:hidden" />

          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="group hidden h-10 min-w-[13rem] items-center gap-2 rounded-xl border border-[var(--line)] bg-[var(--panel)] px-3 text-left text-[0.82rem] text-[var(--muted)] shadow-[var(--shadow-soft)] transition-colors hover:border-[var(--line-strong)] hover:text-[var(--ink)] sm:flex"
          >
            <Search className="size-4 shrink-0" />
            <span className="flex-1">Search or jump to…</span>
            <kbd className="mono inline-flex items-center gap-0.5 rounded-md border border-[var(--line)] bg-[var(--surface)] px-1.5 py-0.5 text-[0.64rem] font-semibold text-[var(--muted)]">
              <CommandIcon className="size-2.5" />K
            </kbd>
          </button>

          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            aria-label="Open command palette"
            className="flex size-9 items-center justify-center rounded-xl border border-[var(--line)] bg-[var(--panel)] text-[var(--muted)] sm:hidden"
          >
            <Search className="size-4" />
          </button>

          <div className="hidden items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--panel)] px-3 py-1.5 text-[0.7rem] font-semibold text-[var(--pine)] sm:flex dark:text-[#67cdb8]">
            <span className="pulse-dot size-1.5 rounded-full bg-current" />
            Live
          </div>

          <BranchPicker />

          <button
            type="button"
            onClick={toggle}
            aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            title={theme === "dark" ? "Light appearance" : "Dark appearance"}
            className="flex size-10 shrink-0 items-center justify-center rounded-xl border border-[var(--line)] bg-[var(--panel)] text-[var(--ink-soft)] transition-colors hover:border-[var(--line-strong)] hover:text-[var(--primary)]"
          >
            {theme === "dark" ? <Sun className="size-4" /> : <Moon className="size-4" />}
          </button>
        </header>

        <main className="relative mx-auto w-full max-w-[1480px] flex-1 px-4 py-5 sm:px-6 sm:py-7 lg:px-8">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            >
              {outlet}
            </motion.div>
          </AnimatePresence>
        </main>

        <footer className="mx-auto flex w-full max-w-[1480px] flex-wrap items-center justify-between gap-2 px-4 pb-6 text-[0.7rem] text-[var(--muted)] sm:px-6 lg:px-8">
          <span>
            PackYoRiceBag · Mill Operations Ledger · <span className="font-semibold text-[var(--ink-soft)]">Created by P. Aman</span>
          </span>
          <span className="mono text-[0.66rem]">workspace {orgId.slice(0, 8)}</span>
        </footer>
      </div>

      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </div>
  );
}

export function AppShell() {
  return (
    <ThemeProvider>
      <PermissionsProvider>
        <BranchProvider>
          <ShellFrame />
        </BranchProvider>
      </PermissionsProvider>
    </ThemeProvider>
  );
}
