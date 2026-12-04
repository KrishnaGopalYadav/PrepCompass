"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  BellRing,
  BrainCircuit,
  BookOpen,
  CalendarDays,
  FileText,
  ClipboardCheck,
  GraduationCap,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Compass,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Newspaper,
  Settings,
  Sparkles,
  Sun,
  Timer,
  TrendingUp,
  X,
  type LucideIcon,
} from "lucide-react";
import { logoutAccount } from "@/lib/api";
import { useTheme } from "@/components/ThemeProvider";
import PlatformUpdates from "@/components/PlatformUpdates";

type Props = {
  children: React.ReactNode;
  userName: string;
  title: string;
};

type NavigationItem = {
  href: string;
  label: string;
  icon: LucideIcon;
};

const workspaceLinks: NavigationItem[] = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
];

const preparationLinks: NavigationItem[] = [
  { href: "/study-log", label: "Study log", icon: Timer },
  { href: "/planner", label: "Exam planner", icon: CalendarDays },
  { href: "/planner/roadmap", label: "Five-year roadmap", icon: CalendarDays },
  { href: "/planner/daily", label: "Daily plan", icon: Activity },
  { href: "/syllabus", label: "Syllabus library", icon: BookOpen },
  { href: "/study-materials", label: "Study materials", icon: BookOpen },
  { href: "/resources", label: "PYQ documents", icon: FileText },
  { href: "/pyq-library", label: "Official PYQ pipeline", icon: FileText },
  { href: "/pyq-coverage", label: "Syllabus & PYQ coverage", icon: BarChart3 },
  { href: "/pyq-review", label: "Question review", icon: ClipboardCheck },
  { href: "/assessments", label: "Mock assessments", icon: GraduationCap },
];

const insightLinks: NavigationItem[] = [
  { href: "/diagnostics", label: "AI diagnostics", icon: Sparkles },
  { href: "/current-affairs", label: "Current affairs", icon: Newspaper },
  { href: "/learning", label: "Adaptive learning", icon: BrainCircuit },
  { href: "/intelligence", label: "PYQ intelligence", icon: TrendingUp },
  { href: "/exam-intelligence", label: "Exam notifications", icon: BellRing },
  { href: "/notifications", label: "Notification inbox", icon: BellRing },
];

const accountLinks: NavigationItem[] = [
  { href: "/settings", label: "Settings", icon: Settings },
];

