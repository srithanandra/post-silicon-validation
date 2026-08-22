import { NavLink } from "react-router-dom";

const NAV = [
  { to: "/projects", label: "Projects", icon: "📁" },
  { to: "/", label: "Project Overview", icon: "📊" },
  { to: "/history", label: "History", icon: "📈" },
  { to: "/peripheral", label: "Peripheral Dashboard", icon: "🔌" },
  { to: "/agents", label: "Agents / Runs", icon: "🤖" },
  { to: "/knowledge", label: "Knowledge Base", icon: "📚" },
];

interface SidebarProps {
  projectName: string;
}

export default function Sidebar({ projectName }: SidebarProps) {
  return (
    <aside className="sidebar">
      <div className="sidebar-logo">
        <div className="sidebar-logo-icon">🔬</div>
        <div className="sidebar-logo-text">
          POST SILICON
          <br />
          VALIDATION
        </div>
      </div>
      <nav className="sidebar-nav">
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/"}
            className={({ isActive }) => `nav-item${isActive ? " active" : ""}`}
          >
            <span>{item.icon}</span>
            {item.label}
          </NavLink>
        ))}
      </nav>
      <div className="sidebar-footer">
        <div className="sidebar-footer-label">ACTIVE PROJECT</div>
        <div className="sidebar-footer-project">{projectName}</div>
      </div>
    </aside>
  );
}
