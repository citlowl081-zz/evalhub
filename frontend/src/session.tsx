import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { setUnauthorizedHandler } from "./api/client";

const STORAGE_KEY = "evalhub.project.v1";

export type ProjectSession = {
  projectId: string;
  projectName: string;
  token: string;
};

type SessionContextValue = {
  session: ProjectSession | null;
  enter: (session: ProjectSession) => void;
  leave: () => void;
};

const SessionContext = createContext<SessionContextValue | null>(null);

function readSession(): ProjectSession | null {
  const raw = sessionStorage.getItem(STORAGE_KEY);
  if (!raw) {
    return null;
  }
  try {
    const parsed = JSON.parse(raw) as ProjectSession;
    if (!parsed.projectId || !parsed.token) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [session, setSession] = useState<ProjectSession | null>(() => readSession());

  const value = useMemo<SessionContextValue>(
    () => ({
      session,
      enter: (next) => {
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
        queryClient.clear();
        setSession(next);
      },
      leave: () => {
        sessionStorage.removeItem(STORAGE_KEY);
        queryClient.clear();
        setSession(null);
      },
    }),
    [queryClient, session],
  );

  useEffect(() => {
    setUnauthorizedHandler(() => {
      sessionStorage.removeItem(STORAGE_KEY);
      queryClient.clear();
      setSession(null);
    });
  }, [queryClient]);

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) {
    throw new Error("session provider is missing");
  }
  return value;
}
