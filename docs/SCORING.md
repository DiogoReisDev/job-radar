# Job Radar — Compatibilidade e confiabilidade

> Status: **implementado na Etapa 4** (`intel/fit.py`, `intel/classify.py`, `intel/reliability.py`, `intel/ranking.py`). Pesos dos 8 componentes estão no código (`fit.WEIGHTS`); limite por plataforma, mínimo, faixas e peso da ordenação ficam em Preferências. Medido contra `engine/tests/data/vagas_rotuladas.json` (26 vagas fictícias rotuladas à mão — 16 da Etapa 4 + 7 da calibragem com vagas reais da Etapa 6 + 3 no formato das vitrines de estágio; todas acertam).

São **duas notas independentes**, sempre mostradas separadas e com motivos:
- **Compatibilidade (0–100):** quanto a vaga combina com o perfil.
- **Confiabilidade (0–100):** quanto se pode confiar que o anúncio é real, atual e leva à candidatura certa.

## 1. Compatibilidade

### Passo 0 — Bloqueios (vão para a fila secundária com motivo, não somem)
- Local presencial/híbrido fora das regiões configuradas (Barueri, Osasco, São Paulo) quando a ampliação de região estiver desligada.
- Remota que exige residência fora do Brasil.
- Senioridade Sênior/Especialista/Liderança: **sempre** (desde 07/12/2026 — "2 anos em gestão de pessoas" não torna uma vaga de gerente júnior).
- Senioridade Pleno **e** experiência pedida acima do limite (ou não informada).
- Palavra-chave negativa no título.

### Passo 1 — Atividade principal (o que a pessoa vai fazer)
Classificador por regras: lê **título** (peso alto) e **responsabilidades** (peso médio); "requisitos/diferenciais" contam pouco aqui. Gera uma distribuição entre categorias: `backend`, `software_geral`, `fullstack`, `qa`, `rpa_automacao`, `frontend`, `dados`, **`infra`**, **`suporte`**, **`devops_sre`**, `outros`.
- Se `infra + suporte + devops_sre` > 50% das responsabilidades ⇒ penalidade forte, mesmo citando Python. Docker/Linux/cloud/CI/CD **só em requisitos** não contam como infra.
- Frontend especializado (design forte, UI avançada) só pontua bem se for **estágio**.

### Passo 2 — Componentes (pesos padrão, somam 100)
| Componente | Peso | Como mede |
|---|---|---|
| Área/atividade | 25 | categoria principal × áreas prioritárias do perfil |
| Tecnologias obrigatórias | 20 | % dos requisitos obrigatórios que constam no perfil (só o que está cadastrado; nada é presumido) |
| Senioridade e experiência | 15 | estágio/trainee/júnior = cheio; "até 2 anos" = avalia contra a experiência real cadastrada; acima = proporcional |
| Local e modalidade | 15 | cidade preferida / remoto Brasil / híbrido em região compatível |
| Diferenciais | 8 | % dos diferenciais atendidos |
| Formação | 7 | curso/semestre exigido × cadastrado |
| Idioma | 5 | nível pedido × declarado |
| Contrato e salário | 5 | tipo desejado; salário ≥ mínimo (se informado) |

Palavras-chave extras (campo `positive_keywords`) e negativas do perfil somam/subtraem até ±5, com teto.
- As **extras** também entram na busca (ver `connectors/queries.py`) e são comparadas com sinônimos (`intel/keywords.py`: JS = JavaScript, Node = Node.js…).
- Uma palavra-chave extra **não conta como tecnologia que a pessoa sabe**: o componente "Tecnologias" usa só o currículo, com o nível declarado.

**Decisões do autor (07/12/2026):**
- Contratos aceitos: estágio, CLT e trainee. PJ e temporário ficam de fora por enquanto ("quero me enquadrar no mercado primeiro").
- Estágio: buscar e pontuar normalmente, sem penalizar quando o curso ainda não começou. A ficha da vaga pode lembrar isso como observação, sem tirar pontos.

