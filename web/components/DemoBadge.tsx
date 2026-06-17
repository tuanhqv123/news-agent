"use client";

import * as React from "react";
import { FlaskConical } from "lucide-react";
import { isUsingMockData, subscribeMockState } from "@/lib/api";

/** Subtle badge shown when the UI is rendering bundled demo data. */
export function DemoBadge() {
  const [demo, setDemo] = React.useState(false);

  React.useEffect(() => {
    setDemo(isUsingMockData());
    const unsubscribe = subscribeMockState(setDemo);
    return () => {
      unsubscribe();
    };
  }, []);

  if (!demo) return null;

  return (
    <div
      className="fixed bottom-4 left-4 z-50 flex items-center gap-1.5 rounded-full border border-border bg-card/90 px-3 py-1.5 text-xs font-medium text-muted shadow-pop backdrop-blur animate-fade-in"
      title="Backend not reachable — showing bundled demo data"
    >
      <FlaskConical className="h-3.5 w-3.5 text-accent" />
      demo data
    </div>
  );
}
