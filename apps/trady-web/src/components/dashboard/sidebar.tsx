import { account, navItems } from "@/config/dashboard";

export function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-bars"><i /><i /><i /></span>
        <span>Trady</span>
      </div>
      <nav className="nav-list">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <button
              className={`nav-item${item.active ? " nav-item--active" : ""}`}
              key={item.id}
              type="button"
              aria-current={item.active ? "page" : undefined}
              tabIndex={-1}
            >
              <Icon size={20} />
              <span>{item.label}</span>
              {item.badge ? <b>{item.badge}</b> : null}
            </button>
          );
        })}
      </nav>
      <div className="upgrade-card">
        <span className="upgrade-icon">✶</span>
        <strong>Auction disabled</strong>
        <p>Advanced modules will appear here when configured on the VPS.</p>
        <button type="button" aria-disabled="true" tabIndex={-1}>Not configured</button>
      </div>
      <button className="theme-toggle" type="button" role="switch" aria-checked="true" aria-label="Dark theme" tabIndex={-1}>
        <span>☾</span>
        <strong>Dark Theme</strong>
        <i />
      </button>
      <p className="version">{account.version} <span>•</span> Account ID: {account.id}</p>
    </aside>
  );
}
