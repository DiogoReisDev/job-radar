import type { Profile } from "./api/types";

/** Passos para o app funcionar bem com um perfil novo (que começa em branco). */
export interface SetupStep {
  key: "where" | "contract" | "areas" | "terms" | "resume";
  label: string;
  hint: string;
  done: boolean;
  page: "profile" | "resumes";
}

export function setupSteps(p: Profile, hasResume: boolean): SetupStep[] {
  return [
    { key: "where", page: "profile", label: "Onde quer trabalhar",
      hint: "Cidades para presencial/híbrido e/ou a modalidade remota.",
      done: p.locations.length > 0 || p.modalities.length > 0 },
    { key: "contract", page: "profile", label: "Contrato e senioridade",
      hint: "Ex.: estágio, CLT; estágio, júnior.",
      done: p.contract_types.length > 0 && p.seniorities.length > 0 },
    { key: "areas", page: "profile", label: "Áreas prioritárias",
      hint: "As áreas que você quer (backend, QA…). Pesa 25 pontos na nota.",
      done: p.priority_categories.length > 0 },
    { key: "terms", page: "profile", label: "Cargos pesquisados",
      hint: "O que digitar nas buscas. Há sugestões prontas no Perfil.",
      done: p.search_terms.length > 0 || p.positive_keywords.length > 0 },
    { key: "resume", page: "resumes", label: "Currículo principal",
      hint: "Suas tecnologias com nível: sem elas o app não sabe o que você domina.",
      done: hasResume },
  ];
}

export function SetupChecklist({ steps, go, title }: {
  steps: SetupStep[]; go?: (page: "profile" | "resumes") => void; title: string;
}) {
  const left = steps.filter((s) => !s.done).length;
  if (left === 0) return null;
  return (
    <section className="card setup" aria-label={title}>
      <h2>{title}</h2>
      <p className="muted small">
        Faltam {left} de {steps.length}. Sem isso a busca até roda, mas a nota fica genérica e vem vaga que não serve.
      </p>
      <ol className="plain checklist">
        {steps.map((s) => (
          <li key={s.key} className={s.done ? "done" : ""}>
            {s.done ? "✓" : "○"} <strong>{s.label}</strong>
            {!s.done && <span className="muted small"> — {s.hint}</span>}
            {!s.done && go && (
              <> <button type="button" className="link" onClick={() => go(s.page)}>
                {s.page === "resumes" ? "ir para Currículos" : "preencher"}</button></>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
