import { useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3,
  Briefcase,
  ChevronDown,
  ChevronRight,
  ClipboardList,
  FileCheck,
  History,
  LayoutDashboard,
  LogOut,
  Map,
  MapPin,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  ShieldCheck,
  Sun,
  UserCircle,
  Users,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import api from "../api/client";
import { SecureImage } from "./SecureFile";
import NotificationBell from "./NotificationBell";
import OfflineSyncBanner from "./OfflineSyncBanner";

function getInitials(name) {
  if (!name) return "SS";
  const parts = name.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0] || ""}${parts[parts.length - 1][0] || ""}`.toUpperCase();
}

export default function DashboardLayout({ title, children }) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("smart_survey_sidebar_collapsed") === "1");
  const [jumpQuery, setJumpQuery] = useState("");
  const [openMenu, setOpenMenu] = useState(null);
  const [unseenAssignments, setUnseenAssignments] = useState(0);
  const jumpRef = useRef(null);
  const userMenuRef = useRef(null);
  const notificationRef = useRef(null);
  const sidebarRef = useRef(null);
  const mobileMenuRef = useRef(null);

  const [theme, setTheme] = useState(() => {
    const saved = localStorage.getItem("smart_survey_theme");
    if (saved === "dark" || saved === "light") return saved;
    return window.matchMedia?.("(prefers-color-scheme: dark)")?.matches ? "dark" : "light";
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("smart_survey_theme", theme);
  }, [theme]);

  useEffect(() => {
    localStorage.setItem("smart_survey_sidebar_collapsed", collapsed ? "1" : "0");
  }, [collapsed]);

  useEffect(() => {
    const onDocClick = (e) => {
      if (![jumpRef, userMenuRef, notificationRef].some((ref) => ref.current?.contains(e.target))) {
        setOpenMenu(null);
      }
      if (!sidebarRef.current?.contains(e.target) && !mobileMenuRef.current?.contains(e.target)) {
        setSidebarOpen(false);
      }
    };
    const onKeyDown = (e) => {
      if (e.key === "Escape") { setOpenMenu(null); setSidebarOpen(false); }
    };
    document.addEventListener("pointerdown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => { document.removeEventListener("pointerdown", onDocClick); document.removeEventListener("keydown", onKeyDown); };
  }, []);

  const toggleTheme = () => setTheme((prev) => (prev === "dark" ? "light" : "dark"));

  const isAdmin = user?.role === "admin";
  const isApprovedSurveyor =
    user?.role === "surveyor" && user?.approval_status === "approved" && user?.is_email_verified;

  useEffect(() => {
    if (!isApprovedSurveyor) { setUnseenAssignments(0); return undefined; }
    let active = true;
    const refresh = () => api.get("/surveyor/assignments/unseen-count").then(({ data }) => { if (active) setUnseenAssignments(data.count || 0); }).catch(() => {});
    refresh();
    window.addEventListener("surveysense:counts-changed", refresh);
    const timer = setInterval(refresh, 30000);
    return () => { active = false; clearInterval(timer); window.removeEventListener("surveysense:counts-changed", refresh); };
  }, [isApprovedSurveyor, user?.id]);

  const adminSections = useMemo(
    () => [
      {
        label: "OVERVIEW",
        items: [
          { to: "/admin/dashboard", label: "Dashboard", icon: LayoutDashboard },
          { to: "/admin/analytics", label: "Analytics & PDF", icon: BarChart3 },
        ],
      },
      {
        label: "FIELD OPERATIONS",
        items: [
          { to: "/admin/surveys", label: "Surveys", icon: ClipboardList },
          { to: "/admin/assignments", label: "Assignments", icon: MapPin },
          { to: "/admin/responses", label: "Responses", icon: FileCheck },
          { to: "/admin/live-map", label: "Live Field Map", icon: Map },
        ],
      },
      {
        label: "ADMINISTRATION",
        items: [
          { to: "/admin/users", label: "Surveyors", icon: Users },
          { to: "/admin/audit-logs", label: "Audit Logs", icon: History },
          { to: "/admin/profile", label: "My Profile", icon: UserCircle },
        ],
      },
    ],
    []
  );

  const surveyorSections = useMemo(
    () => [
      ...(isApprovedSurveyor
        ? [
            {
              label: "OVERVIEW",
              items: [{ to: "/surveyor/dashboard", label: "Dashboard", icon: LayoutDashboard }],
            },
            {
              label: "FIELD WORK",
              items: [
                { to: "/surveyor/assignments", label: "My Assignments", icon: Briefcase },
                { to: "/surveyor/surveys", label: "Published Surveys", icon: ClipboardList },
              ],
            },
          ]
        : []),
      {
        label: "ACCOUNT",
        items: [{ to: "/surveyor/profile", label: "My Profile", icon: UserCircle }],
      },
    ],
    [isApprovedSurveyor]
  );

  const sections = isAdmin ? adminSections : surveyorSections;
  const flatLinks = useMemo(() => sections.flatMap((s) => s.items), [sections]);

  const filteredJumpLinks = useMemo(() => {
    const q = jumpQuery.trim().toLowerCase();
    if (!q) return flatLinks;
    return flatLinks.filter((item) => item.label.toLowerCase().includes(q));
  }, [flatLinks, jumpQuery]);

  const handleLogout = async () => {
    // Commit the public route before clearing authentication so the private
    // route guard cannot briefly redirect an explicit sign-out to Login.
    flushSync(() => navigate("/", { replace: true }));
    await logout();
  };

  const handleJumpSelect = (to) => {
    setJumpQuery("");
    setOpenMenu(null);
    navigate(to);
  };

  const initials = getInitials(user?.full_name);
  const profilePath = isAdmin ? "/admin/profile" : "/surveyor/profile";

  return (
    <div className="app-shell">
      <aside ref={sidebarRef} className={`sidebar ${sidebarOpen ? "open" : ""} ${collapsed ? "collapsed" : ""}`}>
        <div className="sidebar-brand">
          <div className="sidebar-brand-left">
            <div className="sidebar-brand-icon" title="SurveySense">
              <img src="/icons/surveysense-pin.svg" alt="" width="28" height="32" />
            </div>
            <div className="sidebar-brand-text">
              <div className="sidebar-brand-title">SurveySense</div>
              <div className="sidebar-brand-sub">
                {isAdmin ? "Emerald Field Suite" : "Surveyor Portal"}
              </div>
            </div>
          </div>
          <button
            type="button"
            className="sidebar-collapse-btn"
            onClick={() => setCollapsed((v) => !v)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
          </button>
        </div>

        <nav className="sidebar-nav">
          {sections.map((section) => (
            <div key={section.label} className="sidebar-section">
              <div className="sidebar-section-label">{section.label}</div>
              {section.items.map((item) => {
                const Icon = item.icon;
                const active =
                  location.pathname === item.to ||
                  (item.to !== "/admin/dashboard" &&
                    item.to !== "/surveyor/dashboard" &&
                    location.pathname.startsWith(item.to));
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    title={collapsed ? item.label : undefined}
                    className={`sidebar-link ${active ? "active" : ""}`}
                    onClick={() => setSidebarOpen(false)}
                  >
                    <Icon size={17} />
                    <span>{item.label}</span>
                    {item.to === "/surveyor/assignments" && unseenAssignments > 0 && <span className="sidebar-count" aria-label={`${unseenAssignments} unopened assignments`}>{unseenAssignments > 99 ? "99+" : unseenAssignments}</span>}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-user-card">
            <div className="sidebar-avatar">
              {user?.profile_photo_path ? (
                <SecureImage
                  path={user.profile_photo_path}
                  alt={user.full_name}
                  style={{ width: "100%", height: "100%", objectFit: "cover" }}
                />
              ) : (
                initials
              )}
            </div>
            <div className="sidebar-user-meta" style={{ minWidth: 0 }}>
              <div
                style={{
                  fontSize: "13px",
                  fontWeight: 600,
                  color: "var(--text-primary)",
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                }}
              >
                {user?.full_name}
              </div>
              <div style={{ fontSize: "11px", color: "var(--text-secondary)", textTransform: "capitalize" }}>
                {user?.role}
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="sidebar-signout-btn"
            title="Sign Out"
          >
            <LogOut size={16} />
            <span>Sign Out</span>
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div style={{ display: "flex", alignItems: "center", gap: "12px", minWidth: 0 }}>
            <button
              type="button"
              className="topbar-icon-btn mobile-menu-btn"
              ref={mobileMenuRef}
              onClick={() => { setOpenMenu(null); setSidebarOpen((v) => !v); }}
              aria-label="Toggle navigation"
              aria-expanded={sidebarOpen}
            >
              <Menu size={18} />
            </button>
            <div className="topbar-breadcrumb">
              <span className="topbar-crumb-muted">SurveySense</span>
              <ChevronRight size={14} className="topbar-crumb-sep" />
              <h1 className="topbar-title">{title}</h1>
            </div>
          </div>

          <div className="topbar-actions">
            <div className="topbar-search-wrap" ref={jumpRef}>
              <Search size={14} className="topbar-search-icon" />
              <input
                type="text"
                className="topbar-search-input"
                placeholder="Jump to page (e.g. Surveys, Map)..."
                value={jumpQuery}
                onFocus={() => setOpenMenu("search")}
                onChange={(e) => {
                  setJumpQuery(e.target.value);
                  setOpenMenu("search");
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && filteredJumpLinks.length > 0) {
                    e.preventDefault();
                    handleJumpSelect(filteredJumpLinks[0].to);
                  }
                  if (e.key === "Escape") setOpenMenu(null);
                }}
              />
              {openMenu === "search" && (
                <div className="topbar-search-dropdown">
                  {filteredJumpLinks.length === 0 ? (
                    <div style={{ padding: "10px 12px", fontSize: "12.5px", color: "var(--text-muted)" }}>
                      No matching pages
                    </div>
                  ) : (
                    filteredJumpLinks.map((item) => {
                      const Icon = item.icon;
                      return (
                        <button
                          key={item.to}
                          type="button"
                          className="topbar-search-item"
                          onClick={() => handleJumpSelect(item.to)}
                        >
                          <Icon size={14} />
                          <span>{item.label}</span>
                        </button>
                      );
                    })
                  )}
                </div>
              )}
            </div>

            <button
              type="button"
              className="topbar-icon-btn"
              onClick={toggleTheme}
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              title={theme === "dark" ? "Light mode" : "Dark mode"}
            >
              {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
            </button>

            <div ref={notificationRef}>
              <NotificationBell open={openMenu === "notifications"} onToggle={() => { setSidebarOpen(false); setOpenMenu((current) => current === "notifications" ? null : "notifications"); }} />
            </div>

            <div style={{ position: "relative" }} ref={userMenuRef}>
              <button
                type="button"
                className="topbar-user-pill"
                onClick={() => { setSidebarOpen(false); setOpenMenu((current) => current === "user" ? null : "user"); }}
                aria-label="Profile and settings"
                aria-expanded={openMenu === "user"}
                aria-controls="profile-menu"
              >
                <span className="topbar-pill-avatar">
                  {user?.profile_photo_path ? (
                    <SecureImage
                      path={user.profile_photo_path}
                      alt={user.full_name}
                      style={{ width: "100%", height: "100%", objectFit: "cover" }}
                    />
                  ) : (
                    initials
                  )}
                </span>
                <span style={{ textTransform: "capitalize" }}>{user?.role}</span>
                <ChevronDown size={14} style={{ color: "var(--text-muted)" }} />
              </button>

              {openMenu === "user" && (
                <div
                  id="profile-menu"
                  className="topbar-search-dropdown profile-menu"
                >
                  <div style={{ padding: "8px 12px", borderBottom: "1px solid var(--border)" }}>
                    <div style={{ fontSize: "13px", fontWeight: 600 }}>{user?.full_name}</div>
                    <div style={{ fontSize: "11.5px", color: "var(--text-muted)" }}>{user?.email}</div>
                  </div>
                  <button
                    type="button"
                    className="topbar-search-item"
                    onClick={() => {
                      setOpenMenu(null);
                      navigate(profilePath);
                    }}
                  >
                    <UserCircle size={14} />
                    <span>My Profile</span>
                  </button>
                  <button
                    type="button"
                    className="topbar-search-item"
                    style={{ color: "var(--danger)" }}
                    onClick={handleLogout}
                  >
                    <LogOut size={14} />
                    <span>Sign Out</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="page-content">{user?.role === "surveyor" && <OfflineSyncBanner />}{children}</main>
      </div>
    </div>
  );
}
