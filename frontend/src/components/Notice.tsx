import type { ReactNode } from "react";

// Plain text notices. Colour is never the only signal (spec 8.3 applies app-wide).
export function Problem({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <p role="alert" className="notice notice-blocked">
      <strong>Not done: </strong>
      {children}
    </p>
  );
}

export function Info({ children }: { children: ReactNode }) {
  return <p className="notice notice-info">{children}</p>;
}
