import type { ReactNode } from "react";

export function Notice({ kind, children }: { kind: "error" | "info" | "success"; children: ReactNode }) {
  return <div className={`notice notice-${kind}`}>{children}</div>;
}
