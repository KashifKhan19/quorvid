import { useEffect, useRef, useState } from "react";
import { api } from "../../api";

export default function UserMenu({ user, onLoggedOut, onOpenReferral, onOpenAccount }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    function onClickOutside(e) {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  const initial = (user.name || user.email || "?").trim()[0]?.toUpperCase() || "?";

  return (
    <div ref={ref} style={{ position: "relative" }}>
      <button
        onClick={() => setOpen((o) => !o)}
        style={{
          display: "flex", alignItems: "center", gap: 8, background: "var(--bg-elevated)", color: "var(--text)",
          border: "1px solid var(--border-soft)", borderRadius: 999, padding: "4px 12px 4px 4px",
        }}
      >
        {user.picture ? (
          <img src={user.picture} alt="" width={26} height={26} style={{ borderRadius: "50%" }} referrerPolicy="no-referrer" />
        ) : (
          <div
            style={{
              width: 26, height: 26, borderRadius: "50%", background: "var(--accent-gradient)",
              display: "flex", alignItems: "center", justifyContent: "center", fontSize: 12, fontWeight: 700, color: "#fff",
            }}
          >
            {initial}
          </div>
        )}
        <span className="hide-mobile" style={{ fontSize: 13, fontWeight: 600, maxWidth: 120, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {user.name || user.email}
        </span>
      </button>

      {open && (
        <div
          style={{
            position: "absolute", right: 0, top: "calc(100% + 8px)", minWidth: 200,
            background: "var(--bg-card)", border: "1px solid var(--border-soft)", borderRadius: 12,
            boxShadow: "0 12px 32px rgba(0,0,0,0.35)", padding: 6, zIndex: 20,
          }}
        >
          <div style={{ padding: "8px 10px", fontSize: 12, color: "var(--text-faint)", borderBottom: "1px solid var(--border-soft)", marginBottom: 4 }}>
            {user.email}
          </div>
          <button
            onClick={() => {
              setOpen(false);
              onOpenReferral();
            }}
            style={menuItemStyle}
          >
            Refer a friend
          </button>
          <button
            onClick={() => {
              setOpen(false);
              onOpenAccount();
            }}
            style={menuItemStyle}
          >
            Account &amp; privacy
          </button>
          <button
            onClick={async () => {
              setOpen(false);
              await api.logout().catch(() => {});
              onLoggedOut();
            }}
            style={{ ...menuItemStyle, color: "var(--danger)" }}
          >
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}

const menuItemStyle = {
  display: "block", width: "100%", textAlign: "left", padding: "8px 10px", borderRadius: 8,
  background: "transparent", border: "none", fontSize: 13.5, fontWeight: 600, color: "var(--text)",
};