export default function AppShell({ children, userName, title }: Props) {
  const pathname = usePathname();
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();
  const [collapsed, setCollapsed] = useState(false);
  const [sidebarPreferenceLoaded, setSidebarPreferenceLoaded] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [preparationOpen, setPreparationOpen] = useState(true);
  const [collapsedGroupOpen, setCollapsedGroupOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);

  useEffect(() => {
    try {
      setCollapsed(window.localStorage.getItem("prepcompass-sidebar-collapsed") === "true");
    } catch {
      // The sidebar remains expanded when storage is unavailable.
    }
    setSidebarPreferenceLoaded(true);
  }, []);

  useEffect(() => {
    if (!sidebarPreferenceLoaded) return;
    try {
      window.localStorage.setItem("prepcompass-sidebar-collapsed", String(collapsed));
    } catch {
      // The current session still keeps the selected sidebar state.
    }
  }, [collapsed, sidebarPreferenceLoaded]);

  useEffect(() => {
    setMobileOpen(false);
    setCollapsedGroupOpen(false);
  }, [pathname]);

  useEffect(() => {
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMobileOpen(false);
        setCollapsedGroupOpen(false);
      }
    }

    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, []);

  // Add a consistent hover/focus explanation to all interactive controls.
  useEffect(() => {
    const decorate = (root: ParentNode) => {
      root.querySelectorAll<HTMLElement>("button, [role='button'], a.pc-nav-link").forEach(element => {
        if (element.dataset.tooltip) return;
        const svg = element.querySelector("svg");
        const iconClass = svg ? Array.from(svg.classList).find(name => name.startsWith("lucide-") && name !== "lucide") : undefined;
        const iconHelp: Record<string, string> = {
          "lucide-menu":"open the navigation menu","lucide-x":"close this panel",
          "lucide-chevron-down":"expand or collapse this section","lucide-chevron-right":"open this section",
          "lucide-search":"search this content","lucide-plus":"add a new item",
          "lucide-pencil":"edit this item","lucide-trash":"delete this item",
          "lucide-refresh-cw":"refresh the displayed data","lucide-calendar":"open the date selector",
          "lucide-more-horizontal":"show more actions","lucide-external-link":"open the linked source",
          "lucide-sun":"switch to light theme","lucide-moon":"switch to dark theme"
        };
        const label = element.getAttribute("aria-label")
          || element.getAttribute("title")
          || element.getAttribute("data-help")
          || element.textContent?.replace(/\s+/g, " ").trim()
          || svg?.getAttribute("aria-label")
          || (iconClass ? iconHelp[iconClass] || iconClass.replace("lucide-", "").replace(/-/g, " ") + " action" : "perform this action");
        const detail = "Click to " + label.charAt(0).toLowerCase() + label.slice(1).replace(/[.!?]+$/, "") + ".";
        element.dataset.tooltip = detail;
        if (!element.getAttribute("title")) element.setAttribute("title", detail);
        if (!element.getAttribute("aria-label") && !element.textContent?.trim()) element.setAttribute("aria-label", label);
      });
    };
    decorate(document);
    const observer = new MutationObserver(records => {
      records.forEach(record => record.addedNodes.forEach(node => {
        if (node instanceof HTMLElement) decorate(node);
      }));
    });
    observer.observe(document.body, { childList: true, subtree: true });
    return () => observer.disconnect();
  }, [pathname]);

  async function signOut() {
    setSigningOut(true);
    try {
      await logoutAccount();
    } finally {
      router.replace("/login");
      setSigningOut(false);
    }
  }

  const initials = userName.trim().slice(0, 1).toUpperCase() || "U";

  function renderLinks(items: NavigationItem[], compact: boolean, mobile: boolean) {
    return items.map(item => {
      const Icon = item.icon;
      const active = pathname === item.href || (item.href === "/assessments" && pathname.startsWith("/assessments/"));
      return (
        <Link
          key={item.href}
          href={item.href}
          title={compact ? item.label : undefined}
          aria-label={compact ? item.label : undefined}
          aria-current={active ? "page" : undefined}
          onClick={() => {
            if (mobile) setMobileOpen(false);
            setCollapsedGroupOpen(false);
          }}
          className={"pc-nav-link" + (active ? " active" : "")}
        >
          <Icon size={18} aria-hidden="true" />
          {!compact && <span>{item.label}</span>}
        </Link>
      );
    });
  }

  function renderSidebar(mobile = false) {
    const compact = collapsed && !mobile;
    const preparationExpanded = compact
      ? collapsedGroupOpen
      : preparationOpen;

    return (
      <div className={"pc-sidebar-inner" + (compact ? " is-compact" : "")}>
        <div className="pc-brand">
          <span className="pc-brand-mark"><Compass size={21} /></span>
          {!compact && (
            <span className="pc-brand-copy">
              <b>PrepCompass</b>
              <small>YOUR PREPARATION OS</small>
            </span>
          )}
          {mobile && (
            <button
              type="button"
              className="pc-mobile-close"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
            >
              <X size={19} />
            </button>
          )}
        </div>

        <div className="pc-sidebar-scroll">
          <section className="pc-nav-section" aria-label="Workspace navigation">
            {!compact && <div className="pc-nav-caption">WORKSPACE</div>}
            {renderLinks(workspaceLinks, compact, mobile)}
          </section>

          <section className="pc-nav-section pc-preparation-section" aria-label="Preparation navigation">
            <button
              type="button"
              className={"pc-nav-group" + (preparationLinks.some(item => pathname === item.href) ? " has-active-child" : "")}
              onClick={() => {
                if (compact) {
                  setCollapsedGroupOpen(open => !open);
                } else {
                  setPreparationOpen(open => !open);
                }
              }}
              aria-expanded={preparationExpanded}
              aria-label={compact ? "Toggle preparation navigation" : undefined}
              title={compact ? "Preparation" : undefined}
            >
              <CalendarDays size={18} aria-hidden="true" />
              {!compact && <span>PREPARATION</span>}
              {preparationExpanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
            </button>

            {preparationExpanded && (
              <div className={compact ? "pc-nav-flyout" : "pc-nav-subnav"}>
                {compact && <div className="pc-nav-flyout-title">PREPARATION</div>}
                {renderLinks(preparationLinks, false, mobile)}
              </div>
            )}
          </section>

          <section className="pc-nav-section" aria-label="Insights navigation">
            {!compact && <div className="pc-nav-caption pc-nav-caption-lower">INTELLIGENCE</div>}
            {renderLinks(insightLinks, compact, mobile)}
          </section>

          <section className="pc-nav-section" aria-label="Account navigation">
            {!compact && <div className="pc-nav-caption pc-nav-caption-lower">ACCOUNT</div>}
            {renderLinks(accountLinks, compact, mobile)}
          </section>
        </div>

        <div className="pc-sidebar-bottom">
          <div className="pc-user">
            <span className="pc-avatar">{initials}</span>
            {!compact && (
              <span className="pc-user-copy">
                <b>{userName}</b>
                <small>Personal workspace</small>
              </span>
            )}
          </div>
          <button
            type="button"
            className="pc-signout"
            onClick={signOut}
            disabled={signingOut}
            title={compact ? "Sign out" : undefined}
          >
            <LogOut size={17} aria-hidden="true" />
            {!compact && <span>{signingOut ? "Signing out…" : "Sign out"}</span>}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className={"pc-layout" + (collapsed ? " pc-collapsed" : "")}>
      <aside className="pc-sidebar" aria-label="Main navigation">
        {renderSidebar()}
        <button
          type="button"
          className="pc-collapse"
          onClick={() => {
            setCollapsed(value => !value);
            setCollapsedGroupOpen(false);
          }}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-pressed={collapsed}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
        </button>
      </aside>

      {mobileOpen && (
        <button
          type="button"
          className="pc-mobile-backdrop"
          aria-label="Close navigation"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {mobileOpen && (
        <aside className="pc-mobile-sidebar" aria-label="Mobile navigation" role="dialog" aria-modal="true">
          {renderSidebar(true)}
        </aside>
      )}

      <div className="pc-main">
        <header className="pc-topbar">
          <button
            type="button"
            className="pc-mobile-menu"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
            aria-expanded={mobileOpen}
          >
            <Menu size={20} />
          </button>

          <div className="pc-breadcrumb" aria-label={"Current page: " + title}>
            <span>PrepCompass</span>
            <ChevronRight size={14} aria-hidden="true" />
            <b>{title}</b>
          </div>

          <div className="pc-top-right">
            <button
              type="button"
              className="pc-theme-toggle"
              onClick={toggleTheme}
              aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
              title={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            >
              {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
              <span>{theme === "dark" ? "Light theme" : "Dark theme"}</span>
            </button>
            <span className="pc-local-status"><i /> CONNECTED WORKSPACE</span>
            <span className="pc-top-avatar" aria-label={userName}>{initials}</span>
          </div>
        </header>

        <PlatformUpdates />
        <main className="pc-page-content">{children}</main>
      </div>
    </div>
  );
}