### Ajustes feitos na implementação (Etapa 4)
- **Bloqueios a mais:** contrato PJ/temporário quando não marcado no perfil (decisão do autor de não aceitar PJ agora); vaga remota com "remoto" desligado; cidade conhecida fora da lista mesmo sem modalidade informada.
- **Tetos de nota** (ficam abaixo do mínimo padrão 55, então a vaga cai na fila secundária com motivo): trabalho principal de infra/suporte/DevOps que o perfil evita → 40; frontend fora de estágio → 50; vaga que não parece de tecnologia → 30. Sem teto, essas vagas chegavam à lista só pelos itens neutros (local, contrato, formação…).
- **Penalidade** de 15 quando > 50% do trabalho (título + responsabilidades) é infra/suporte/DevOps.
- **Tecnologias:** nível básico vale 0,85; intermediário/avançado 1,0. Sem tecnologias reconhecíveis na vaga, o componente fica em 60%.
- **Itens sem informação** ficam neutros: diferenciais ausentes = cheio; local não informado = 60%; contrato não informado = 70%.
- **Estágio sem matrícula ativa:** nenhum ponto perdido; aparece como "ponto de atenção".
- Os motivos gravados não citam dados pessoais (nome, contato, instituição): `opportunities` não é cifrada.

### Calibragem com vagas reais (Etapa 6, 07/12/2026)
Na primeira busca real (825 vagas de Greenhouse/Lever/Ashby), a lista principal tinha vagas fora de tecnologia com nota 90–96 ("Client Services", "Liderança Comercial", "Supervisor de Atendimento", "Analista de Marketing | CRM", "Estágio em Conteúdo") e cargos de liderança sem nível reconhecido. Ajustes:
- **Título manda na área:** título sem nenhum termo técnico e com termo de outra área (`classify.NON_TECH_TITLE`: comercial, vendas, marketing, atendimento, RH, jurídico, financeiro, CRM, conteúdo, crédito…) ⇒ "Outra área" (teto 30). Título sem termo técnico e sem termo de outra área ⇒ precisa de pelo menos 2 termos técnicos diferentes nas responsabilidades; senão "Outra área". Citar "testes" ou "dados" numa vaga comercial não a torna de tecnologia.
- **Termos de IA** contam como "dados" (AI engineer, ML engineer, engenheiro de IA).
- **Senioridade no título:** além de sênior/lead/gerente…, agora leader, liderança, supervisor(a), diretor(a), director, chief, VP, expert e master (exceto "Master Data", que é área). Sênior/Liderança bloqueia sempre (ver Passo 0).
- **Nível não informado** vale 70% do componente Senioridade (antes 100%), com a nota "Nível não informado na vaga." — vaga sem nível ainda pode ir à lista principal, mas abaixo de uma júnior equivalente.
- **Recalcular:** `fit.RULES_VERSION` entra na assinatura do contexto; ao mudar as regras, as notas gravadas são recalculadas na próxima leitura, inclusive senioridade e contrato (relidos do título e da descrição).

### Calibragem com as vitrines de estágio (Etapa 6, item 5, 07/12/2026) — `RULES_VERSION = 4`
CIEE e Nube descrevem a vaga só por uma lista curta de atividades ("Auxiliar no desenvolvimento de aplicações", "Realizar diagnósticos de problemas de hardware/software"). Na busca real, "desenvolvimento de aplicações" caía em "Outra área" (30) e duas vagas de suporte técnico iam para a lista principal com 92 ("QA" por "aplicar testes em programas"; "RPA" por "automação de processos" ao lado de "instalação e suporte para links de internet"). Ajustes em `classify.CATEGORY_TERMS`:
- desenvolvimento: "desenvolvimento de aplicações", "desenvolver aplicações"; backend: "desenvolvimento de banco(s) de dados"; dados: "modelo/modelagem de dados";
- suporte: hardware, instalação, configuração de softwares, diagnóstico(s) de problemas, equipamentos de informática, montagem de equipamentos; infraestrutura: sistemas operacionais, links de internet, conectividade, equipamentos de rede.
- Testado e **descartado**: "programação" (pegava monitor de "aulas de programação" para crianças) e "banco de dados" sozinho (pegava instalação de "aplicativos de banco de dados").
Resultado na mesma busca real: a lista principal ficou com 4 vagas reais de desenvolvimento; as de suporte, monitoria e instalação ficaram na fila secundária com o motivo.

