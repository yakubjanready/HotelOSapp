"use client";

import { createContext, useContext, useEffect, useState, ReactNode } from "react";
import { GATEWAY } from "./config";

export type User = {
  id: string;
  email: string;
  full_name: string;
  role: string;
  role_label: string;
  permissions: string[];
};

type AuthState = {
  user: User | null;
  token: string | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  can: (code: string) => boolean;
};

const AuthContext = createContext<AuthState | null>(null);
const STORAGE_KEY = "hotelos.auth";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        setUser(parsed.user);
        setToken(parsed.token);
      }
    } catch {
      /* ignore corrupt storage */
    }
    setReady(true);
  }, []);

  async function login(email: string, password: string) {
    const res = await fetch(`${GATEWAY}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || "Login failed");
    }
    setUser(data.user);
    setToken(data.access_token);
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({ user: data.user, token: data.access_token })
    );
  }

  function logout() {
    setUser(null);
    setToken(null);
    localStorage.removeItem(STORAGE_KEY);
  }

  function can(code: string) {
    if (!user) return false;
    return user.permissions.includes("*:*") || user.permissions.includes(code);
  }

  return (
    <AuthContext.Provider value={{ user, token, ready, login, logout, can }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
