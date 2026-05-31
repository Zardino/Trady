import { Bell, ChevronDown, Database, MessageSquare, Search, UserRound } from "lucide-react";
import { account } from "@/config/dashboard";

export function Topbar() {
  return (
    <header className="topbar">
      <label className="search-box">
        <Search size={18} />
        <input placeholder={account.searchPlaceholder} disabled />
        <span>⌘&nbsp; K</span>
      </label>
      <button className="date-btn" type="button" tabIndex={-1}>
        <Database size={16} />
        {account.dateLabel}
        <ChevronDown size={15} />
      </button>
      <div className="top-actions">
        <button type="button" className="top-icon" tabIndex={-1}>
          <Bell size={19} />
        </button>
        <button type="button" className="top-icon" tabIndex={-1}>
          <MessageSquare size={19} />
        </button>
        <button type="button" className="profile-btn" tabIndex={-1}>
          <span><UserRound size={22} /><i /></span>
          <strong>{account.name}</strong>
          <em>Account ID: {account.id}</em>
          <ChevronDown size={15} />
        </button>
      </div>
    </header>
  );
}