### Passo 3 — Faixas (editáveis)
85–100 excelente · 70–84 boa · 55–69 intermediária · < 55 baixa (fila secundária).

### Transparência
Cada vaga guarda em `fit_details`: componentes com nota, requisitos atendidos, não atendidos, pontos de atenção, motivo da recomendação e motivo de cada perda de ponto. A UI mostra isso numa seção "Por que essa nota?".

## 2. Confiabilidade

| Sinal | Pontos |
|---|---|
| Fonte: ATS com API / site oficial da empresa | +40 |
| Fonte: plataforma onde a própria empresa publica (Gupy, Vagas.com…) | +30 |
| Fonte: board especializado | +25 |
| Fonte: agregador / comunidade | +15 |
| Estado `ativa_confirmada` | +35 |
| Estado `provavelmente_ativa` | +20 |
| Estado `nao_confirmada` | +5 |
| Data de publicação ≤ 15 dias | +15 · ≤ 30 dias +8 · sem data 0 · > 60 dias −10 |
| Encontrada também em fonte oficial | +10 |
| Link oficial de candidatura identificado | +5 |
| Empresa não identificada / descrição genérica demais | −15 |

Resultado limitado a 0–100. `expirada` e `link_invalido` **não entram na lista de oportunidades ativas**, independentemente da nota.

## 2.1 Qual currículo enviar (v0.4.0)
`intel/resume_pick.py`, calculado na leitura (nunca gravado). **Não altera a nota**, que continua vindo do currículo principal. Só compara currículos com arquivo anexado.

- **65% área:** foco do currículo × atividade da vaga. Igual = 1; software × "Desenvolvimento de software" = 0,85; full stack × back/front = 0,75; outras áreas de software = 0,55; RPA × Dados = 0,5; demais = 0,35; vaga fora das áreas (suporte, infra, outra) = 0,3. Conta 70% a área principal e 30% a distribuição completa. Currículo com 2 focos vale 0,95 e com 3 ou mais 0,88: o específico vence o genérico.
- **35% tecnologias:** obrigatórias (peso 1) e diferenciais (0,4). Usada em experiência ou projeto = 1; só listada = 0,6.
- **Idioma:** currículo em idioma diferente do anúncio vale metade.
- **Empate** (diferença ≤ 0,04): fica o principal, e a tela diz quais serviriam quase igual.
- Foco vazio = deduzido pelo nome da versão ou, sem isso, pelo texto.

## 3. Ordenação e limite por plataforma
1. Remove expiradas/inválidas e as descartadas pelo usuário.
2. Ordena por `compatibilidade × 0,7 + confiabilidade × 0,3` (pesos editáveis), desempate pela data mais recente.
3. Lista principal: até **N = 10 por plataforma** (editável), somente com compatibilidade ≥ mínimo (padrão 55). Vaga em várias fontes conta na plataforma do **melhor link** e mostra "também em: …" (D7).
4. O resto vai para a **fila secundária**, consultável.

## Perfil em branco (regras v5, 12/12/2026)
O perfil novo começa vazio. Seção vazia = **sem preferência ainda**: cidades vazias não bloqueiam vagas presenciais; contratos vazios não bloqueiam PJ/temporário e o item Contrato fica neutro (0,7); senioridades vazias não tiram pontos; modalidades vazias aceitam todas; áreas vazias dão 0,7 no item Área para atividades de tecnologia (infra/suporte seguem a lista de evitar; "outros" continua 0) e não aplicam o teto de frontend. As notas dizem o que preencher ("Você ainda não escolheu cidades no Perfil"). Com a seção preenchida, as regras são as de antes.
