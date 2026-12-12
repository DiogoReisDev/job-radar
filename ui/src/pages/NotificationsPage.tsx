import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { NotificationItem } from "../api/types";
import { formatDateTime } from "../labels";

/**
 * Avisos (sininho): vagas compatíveis que apareceram nas empresas seguidas (tela Empresas → "Seguir").
 * Os avisos nascem no fim de cada busca (manual ou automática); cada vaga só avisa uma vez.
 */
export function NotificationsPage({ goSearch, onChanged }: { goSearch: () => void; onChanged: () => void }) {
  const [items, setItems] = useState<NotificationItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () => api.notifications().then((r) => setItems(r.items)).catch((e) => setError((e as Error).message));
  useEffect(() => { void load(); }, []);

  const act = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
      await load();
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const unread = items?.filter((n) => !n.read_at).length ?? 0;
  const anyRead = items?.some((n) => n.read_at) ?? false;

  return (
    <div className="page">
      <h1>Avisos</h1>
      <p className="muted">
        Quando uma busca encontra vaga <strong>compatível com o seu perfil</strong> (nota acima da mínima, aberta e
        ainda não tratada) numa empresa que você <strong>segue</strong> na tela Empresas, aparece um aviso aqui e no
        sininho. Cada vaga avisa uma vez só. Para receber avisos sem precisar buscar, ligue a busca automática em
        Preferências (funciona com o app aberto).
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row">
        <button type="button" disabled={unread === 0} onClick={() => void act(() => api.markNotificationsRead(null))}>
          Marcar todos como lidos
        </button>
        <button type="button" className="ghost" disabled={!anyRead}
          onClick={() => void act(() => api.clearReadNotifications())}>Apagar os lidos</button>
      </div>
      {items === null && !error && <p className="muted">Carregando…</p>}
      {items?.length === 0 && (
        <p className="muted">Nenhum aviso ainda. Siga empresas na tela Empresas e faça uma busca.</p>
      )}
      <ul className="plain stack">
        {items?.map((n) => (
          <li key={n.id} className={n.read_at ? "card notif read" : "card notif"}>
            <div className="list-head">
              <strong>{n.title}</strong>
              <span className="muted small">{formatDateTime(n.created_at)}</span>
            </div>
            <p className="small">{n.body}</p>
            <div className="row">
              <button type="button" className="primary" onClick={() => {
                if (!n.read_at) void api.markNotificationsRead([n.id]).then(onChanged);
                goSearch();
              }}>Ver na Busca</button>
              {!n.read_at && (
                <button type="button" className="ghost" onClick={() => void act(() => api.markNotificationsRead([n.id]))}>
                  Marcar como lido
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
