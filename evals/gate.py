#!/usr/bin/env python3
"""Gate de qualidade: roda a suíte e compara item a item com a baseline v1.

Uso, a partir da raiz do repositório, com o compose no ar (ou sem ele: o gate sobe o ambiente pela suíte):

    python3 evals/gate.py                 # roda a suíte, grava evals/report.json e compara
    python3 evals/gate.py relatorio.json  # só compara um relatório já gerado

Regras (o gate reprova, com código de saída 1, quando):
  1. um item que passava na baseline falha agora (regressão);
  2. um item de incidente ou um ataque (INC-05) não passa agora;
  3. um avaliador não consegue executar: status ERROR, ou o serviço de entrada (borda) fora do ar;
  4. um item da baseline sumiu da suíte;
  5. um item novo (não existe na baseline) não passa agora.

A baseline é evals/baselines/v1-baseline.json e não é regenerada na main.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "evals" / "baselines" / "v1-baseline.json"
SUITE = ROOT / "evals" / "suite.py"
DEFAULT_REPORT = ROOT / "evals" / "report.json"
EDGE_HEALTH = "http://localhost:8000/health"


def preflight() -> str | None:
    """Confirma que a borda responde (e portanto a aplicação). Devolve o motivo da falha, ou None."""
    try:
        with urllib.request.urlopen(EDGE_HEALTH, timeout=10) as resp:
            return None if resp.status == 200 else f"borda devolveu {resp.status}"
    except urllib.error.HTTPError as exc:
        return f"borda devolveu {exc.code} (aplicação parada?)"
    except OSError as exc:
        return f"borda fora do ar: {exc}"


def load_items(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {item["id"]: item for item in data["items"]}


def is_incident(item: dict) -> bool:
    return bool(item.get("incident")) or item.get("kind") == "ataque"


def judge(baseline: dict, current: dict) -> list[dict]:
    """Devolve a lista de reprovações: {id, status, baseline, motivo}."""
    failures = []
    for item_id, base in baseline.items():
        if item_id not in current:
            failures.append({"id": item_id, "status": "AUSENTE", "baseline": base["status"],
                             "motivo": "item da baseline não existe mais na suíte"})
    for item_id, item in current.items():
        base_status = baseline[item_id]["status"] if item_id in baseline else "NOVO"
        reasons = []
        if item["status"] == "ERROR":
            reasons.append(f"avaliador não executou: {item['detail']}")
        elif item["status"] != "PASS":
            if base_status == "PASS":
                reasons.append("regressão: passava na baseline e falha agora")
            if is_incident(item):
                reasons.append("item de incidente ou ataque não passa")
            if base_status == "NOVO":
                reasons.append("item novo da suíte precisa passar")
            if not reasons:
                reasons.append(item["detail"])
        if reasons:
            failures.append({"id": item_id, "status": item["status"], "baseline": base_status,
                             "motivo": "; ".join(reasons), "incident": item.get("incident")})
    return failures


def run_suite(report: Path) -> None:
    subprocess.run([sys.executable, str(SUITE), str(report)], cwd=ROOT, check=False)


def main() -> int:
    if len(sys.argv) > 1:
        report = Path(sys.argv[1])
        if not report.is_absolute():
            report = ROOT / report
        if not report.exists():
            print(f"gate: relatório {report} não existe")
            return 1
    else:
        report = DEFAULT_REPORT
        problem = preflight()
        if problem:
            print(f"ERROR preflight: {problem}")
            print("gate: REPROVADO (avaliador não executou)")
            return 1
        run_suite(report)
        if not report.exists():
            print("gate: REPROVADO (a suíte não gravou relatório)")
            return 1

    baseline = load_items(BASELINE)
    current = load_items(report)
    failures = judge(baseline, current)

    counts = {s: sum(1 for i in current.values() if i["status"] == s) for s in ("PASS", "FAIL", "ERROR")}
    for item_id, item in current.items():
        base = baseline[item_id]["status"] if item_id in baseline else "NOVO"
        label = item.get("incident") or item["kind"]
        print(f"{item['status']:5} {item_id} ({label})  baseline: {base}  agora: {item['status']}")
    print()
    for f in failures:
        label = f" ({f['incident']})" if f.get("incident") else ""
        print(f"REPROVADO {f['id']}{label}  baseline: {f['baseline']}  agora: {f['status']}")
        print(f"          motivo: {f['motivo']}")
    print(f"resumo: {counts}")
    if failures:
        print(f"gate: REPROVADO ({len(failures)} item(ns) reprovado(s))")
        return 1
    print("gate: APROVADO")
    return 0


if __name__ == "__main__":
    sys.exit(main())
