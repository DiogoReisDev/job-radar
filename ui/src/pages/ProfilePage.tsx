import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Location, Profile, SearchTermsOut } from "../api/types";
import { Checkbox, CheckboxGroup, NumberField, TagInput, TextField } from "../components/fields";
import { ListEditor } from "../components/ListEditor";
import { SaveBar } from "../components/SaveBar";
import { useEditable } from "../components/useEditable";
import { AVOID, CATEGORY, CONTRACT, MODALITY, SENIORITY } from "../labels";
import { SetupChecklist, setupSteps } from "../onboarding";

function Req({ done }: { done: boolean }) {
  return done ? <span className="req-badge ok">✓ preenchido</span> : <span className="req-badge">Necessário para a busca</span>;
}

export function ProfilePage() {
  const ed = useEditable<Profile>(
    async () => (await api.getProfile()).profile,
    async (p) => { await api.putProfile(p); return p; },
  );
  const p = ed.draft;
  const [resumeTechs, setResumeTechs] = useState<string[] | null>(null);
  const [preview, setPreview] = useState<SearchTermsOut | null>(null);
  const [suggested, setSuggested] = useState<string[]>([]);

  useEffect(() => {
    api.listResumes()
      .then((rs) => setResumeTechs((rs.find((r) => r.is_primary)?.data.technologies ?? []).map((t) => t.name)))
      .catch(() => setResumeTechs([]));
    api.profileSuggestions().then((r) => setSuggested(r.search_terms)).catch(() => setSuggested([]));
  }, []);

  useEffect(() => {
    if (!p) return;
    const id = setTimeout(() => { api.previewSearchTerms(p).then(setPreview).catch(() => setPreview(null)); }, 400);
    return () => clearTimeout(id);
  }, [p]);

  if (!p) return <PageState error={ed.error} />;
  const set = (patch: Partial<Profile>) => ed.setDraft({ ...p, ...patch });
  const setPersonal = (k: keyof Profile["personal"], v: string) => set({ personal: { ...p.personal, [k]: v } });
  const steps = setupSteps(p, (resumeTechs?.length ?? 0) > 0);
  const done = (k: string) => steps.find((x) => x.key === k)?.done ?? false;
  const missingSuggestions = suggested.filter((t) => !p.search_terms.some((x) => x.toLowerCase() === t.toLowerCase()));

  return (
    <div className="page">
      <h1>Perfil</h1>
      <p className="muted">
        As seções <strong>Onde e como trabalhar</strong>, <strong>Contrato, senioridade e salário</strong>,{" "}
        <strong>Áreas</strong> e <strong>Busca</strong> decidem quais vagas o app procura e a nota de compatibilidade
        (junto com a tela Currículos). Tudo fica só neste computador, cifrado com a proteção do Windows, e nunca é
        enviado para serviços externos.
      </p>
      <SetupChecklist steps={steps} title="Comece por aqui" />

      <section className="card">
        <h2>Dados pessoais</h2>
        <p className="muted small">
          Só para seu registro (ter à mão na hora de se candidatar). Não entram na busca nem na nota. Todos opcionais.
        </p>
        <div className="grid">
          <TextField label="Nome completo" value={p.personal.full_name} onChange={(v) => setPersonal("full_name", v)} />
          <TextField label="E-mail" type="email" value={p.personal.email} onChange={(v) => setPersonal("email", v)} />
          <TextField label="Telefone" value={p.personal.phone} onChange={(v) => setPersonal("phone", v)} />
          <TextField label="Cidade onde mora" value={p.personal.city} onChange={(v) => setPersonal("city", v)} />
          <TextField label="LinkedIn" value={p.personal.linkedin_url} onChange={(v) => setPersonal("linkedin_url", v)} />
          <TextField label="GitHub" value={p.personal.github_url} onChange={(v) => setPersonal("github_url", v)} />
          <TextField label="Portfólio" value={p.personal.portfolio_url} onChange={(v) => setPersonal("portfolio_url", v)} />
          <TextField label="Título profissional" value={p.headline} onChange={(v) => set({ headline: v })}
            placeholder="Ex.: Desenvolvedor Backend Júnior" help="O mesmo do seu LinkedIn, se tiver." />
        </div>
      </section>

      <section className="card">
        <h2>Onde e como trabalhar <Req done={done("where")} /></h2>
        <p className="muted small">
          Vagas presenciais ou híbridas fora das cidades escolhidas ficam de fora. Deixe sem cidades se só quer remoto.
        </p>
        <ListEditor<Location>
          label="Cidades para vagas presenciais e híbridas (ex.: São Paulo / SP)"
          items={p.locations}
          onChange={(locations) => set({ locations })}
          create={() => ({ city: "", state: "SP" })}
          title={(l) => l.city || "Nova cidade"}
          addLabel="Adicionar cidade"
          compact
          render={(l, up) => (
            <>
              <TextField label="Cidade" value={l.city} onChange={(city) => up({ city })} />
              <TextField label="UF" value={l.state} onChange={(state) => up({ state: state.toUpperCase().slice(0, 2) })} />
            </>
          )}
        />
        <Checkbox label="Aceitar vagas remotas para quem mora no Brasil" checked={p.accept_remote_brazil}
          onChange={(v) => set({ accept_remote_brazil: v })} />
        <Checkbox label="Considerar vagas presenciais fora das cidades acima" checked={p.allow_region_expansion}
          onChange={(v) => set({ allow_region_expansion: v })} />
        <CheckboxGroup label="Modalidades" options={MODALITY} value={p.modalities} onChange={(v) => set({ modalities: v })}
          help="Vaga de uma modalidade não marcada perde pontos. Sem nenhuma marcada, todas valem igual." />
      </section>

      <section className="card">
        <h2>Contrato, senioridade e salário <Req done={done("contract")} /></h2>
        <p className="muted small">
          Marque o que você aceita. PJ ou temporário não marcados tiram a vaga da lista principal; Pleno e Sênior
          sempre ficam de fora (o app é para estágio, trainee e júnior).
        </p>
        <CheckboxGroup label="Tipos de contrato" options={CONTRACT} value={p.contract_types}
          onChange={(v) => set({ contract_types: v })} help="Ex.: estudante costuma marcar Estágio; recém-formado, CLT e Trainee." />
        <CheckboxGroup label="Senioridades" options={SENIORITY} value={p.seniorities}
          onChange={(v) => set({ seniorities: v })}
          help={"\"Sem senioridade\" = vagas que não dizem o nível (muitas são júnior). Também define as buscas: " +
            "palavras-chave viram \"Estágio X\" e \"X Júnior\" conforme o que estiver marcado."} />
        <div className="grid">
          <NumberField label="Aceitar vagas que pedem até (anos de experiência)" value={p.max_years_required} min={0}
            max={10} onChange={(v) => set({ max_years_required: v ?? 0 })}
            help="Vagas que pedem um pouco mais não são excluídas: perdem pontos proporcionalmente." />
          <NumberField label="Salário mínimo desejado (R$/mês)" value={p.min_salary} min={0} step={100} allowEmpty
            onChange={(v) => set({ min_salary: v })} help="Deixe vazio para não considerar." />
        </div>
      </section>

      <section className="card">
        <h2>Áreas <Req done={done("areas")} /></h2>
        <p className="muted small">A área é o que mais pesa na nota (25 de 100 pontos).</p>
        <CheckboxGroup label="Áreas prioritárias" options={CATEGORY} value={p.priority_categories}
          onChange={(v) => set({ priority_categories: v })}
          help="Vaga cuja atividade principal está numa área marcada ganha a nota cheia neste item." />
        <CheckboxGroup label="Evitar quando for o trabalho principal" options={AVOID} value={p.avoid_categories}
          onChange={(v) => set({ avoid_categories: v })}
          help="Uma vaga não perde pontos só por citar Docker, Linux ou cloud como conhecimento complementar." />
      </section>

      <section className="card">
        <h2>Busca <Req done={done("terms")} /></h2>
        <TagInput label="Cargos pesquisados" value={p.search_terms} onChange={(v) => set({ search_terms: v })}
          help={"Digite um cargo e tecle Enter (ex.: \"Estágio Backend\", \"QA Júnior\"). Cada termo vira uma " +
            "consulta nas fontes automáticas e um link de busca nas assistidas."} />
        {missingSuggestions.length > 0 && (
          <div className="field">
            <span className="label">Sugestões (tecnologia, estágio e júnior)</span>
            <p className="muted small">{missingSuggestions.join(" · ")}</p>
            <div className="row">
              <button type="button" onClick={() => set({ search_terms: [...p.search_terms, ...missingSuggestions] })}>
                Adicionar todas as sugestões
              </button>
              <small className="help">Depois tire as que não servem (clique no × de cada uma) e salve.</small>
            </div>
          </div>
        )}
        <TagInput label="Palavras-chave extras" value={p.positive_keywords}
          onChange={(v) => set({ positive_keywords: v })}
          help={"Cada uma entra na busca (vira \"Estágio X\" e \"X Júnior\", conforme as senioridades) e soma pontos " +
            "quando aparece na vaga. Sinônimos comuns são reconhecidos: JS = JavaScript, TS = TypeScript, " +
            "Node = Node.js. Não contam como conhecimento seu — para isso, cadastre a tecnologia no currículo."} />
        <div className="field">
          <span className="label">Já considerado do currículo principal</span>
          {resumeTechs === null ? <p className="muted">Carregando…</p>
            : resumeTechs.length === 0 ? <p className="muted">Nenhuma tecnologia no currículo principal.</p>
            : <p className="muted">{resumeTechs.join(" · ")}</p>}
          <small className="help">
            Entram na compatibilidade automaticamente, com o nível que você declarou na tela Currículos.
          </small>
        </div>
        <TagInput label="Palavras-chave negativas" value={p.negative_keywords}
          onChange={(v) => set({ negative_keywords: v })} help="No título, mandam a vaga para a fila secundária." />
        {preview && (
          <details className="field">
            <summary>Termos que a busca vai usar ({preview.terms.length}
              {preview.from_keywords.length > 0 && `, ${preview.from_keywords.length} vindos das palavras-chave`})</summary>
            <p className="muted">{preview.terms.join(" · ")}</p>
            <small className="help">Prévia com o que está na tela; só vale depois de salvar.</small>
          </details>
        )}
      </section>

      <SaveBar dirty={ed.dirty} saving={ed.saving} savedAt={ed.savedAt} error={ed.error}
        onSave={ed.submit} onDiscard={ed.discard} />
    </div>
  );
}

export function PageState({ error }: { error: string | null }) {
  return <div className="page">{error ? <p className="error" role="alert">{error}</p> : <p className="muted">Carregando…</p>}</div>;
}
