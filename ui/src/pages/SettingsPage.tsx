import { api } from "../api/client";
import type { AppSettings } from "../api/types";
import { NumberField } from "../components/fields";
import { SaveBar } from "../components/SaveBar";
import { useEditable } from "../components/useEditable";
import { PageState } from "./ProfilePage";

export function SettingsPage() {
  const ed = useEditable<AppSettings>(api.getSettings, api.putSettings);
  const s = ed.draft;
  if (!s) return <PageState error={ed.error} />;
  const set = (patch: Partial<AppSettings>) => ed.setDraft({ ...s, ...patch });
  const num = (v: number | null) => v ?? 0;

  return (
    <div className="page">
      <h1>Preferências</h1>
      <p className="muted">
        Ajustes de como o app escolhe, ordena e confere as vagas. Os valores padrão já funcionam bem; mude só se
        quiser outro comportamento. Nada vale antes de clicar em <strong>Salvar</strong>, e as notas são
        recalculadas sozinhas depois.
      </p>

      <section className="card">
        <h2>Resultados</h2>
        <p className="muted small">Quais vagas entram na lista principal da Busca e em que ordem.</p>
        <div className="grid">
          <NumberField label="Vagas por plataforma na lista principal" value={s.per_platform_limit} min={1} max={50}
            onChange={(v) => set({ per_platform_limit: num(v) })}
            help={"Quantas vagas de cada fonte (Greenhouse, CIEE, Himalayas…) aparecem no máximo na lista principal. " +
              "As que passam do limite vão para a fila secundária, sem sumir. Se só houver 4 boas, aparecem 4 — " +
              "a lista nunca é completada com vagas ruins. Aumentar = lista maior; diminuir = só as melhores de cada site."} />
          <NumberField label="Compatibilidade mínima (0–100)" value={s.min_fit_score} min={0} max={100}
            onChange={(v) => set({ min_fit_score: num(v) })}
            help={"Nota mínima para a vaga entrar na lista principal. Abaixo disso ela vai para a fila secundária " +
              "(continua visível lá). Aumentar (ex.: 70) = só vagas muito parecidas com o seu perfil; " +
              "diminuir = mais vagas, porém menos certeiras."} />
          <NumberField label="Faixa excelente a partir de" value={s.fit_bands.excellent} min={0} max={100}
            onChange={(v) => set({ fit_bands: { ...s.fit_bands, excellent: num(v) } })}
            help="Só muda o rótulo mostrado ao lado da nota (Excelente). Não tira nem põe vaga na lista." />
          <NumberField label="Faixa boa a partir de" value={s.fit_bands.good} min={0} max={100}
            onChange={(v) => set({ fit_bands: { ...s.fit_bands, good: num(v) } })}
            help="Nota a partir da qual a vaga é rotulada como Boa. Só o rótulo." />
          <NumberField label="Faixa intermediária a partir de" value={s.fit_bands.intermediate} min={0} max={100}
            onChange={(v) => set({ fit_bands: { ...s.fit_bands, intermediate: num(v) } })}
            help="Nota a partir da qual a vaga é rotulada como Intermediária; abaixo dela, Baixa. Só o rótulo." />
          <NumberField label="Peso da compatibilidade na ordenação (0–1)" value={s.rank_weight_fit} min={0} max={1}
            step={0.05} onChange={(v) => set({ rank_weight_fit: num(v) })}
            help={`Como a lista é ordenada: compatibilidade × ${s.rank_weight_fit.toFixed(2)} + confiabilidade do ` +
              `anúncio × ${(1 - s.rank_weight_fit).toFixed(2)}. Mais perto de 1 = vagas mais parecidas com você no ` +
              "topo; mais perto de 0 = anúncios mais confiáveis (empresa identificada, link oficial, data recente) no topo."} />
        </div>
      </section>

      <section className="card">
        <h2>Busca automática e avisos</h2>
        <p className="muted small">
          Com o app aberto, ele refaz a busca sozinho de tempos em tempos. Se aparecer vaga compatível numa empresa
          que você segue (tela Empresas), o sininho avisa. Só começa depois da sua primeira busca manual e nunca
          por cima de uma busca pausada. Com o app fechado, nada roda.
        </p>
        <div className="grid">
          <NumberField label="Buscar sozinho a cada (horas)" value={s.auto_search_hours} min={0} max={168}
            onChange={(v) => set({ auto_search_hours: num(v) })}
            help={"Conta a partir do início da última busca. Padrão: 12 h. 0 = desligada (você busca só quando " +
              "clicar). Menos horas = avisos mais rápidos, porém mais acessos aos sites."} />
        </div>
      </section>

      <section className="card">
        <h2>Revalidação das vagas (horas)</h2>
        <p className="muted small">
          O app confere se cada vaga da lista principal ainda está aberta. Estes prazos dizem por quanto tempo ele
          confia na última conferência antes de olhar o anúncio de novo. Prazo menor = informação mais fresca, porém
          mais acessos aos sites. O botão "Revalidar agora" da ficha da vaga ignora o prazo.
        </p>
        <div className="grid">
          <NumberField label="Ativa confirmada" value={s.ttl_confirmed_hours} min={1}
            onChange={(v) => set({ ttl_confirmed_hours: num(v) })}
            help="Vaga com prova de que está aberta (ex.: está na lista oficial da empresa). Padrão: 24 h." />
          <NumberField label="Provavelmente ativa" value={s.ttl_probable_hours} min={1}
            onChange={(v) => set({ ttl_probable_hours: num(v) })}
            help="Página da vaga no ar, mas sem prova forte de que aceita candidatos. Padrão: 12 h." />
          <NumberField label="Atividade não confirmada" value={s.ttl_unconfirmed_hours} min={1}
            onChange={(v) => set({ ttl_unconfirmed_hours: num(v) })}
            help="Não deu para saber (site não informa, demorou, etc.). Confere de novo mais cedo. Padrão: 6 h." />
          <NumberField label="Expirada ou link inválido" value={s.ttl_dead_hours} min={1}
            onChange={(v) => set({ ttl_dead_hours: num(v) })}
            help="Vaga encerrada ou link quebrado. Só reconfere depois de bastante tempo, caso reabra. Padrão: 168 h (7 dias)." />
        </div>
      </section>

      <section className="card">
        <h2>Ritmo de acesso às fontes</h2>
        <p className="muted small">
          Quão rápido o app consulta os sites. Os padrões são educados com os sites e evitam bloqueio; aumentar deixa
          a busca mais rápida, mas aumenta o risco de o site recusar os acessos.
        </p>
        <div className="grid">
          <NumberField label="Requisições por segundo por site" value={s.requests_per_second_per_host} min={0.1} max={5}
            step={0.1} onChange={(v) => set({ requests_per_second_per_host: num(v) })}
            help={"Quantos acessos por segundo, no máximo, a um mesmo site. Padrão: 1. Se o site pedir um intervalo " +
              "maior (Crawl-delay), o pedido dele vale."} />
          <NumberField label="Tarefas simultâneas por fonte" value={s.max_concurrency_per_source} min={1} max={8}
            onChange={(v) => set({ max_concurrency_per_source: num(v) })}
            help="Quantas páginas de uma mesma fonte o app busca ao mesmo tempo. Padrão: 2." />
          <NumberField label="Conexões simultâneas no total" value={s.max_connections} min={1} max={32}
            onChange={(v) => set({ max_connections: num(v) })}
            help="Limite geral de acessos ao mesmo tempo, somando todas as fontes. Padrão: 8. Diminua se a internet estiver lenta." />
        </div>
      </section>

      <SaveBar dirty={ed.dirty} saving={ed.saving} savedAt={ed.savedAt} error={ed.error}
        onSave={ed.submit} onDiscard={ed.discard} />
    </div>
  );
}
