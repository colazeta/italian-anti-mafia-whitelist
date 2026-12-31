"""Compose reviewed series in national order, keeping protected output private."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import traceback
from typing import NamedTuple


class Supplements(NamedTuple):
    records: list
    cagliari: list


def _verified(label, replay, store, filename):
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            rows, summary = replay(store)
    except Exception as exc:
        lines = [frame.lineno for frame in traceback.extract_tb(exc.__traceback__)
                 if frame.filename == filename]
        detail = f", lines {lines}" if filename else ""
        raise SystemExit(f"{label} verification failed ({type(exc).__name__}{detail})") from None
    print(label + " verified", json.dumps(summary, sort_keys=True))
    return rows


def collect(store, *, cagliari_pair, taranto_pair, lucca_pair, source_file):
    # Keep imports lazy: some adapters load optional dependencies.
    from white_list_archive.semantic import venezia_replay, potenza_replay
    import salerno_fiscal
    import reggio_emilia_fiscal
    import reggio_calabria_fiscal
    import savona_fiscal
    import brindisi_fiscal

    def external(label, module):
        return _verified(label, module.replay, store, module.__file__)

    rows = []
    rows.extend(external("Venezia", venezia_replay))
    rows.extend(external("Potenza", potenza_replay))
    rows.extend(external("Salerno", salerno_fiscal))
    rows.extend(external("Reggio Emilia", reggio_emilia_fiscal))
    cagliari = _verified("Cagliari", cagliari_pair, store, source_file)
    rows.extend(cagliari)
    rows.extend(external("Reggio Calabria", reggio_calabria_fiscal))
    rows.extend(_verified("Taranto", taranto_pair, store, source_file))
    rows.extend(external("Savona", savona_fiscal))
    rows.extend(_verified("Lucca", lucca_pair, store, None))
    rows.extend(external("Brindisi", brindisi_fiscal))
    return Supplements(rows, cagliari)
