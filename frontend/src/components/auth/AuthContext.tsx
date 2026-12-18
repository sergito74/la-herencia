"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect } from "react";

import { fetchMe, logout as logoutRequest, type Usuario } from "@/services/authApi";

interface AuthContextValue {
  usuario: Usuario | null | undefined;
  isLoading: boolean;
  logout: () => Promise<void>;
}

const INACTIVIDAD_MS = 30 * 60_000;
const CLAVE_ACTIVIDAD = "laherencia.ultimaActividad";

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const { data: usuario, isLoading } = useQuery({
    queryKey: ["auth", "me"],
    queryFn: fetchMe,
    staleTime: 60_000,
    retry: false,
  });

  async function logout() {
    await logoutRequest();
    queryClient.setQueryData(["auth", "me"], null);
  }

  // 18/12/2026: a los 30 minutos sin actividad (mouse, teclado, toque o scroll) se cierra la sesión y se vuelve al login.
  // La última actividad se comparte entre pestañas, así una pestaña olvidada no cierra la que se está usando.
  const conectado = !!usuario;
  useEffect(() => {
    if (!conectado) return;
    const marcar = () => localStorage.setItem(CLAVE_ACTIVIDAD, String(Date.now()));
    marcar();
    let ultimaMarca = 0;
    const alActuar = () => {
      const ahora = Date.now();
      if (ahora - ultimaMarca > 5_000) {
        ultimaMarca = ahora;
        marcar();
      }
    };
    let cerrando = false;
    const revisar = async () => {
      const ultima = Number(localStorage.getItem(CLAVE_ACTIVIDAD) || Date.now());
      if (cerrando || Date.now() - ultima < INACTIVIDAD_MS) return;
      cerrando = true;
      try {
        await logoutRequest();
      } catch {
        // aunque falle el aviso al servidor, la pantalla se cierra igual
      }
      queryClient.clear();
      window.location.replace("/login");
    };
    const eventos = ["mousemove", "mousedown", "keydown", "touchstart", "wheel", "scroll"];
    eventos.forEach((e) => window.addEventListener(e, alActuar, { passive: true }));
    document.addEventListener("visibilitychange", revisar);
    const intervalo = window.setInterval(revisar, 30_000);
    return () => {
      eventos.forEach((e) => window.removeEventListener(e, alActuar));
      document.removeEventListener("visibilitychange", revisar);
      window.clearInterval(intervalo);
    };
  }, [conectado, queryClient]);

  return (
    <AuthContext.Provider value={{ usuario, isLoading, logout }}>{children}</AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth debe usarse dentro de <AuthProvider>");
  return ctx;
}
