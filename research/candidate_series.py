"""Recheck aggregate packets on GitHub and compare attempts without pooling them."""
import argparse
import csv
import json
from pathlib import Path
import subprocess

if __package__:
    from . import candidate_balance as balance
else:
    import candidate_balance as balance

META = ("run", "attempt", "revision", "event", "transform_succeeded", "aggregate_sha256")
COLUMNS = META + balance.FIELDS + ("verified_rows", "reused_rows", "new_attachments")


def compare(paths, read=balance.fetch):
    attempts = {}
    for path in paths:
        raw = path.read_bytes()
        header = json.loads(raw, object_pairs_hook=balance._unique)
        key = balance.number(header["run"]), balance.number(header["attempt"])
        if key in attempts:
            raise ValueError("Repeated attempt")
        attempts[key] = balance.audit(*key, read=read, aggregates=raw)
    if not attempts:
        raise ValueError("Expected at least one attempt")
    return [attempts[key] for key in sorted(attempts)]


def write(attempts, output):
    rows = [{**{k: row[k] for k in META}, **row["candidates"]} for row in attempts]
    lines = [
        "# Candidati senza associazione",
        "",
        "Ogni riga riguarda un singolo tentativo con quattro partizioni. L’ordine è per "
        "identificativo di esecuzione e tentativo. Le coorti possono sovrapporsi o cambiare. "
        "Non sommare le righe. Le quantità indicano documenti o tentativi di estrazione, "
        "eccetto l’ultima colonna, che conta righe estratte e verificate.",
        "",
        "| Esecuzione / tentativo | Commit | Workflow | Nuovi tentativi | Estrazioni | Nuovi allegati | "
        "Nuove quarantene | Quarantene riusate | Non verificati | Nuove righe |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        run, attempt = row["run"], row["attempt"]
        url = f"https://github.com/{balance.REPO}/actions/runs/{run}/attempts/{attempt}"
        result = "riuscito" if row["transform_succeeded"] else "non riuscito"
        fields = ("new_attempts", "extracted", "new_attachments", "fresh_quarantines",
                  "reused_quarantines", "unverified_attempts", "verified_rows")
        lines.append(f"| [{run} / {attempt}]({url}) | {row['revision'][:10]} | {result} | "
                     + " | ".join(str(row[k]) for k in fields) + " |")
    lines += ["", "Gli aggregati forniti sono stati confrontati con i metadati dei job su GitHub. "
              "Il digest identifica l’input, senza autenticare la trascrizione. Il saldo positivo "
              "della verifica non annulla un errore del workflow e non abilita la pubblicazione.", ""]
    output.mkdir()
    with (output / "tentativi.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    (output / "tentativi.json").write_text(json.dumps(attempts, sort_keys=True, indent=2) + "\n",
                                          encoding="utf-8")
    (output / "tentativi.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory")
    parser.add_argument("packets", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        write(compare(args.packets), args.output)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError):
        parser.exit(1, "Comparison unavailable. Verify inputs, workflow jobs and output path.\n")
