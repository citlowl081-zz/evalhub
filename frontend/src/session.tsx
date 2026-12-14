import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { setUnauthorizedHandler } from "./api/client";

const STORAGE_KEY = "evalhub.session.v2";

export type WorkbenchSession = {
  username: string;
  token: string;
  projectId?: string;
  projectName?: string;
  category?: string;
};

type SessionContextValue = {
  session: WorkbenchSession | null;
  enter: (session: WorkbenchSession) => void;
  openProject: (project: { projectId: string; projectName: string; category: string }) => void;
  leaveProject: () => void;
  leave: () => void;
};

const SessionContext = createContext<SessionContextValue | null>(null);

function readSession(): WorkbenchSession | null {
  const raw = sessionStorage.getItem(STORAGE_KEY);
  if (!raw) {
    return null;
  }
  try {
    const parsed = JSON.parse(raw) as WorkbenchSession;
    if (!parsed.username || !parsed.token) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

function writeSession(session: WorkbenchSession | null): void {
  if (session) {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    return;
  }
  sessionStorage.removeItem(STORAGE_KEY);
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [session, setSession] = useState<WorkbenchSession | null>(() => readSession());

  const value = useMemo<SessionContextValue>(
    () => ({
      session,
      enter: (next) => {
        writeSession(next);
        queryClient.clear();
        setSession(next);
      },
      openProject: (project) => {
        setSession((current) => {
          if (!current) {
            return current;
          }
          const next = { ...current, ...project };
          writeSession(next);
          queryClient.clear();
          return next;
        });
      },
      leaveProject: () => {
        setSession((current) => {
          if (!current) {
            return current;
          }
          const next = {
            username: current.username,
            token: current.token,
          };
          writeSession(next);
          queryClient.clear();
          return next;
        });
      },
      leave: () => {
        writeSession(null);
        queryClient.clear();
        setSession(null);
      },
    }),
    [queryClient, session],
  );

  useEffect(() => {
    setUnauthorizedHandler(() => {
      writeSession(null);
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
