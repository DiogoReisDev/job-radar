import { useEffect, useState } from "react";
import { api } from "./api/client";
import type { Status } from "./api/types";
import { ApplicationsPage } from "./pages/ApplicationsPage";
import { AssistedPage } from "./pages/AssistedPage";
import { CaptureWindow } from "./pages/CaptureWindow";
import { openCapture } from "./openCapture";
import { CompaniesPage } from "./pages/CompaniesPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { ProfilePage } from "./pages/ProfilePage";
import { ResumesPage } from "./pages/ResumesPage";
import { SearchPage } from "./pages/SearchPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SourcesPage } from "./pages/SourcesPage";
import { confirmLeave } from "./unsaved";

type Page = "search" | "applications" | "assisted" | "profile" | "resumes" | "settings" | "sources" | "companies"
  | "notifications";

const NAV: { id: Page; label: string }[] = [
  { id: "search", label: "Busca" },
  { id: "applications", label: "Candidaturas" },
  { id: "assisted", label: "Outras plataformas" },
  { id: "profile", label: "Perfil" },
  { id: "resumes", label: "Currículos" },
  { id: "settings", label: "Preferências" },
  { id: "sources", label: "Fontes" },
  { id: "companies", label: "Empresas" },
];

export function App() {
  if (new URLSearchParams(window.location.search).get("view") === "capture") return <CaptureWindow />;
  return <MainApp />;
}

function MainApp() {
  const [page, setPage] = useState<Page>("search");
  const [status, setStatus] = useState<Status | null>(null);
  const [fatal, setFatal] = useState<string | null>(null);

  useEffect(() => {
    api.status()
      .then((s) => {
        setStatus(s);
        void api.uiReady();
      })
      .catch((e) => setFatal((e as Error).message));
  }, []);

  // Sininho: contador de avisos não lidos (atualiza a cada 30 s e ao trocar de tela).
  const [unread, setUnread] = useState(0);
  const refreshUnread = () => { api.notifications().then((r) => setUnread(r.unread)).catch(() => {}); };
  useEffect(() => {
    refreshUnread();
    const t = window.setInterval(refreshUnread, 30_000);
    return () => window.clearInterval(t);
  }, []);
  useEffect(refreshUnread, [page]);

  const go = (p: Page) => { if (p !== page && confirmLeave()) setPage(p); };

  if (fatal) {
    return <main className="fatal"><h1>Job Radar</h1><p className="error" role="alert">{fatal}</p></main>;
  }

  return (
    <div className="shell">
      <nav className="sidebar" aria-label="Seções">
        <div className="brand">
          Job Radar
          <button type="button" className={page === "notifications" ? "bell active" : "bell"}
            aria-label={unread ? `Avisos: ${unread} não lido${unread > 1 ? "s" : ""}` : "Avisos"}
            title="Avisos de vagas nas empresas que você segue" onClick={() => go("notifications")}>
            <span aria-hidden="true">🔔</span>
            {unread > 0 && <span className="bell-count">{unread > 99 ? "99+" : unread}</span>}
          </button>
        </div>
        {NAV.map((n) => (
          <button key={n.id} type="button" className={n.id === page ? "nav-item active" : "nav-item"}
            aria-current={n.id === page ? "page" : undefined} onClick={() => go(n.id)}>
            {n.label}
          </button>
        ))}
        <button type="button" className="nav-item capture-nav" onClick={() => void openCapture()}
          title="Abre uma janela pequena: copie a vaga que está vendo (Ctrl+A, Ctrl+C) e veja a nota na hora">
          ⧉ Modo captura
        </button>
        <div className="sidebar-foot muted">{status ? `v${status.version}` : "…"}</div>
      </nav>
      <main className="content">
        {page === "search" && <SearchPage go={go} />}
        {page === "applications" && <ApplicationsPage />}
        {page === "assisted" && <AssistedPage />}
        {page === "profile" && <ProfilePage />}
        {page === "resumes" && <ResumesPage />}
        {page === "settings" && <SettingsPage />}
        {page === "sources" && <SourcesPage />}
        {page === "companies" && <CompaniesPage />}
        {page === "notifications" && <NotificationsPage goSearch={() => go("search")} onChanged={refreshUnread} />}
      </main>
    </div>
  );
}
