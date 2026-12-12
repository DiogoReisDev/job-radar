// Testes de componentes. Dados FICTÍCIOS (TESTE).
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { CheckboxGroup, TagInput } from "./fields";
import { ListEditor } from "./ListEditor";
import { SaveBar } from "./SaveBar";

afterEach(cleanup);

function TagHarness({ initial = [] as string[] }) {
  const [v, setV] = useState(initial);
  return (
    <>
      <TagInput label="Termos" value={v} onChange={setV} />
      <output data-testid="out">{JSON.stringify(v)}</output>
    </>
  );
}

describe("TagInput", () => {
  it("adiciona com Enter, ignora duplicata e remove", () => {
    render(<TagHarness initial={["Python"]} />);
    const input = screen.getByLabelText("Termos");
    fireEvent.change(input, { target: { value: "FastAPI" } });
    fireEvent.keyDown(input, { key: "Enter" });
    fireEvent.change(input, { target: { value: "python" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(screen.getByTestId("out").textContent).toBe('["Python","FastAPI"]');
    fireEvent.click(screen.getByLabelText("Remover Python"));
    expect(screen.getByTestId("out").textContent).toBe('["FastAPI"]');
  });

  it("colar várias linhas adiciona todas", () => {
    render(<TagHarness />);
    const input = screen.getByLabelText("Termos");
    fireEvent.paste(input, { clipboardData: { getData: () => "QA Júnior\nEstágio RPA, Estágio React" } });
    expect(screen.getByTestId("out").textContent).toBe('["QA Júnior","Estágio RPA","Estágio React"]');
  });
});

describe("CheckboxGroup", () => {
  it("mantém a ordem das opções ao marcar", () => {
    function H() {
      const [v, setV] = useState<("a" | "b" | "c")[]>(["c"]);
      return (
        <>
          <CheckboxGroup label="Grupo" options={{ a: "A", b: "B", c: "C" }} value={v} onChange={setV} />
          <output data-testid="out">{v.join(",")}</output>
        </>
      );
    }
    render(<H />);
    fireEvent.click(screen.getByLabelText("A"));
    expect(screen.getByTestId("out").textContent).toBe("a,c");
    fireEvent.click(screen.getByLabelText("C"));
    expect(screen.getByTestId("out").textContent).toBe("a");
  });
});

describe("ListEditor", () => {
  it("adiciona, edita, move e remove itens", () => {
    function H() {
      const [items, setItems] = useState([{ name: "Primeiro" }]);
      return (
        <>
          <ListEditor label="Itens" items={items} onChange={setItems} create={() => ({ name: "" })}
            title={(i) => i.name || "Novo"}
            render={(i, up) => <input aria-label="nome" value={i.name} onChange={(e) => up({ name: e.target.value })} />} />
          <output data-testid="out">{items.map((i) => i.name).join("|")}</output>
        </>
      );
    }
    render(<H />);
    fireEvent.click(screen.getByText("Adicionar"));
    fireEvent.change(screen.getAllByLabelText("nome")[1], { target: { value: "Segundo" } });
    expect(screen.getByTestId("out").textContent).toBe("Primeiro|Segundo");
    fireEvent.click(screen.getAllByLabelText("Mover para cima")[1]);
    expect(screen.getByTestId("out").textContent).toBe("Segundo|Primeiro");
    fireEvent.click(screen.getAllByText("Remover")[0]);
    expect(screen.getByTestId("out").textContent).toBe("Primeiro");
  });
});

describe("SaveBar", () => {
  it("mostra pendência e desabilita sem alterações", () => {
    const { rerender } = render(
      <SaveBar dirty={false} saving={false} savedAt={null} error={null} onSave={() => {}} onDiscard={() => {}} />,
    );
    expect(screen.getByText("Salvar").closest("button")!.disabled).toBe(true);
    rerender(<SaveBar dirty saving={false} savedAt={null} error="campo: inválido" onSave={() => {}} onDiscard={() => {}} />);
    expect(screen.getByText("Alterações não salvas.")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toBe("campo: inválido");
    expect(screen.getByText("Salvar").closest("button")!.disabled).toBe(false);
  });
});
