import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./estilo.css";
import { App, crearCliente, crearRouter } from "./rutas";

createRoot(document.getElementById("raiz")!).render(<StrictMode><QueryClientProvider client={crearCliente()}><App router={crearRouter()} /></QueryClientProvider></StrictMode>);

if (import.meta.env.PROD && "serviceWorker" in navigator) addEventListener("load", () => void navigator.serviceWorker.register("/sw.js").catch(() => {}));
