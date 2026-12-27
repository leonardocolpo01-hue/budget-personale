#!/usr/bin/env python3
"""
budget-sync 2.2 — scarica i movimenti di BPER (Enable Banking, API ufficiale PSD2)
e di Trade Republic (pytr, API non ufficiale) e li scrive direttamente nel tuo database Firebase (Firestore), dove li legge
la web app "Budget personale". Può anche scrivere un file JSON di copia.

Uso:
  python budget-sync-2.2.py collega-bper   # una volta, e poi ogni volta che il consenso scade
  python budget-sync-2.2.py sync           # scarica e scrive su Firebase (e nel JSON, se impostato)
  python budget-sync-2.2.py stato          # mostra configurazione e scadenza del consenso
  python budget-sync-2.2.py prova-firebase # controlla che chiave e ID utente funzionino

Requisiti: Python 3.9+, pip install requests pyjwt cryptography firebase-admin
           per Trade Republic anche: pipx install pytr  (poi, una volta: pytr login)

Lo script non chiede né salva password o PIN: BPER lo autorizzi dall'app della banca,
Trade Republic lo autorizzi tu con "pytr login" (pytr tiene le sue credenziali in ~/.pytr).
"""
import csv
import datetime as dt
import glob
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

VERSION = "2.2"
HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config.json"
STATE = HERE / ".budget-sync-stato.json"   # session_id di Enable Banking e ultima sincronizzazione
API = "https://api.enablebanking.com"


# ---------------------------------------------------------------- utilità
def here_path(v):
    p = Path(v).expanduser()
    return p if p.is_absolute() else HERE / p


def die(msg):
    print("ERRORE: " + msg)
    sys.exit(1)


def load_json(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def save_json(p, data):
    tmp = Path(str(p) + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def cfg():
    if not CONFIG.exists():
        die(f"manca {CONFIG.name}: copia config-esempio.json in config.json e compilalo.")
    return load_json(CONFIG, {})


def tx_id(account, date, amount, desc):
    raw = f"{account}|{date}|{amount:.2f}|{' '.join(desc.lower().split())}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def num(s):
    """'1.234,56' / '1234.56' / '-4,80 €' -> float"""
    s = str(s).strip().replace("€", "").replace("\u00a0", "").replace(" ", "")
    if not s:
        return None
    if "," in s and (s.rfind(",") > s.rfind(".")):
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def iso_date(s):
    s = str(s).strip()[:10]
    for f in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(s, f).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


# ---------------------------------------------------------------- Enable Banking (BPER)
def eb_headers(c):
    import jwt  # PyJWT
    eb = c["enable_banking"]
    key = here_path(eb["private_key_path"]).read_text()
    now = int(time.time())
    token = jwt.encode({"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": now, "exp": now + 3600},
                       key, algorithm="RS256", headers={"kid": eb["app_id"]})
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


class EBError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status


def eb_req(c, method, path, soft=False, **kw):
    import requests
    r = requests.request(method, API + path, headers=eb_headers(c), timeout=60, **kw)
    if r.status_code == 429 or (soft and r.status_code >= 400):
        raise EBError(r.status_code, r.text[:300])
    if r.status_code >= 400:
        die(f"Enable Banking {method} {path}: {r.status_code} {r.text[:300]}")
    return r.json()


def cmd_collega_bper():
    c = cfg()
    eb = c["enable_banking"]
    days = int(eb.get("consenso_giorni", 180))
    valid = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=days)).isoformat()
    body = {"access": {"valid_until": valid},
            "aspsp": {"name": eb.get("banca", "BPER Banca"), "country": eb.get("paese", "IT")},
            "state": str(uuid.uuid4()), "redirect_url": eb["redirect_url"], "psu_type": "personal"}
    url = eb_req(c, "POST", "/auth", json=body)["url"]
    print("\n1) Apri questo link e autorizza l'accesso con l'app BPER:\n\n   " + url)
    print("\n2) Alla fine il browser va su una pagina il cui indirizzo contiene  ?code=...")
    print("   Copia l'indirizzo intero (o solo il codice) e incollalo qui sotto.\n")
    got = input("Indirizzo o codice: ").strip()
    if "code=" in got:
        from urllib.parse import urlparse, parse_qs
        got = parse_qs(urlparse(got).query).get("code", [""])[0]
    if not got:
        die("nessun codice.")
    s = eb_req(c, "POST", "/sessions", json={"code": got})
    st = load_json(STATE, {})
    st["bper"] = {"session_id": s["session_id"], "accounts": [a["uid"] for a in s.get("accounts", [])],
                  "valid_until": s.get("access", {}).get("valid_until", valid)}
    save_json(STATE, st)
    print(f"\nFatto: {len(st['bper']['accounts'])} conti collegati, consenso valido fino al {st['bper']['valid_until'][:10]}.")


def eb_balance(c, uid):
    bl = eb_req(c, "GET", f"/accounts/{uid}/balances").get("balances", [])
    pref = ["ITAV", "XPCD", "CLAV", "ITBD", "CLBD"]   # disponibile prima del contabile
    bl.sort(key=lambda b: pref.index(b.get("balance_type")) if b.get("balance_type") in pref else 99)
    if not bl:
        return None
    b = bl[0]
    return float(b["balance_amount"]["amount"]), b.get("balance_type")


def fetch_bper(c, since):
    st = load_json(STATE, {}).get("bper")
    if not st:
        print("BPER: non collegato (esegui: collega-bper). Salto.")
        return [], []
    if st.get("valid_until", "")[:10] < dt.date.today().isoformat():
        print("BPER: consenso scaduto, esegui di nuovo collega-bper. Salto.")
        return [], []
    ore = float(c["enable_banking"].get("ore_tra_letture", 6))
    last = load_json(STATE, {}).get("bper_ultima_lettura", "")
    if "--forza" not in sys.argv and last:
        passate = (dt.datetime.now() - dt.datetime.fromisoformat(last)).total_seconds() / 3600
        if passate < ore:
            print(f"BPER: letta {passate:.1f} ore fa. La banca permette poche letture al giorno, "
                  f"riprovo dopo {ore:g} ore (usa --forza per leggere subito). Salto.")
            return [], []
    name = c["enable_banking"].get("nome_conto", "BPER")
    txs, accs = [], []
    try:
        txs, accs = _fetch_bper_accounts(c, st, since, name)
    except EBError as e:
        if e.status == 429:
            print("BPER: la banca ha raggiunto il limite di letture di oggi (PSD2: circa 4 al giorno "
                  "senza di te presente). Riprova domani: Trade Republic e il resto vanno avanti lo stesso.")
            return [], []
        print(f"BPER: errore {e.status}, salto per questa volta. {e}")
        return [], []
    s2 = load_json(STATE, {})
    s2["bper_ultima_lettura"] = dt.datetime.now().isoformat(timespec="seconds")
    save_json(STATE, s2)
    txs = [t for t in txs if t]
    print(f"BPER: {len(txs)} movimenti dal {since}.")
    return txs, accs


def _fetch_bper_accounts(c, st, since, name):
    txs, accs = [], []
    for uid in st["accounts"]:
        key = None
        while True:
            params = {"date_from": since}
            if key:
                params["continuation_key"] = key
            r = eb_req(c, "GET", f"/accounts/{uid}/transactions", params=params)
            for t in r.get("transactions", []):
                txs.append(eb_to_tx(t, name))
            key = r.get("continuation_key")
            if not key:
                break
        b = eb_balance(c, uid)
        if b:
            accs.append({"name": name, "balance": round(b[0], 2), "date": dt.date.today().isoformat(),
                         "kind": "banca", "balance_type": b[1]})
    return txs, accs


def eb_to_tx(t, account):
    amt = t.get("transaction_amount") or {}
    v = num(amt.get("amount"))
    if v is None:
        return None
    if t.get("credit_debit_indicator") == "DBIT":
        v = -abs(v)
    elif t.get("credit_debit_indicator") == "CRDT":
        v = abs(v)
    d = iso_date(t.get("booking_date") or t.get("transaction_date") or t.get("value_date") or "")
    if not d:
        return None
    other = (t.get("creditor") or {}).get("name") if v < 0 else (t.get("debtor") or {}).get("name")
    info = t.get("remittance_information") or []
    desc = " ".join(x for x in ([other] if other else []) + list(info) if x).strip() or "Movimento BPER"
    ref = t.get("entry_reference") or t.get("transaction_id")
    pending = t.get("status") == "PDNG"
    return {"id": ("bper-" + str(ref)) if ref and not pending else tx_id(account, d, v, desc),
            "date": d, "account": account, "description": " ".join(desc.split())[:160], "amount": round(v, 2),
            "note": "Da contabilizzare" if pending else "", "source": "enable-banking-pending" if pending else "enable-banking"}


# ---------------------------------------------------------------- Trade Republic (pytr)
def fetch_tr(c, since):
    p = c.get("pytr", {})
    if not p.get("attivo", True):
        return [], []
    name = p.get("nome_conto", "Trade Republic")
    out = here_path(p.get("cartella", "pytr-dati"))
    out.mkdir(parents=True, exist_ok=True)
    cmd = [x.replace("{cartella}", str(out)) for x in p.get("comando", ["pytr", "dl_docs", "{cartella}"])]
    print("Trade Republic: eseguo " + " ".join(cmd) + "  (può chiederti il codice inviato sul telefono)")
    try:
        subprocess.run(cmd, check=True)
    except FileNotFoundError:
        print("Trade Republic: pytr non trovato (pipx install pytr). Salto.")
        return [], []
    except subprocess.CalledProcessError as e:
        print(f"Trade Republic: pytr ha dato errore ({e.returncode}). Prova 'pytr login' e riesegui. Salto.")
        return [], []
    files = sorted(glob.glob(str(out / "**" / "account_transactions*.csv"), recursive=True), key=os.path.getmtime)
    if not files:
        print("Trade Republic: nessun account_transactions.csv trovato. Salto.")
        return [], []
    txs = [t for t in parse_tr_csv(Path(files[-1]), name) if t["date"] >= since]
    print(f"Trade Republic: {len(txs)} movimenti dal {since} ({Path(files[-1]).name}).")
    return txs, []


def parse_tr_csv(path, account):
    text = path.read_text(encoding="utf-8-sig")
    first = text.splitlines()[0] if text else ""
    sep = max([";", ",", "\t"], key=first.count)
    rows = list(csv.reader(text.splitlines(), delimiter=sep))
    if not rows:
        return []
    h = [x.strip().lower() for x in rows[0]]

    def col(*names):
        for i, x in enumerate(h):
            if any(x.startswith(n) for n in names):
                return i
        return None
    iD, iT, iV = col("date", "datum", "data"), col("type", "typ", "tipo"), col("value", "wert", "valore", "amount", "importo")
    iN, iI = col("note", "notiz", "nota", "description"), col("isin")
    if iD is None or iV is None:
        die(f"formato di {path.name} non riconosciuto: colonne {h}")
    res = []
    for r in rows[1:]:
        if len(r) <= max(iD, iV):
            continue
        d, v = iso_date(r[iD]), num(r[iV])
        if not d or v is None or v == 0:
            continue
        typ = r[iT].strip() if iT is not None else ""
        note = r[iN].strip() if iN is not None else ""
        isin = r[iI].strip() if iI is not None and iI < len(r) else ""
        desc = " · ".join(x for x in (typ, note, isin) if x) or "Movimento Trade Republic"
        cat = ""
        tl = typ.lower()
        if any(k in tl for k in ("buy", "sell", "kauf", "verkauf", "acquisto", "vendita", "sparplan", "savings")):
            cat = "Investimento"
        elif any(k in tl for k in ("interest", "zinsen", "interessi", "dividend")):
            cat = "Altre entrate"
        res.append({"id": tx_id(account, d, v, desc), "date": d, "account": account, "description": desc[:160],
                    "category": cat, "amount": round(v, 2), "note": "", "source": "pytr"})
    return res


# ---------------------------------------------------------------- Firebase
SPESE_INTERNE = {"Trasferimento interno", "Investimento"}


def rule_cat(rules, text):
    t = text.lower()
    for line in (rules or "").splitlines():
        if "=" not in line:
            continue
        k, c = line.split("=", 1)
        k, c = k.strip().lower(), c.strip()
        if k and k in t:
            return c
    return ""


def first_word(t):
    import re
    w = re.sub(r"[^a-zà-ù ]", " ", (t or "").lower()).split()
    w = [x for x in w if x not in ("sumup", "paypal", "sdd", "commissione", "srl", "spa", "di", "del", "la", "il")]
    return w[0] if w else ""


def days_between(a, b):
    return abs((dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days)


def to_app(t, rules):
    """formato dello script -> formato interno della web app"""
    return {"id": t["id"], "d": t["date"], "a": t["account"], "t": t["description"],
            "c": t.get("category") or rule_cat(rules, t["description"]), "v": t["amount"],
            "n": t.get("note", ""), "src": t.get("source", ""), "ext": 1}


def merge(existing, new):
    """Stessa logica della web app: id uguale = stesso movimento; altrimenti stesso conto,
    stesso importo e date entro 5 giorni (preferendo la stessa prima parola).
    Le notifiche e i movimenti in attesa vengono sostituiti da quelli contabilizzati."""
    by_id = {t["id"]: t for t in existing}
    used, added, replaced = set(), 0, 0
    pairs = []
    for i, n in enumerate(new):
        if n["id"] in by_id:
            continue
        for t in existing:
            if t["a"] != n["a"] or abs(t["v"] - n["v"]) >= 0.005:
                continue
            if t.get("ext") and not str(t.get("src", "")).endswith("pending"):
                continue
            dd = days_between(t["d"], n["d"]) + (0 if first_word(t["t"]) == first_word(n["t"]) else 0.5)
            if dd <= 5.5:
                pairs.append((dd, i, t["id"]))
    pairs.sort()
    match = {}
    for dd, i, tid in pairs:
        if i not in match and tid not in used:
            match[i] = tid
            used.add(tid)
    for i, n in enumerate(new):
        if n["id"] in by_id:
            old = by_id[n["id"]]
            if old.get("m"):           # categoria scelta a mano: la tengo
                n["c"], n["m"] = old["c"], 1
            elif not n["c"]:
                n["c"] = old.get("c", "")
            by_id[n["id"]] = n
            continue
        tid = match.get(i)
        if tid:
            old = by_id[tid]
            if old.get("src") == "notifica" or str(old.get("src", "")).endswith("pending"):
                if old.get("m"):
                    n["c"], n["m"] = old["c"], 1
                del by_id[tid]
                by_id[n["id"]] = n
                replaced += 1
            continue                   # già presente dall'estratto: non lo duplico
        by_id[n["id"]] = n
        added += 1
    return list(by_id.values()), added, replaced


def key_path(fb):
    """Percorso della chiave: assoluto, oppure relativo alla cartella dello script."""
    p = Path(fb.get("chiave_servizio", "chiave-firebase.json")).expanduser()
    return p if p.is_absolute() else HERE / p


def fb_client(fb):
    import firebase_admin
    from firebase_admin import credentials, firestore
    k = key_path(fb)
    if not k.exists():
        die(f"Firebase: non trovo la chiave {k}. Mettila nella cartella dello script o correggi 'chiave_servizio'.")
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(str(k)))
    return firestore.client()


def cmd_prova_firebase():
    c = cfg()
    fb = c.get("firebase") or {}
    if not fb.get("uid") or fb["uid"].startswith("INCOLLA"):
        die("Firebase: incolla in config.json il tuo ID utente (web app, scheda Conti, in fondo).")
    db = fb_client(fb)
    base = db.collection("users").document(fb["uid"])
    s = base.collection("data").document("settings").get()
    mesi = [d.id[2:] for d in base.collection("months").stream()]
    if not s.exists and not mesi:
        print("Firebase: collegamento OK, ma per questo ID non ci sono dati.")
        print("Controlla di aver copiato l'ID giusto e di aver importato i dati nella web app.")
        return
    n = sum(len(d.to_dict().get("tx", [])) for d in base.collection("months").stream())
    print(f"Firebase: collegamento OK. {n} movimenti in {len(mesi)} mesi" + (f" ({min(mesi)} - {max(mesi)})." if mesi else "."))
    print("Conti:", ", ".join(sorted((s.to_dict() or {}).get("acc", {}).keys())) or "nessuno")


def write_firebase(c, txs, accs):
    fb = c.get("firebase") or {}
    if not fb.get("uid"):
        print("Firebase: manca 'uid' in config.json (lo trovi nella web app, scheda Conti). Salto.")
        return
    db = fb_client(fb)
    base = db.collection("users").document(fb["uid"])
    sref = base.collection("data").document("settings")
    snap = sref.get()
    settings = snap.to_dict() if snap.exists else {}
    rules = settings.get("rules", "")
    new = [to_app(t, rules) for t in txs]
    months = sorted({t["d"][:7] for t in new})
    if not months:
        print("Firebase: nessun movimento nuovo da scrivere.")
    else:
        # carico i mesi toccati più quello prima e dopo, per riconoscere i doppioni a cavallo
        def addm(m, k):
            y, mo = map(int, m.split("-"))
            mo += k
            while mo > 12: mo -= 12; y += 1
            while mo < 1: mo += 12; y -= 1
            return f"{y}-{mo:02d}"
        span = sorted({addm(m, k) for m in months for k in (-1, 0, 1)})
        existing = []
        for m in span:
            d = base.collection("months").document("m-" + m).get()
            if d.exists:
                existing += d.to_dict().get("tx", [])
        merged, added, replaced = merge(existing, new)
        for m in span:
            rows = [t for t in merged if t["d"][:7] == m]
            before = [t for t in existing if t["d"][:7] == m]
            if rows != before:
                base.collection("months").document("m-" + m).set({"tx": rows})
        print(f"Firebase: {added} movimenti nuovi, {replaced} notifiche/in attesa sostituite.")
    if accs:
        acc = settings.get("acc", {})
        for a in accs:
            cur = acc.get(a["name"], {"kind": a.get("kind", "banca")})
            cur.update({"base": a["balance"], "date": a["date"]})
            acc[a["name"]] = cur
        sref.set({"acc": acc}, merge=True)
        print("Firebase: saldi aggiornati per " + ", ".join(a["name"] for a in accs) + ".")


# ---------------------------------------------------------------- unione e scrittura
def cmd_sync():
    c = cfg()
    st = load_json(STATE, {})
    giorni = int(c.get("giorni_indietro", 90))
    since = (dt.date.today() - dt.timedelta(days=giorni)).isoformat()
    if st.get("ultima_sync"):   # dopo la prima volta basta ripartire da una settimana prima dell'ultima
        since = max(since, (dt.date.fromisoformat(st["ultima_sync"]) - dt.timedelta(days=7)).isoformat())
    b_tx, b_acc = fetch_bper(c, since)
    t_tx, t_acc = fetch_tr(c, since)
    if c.get("firebase", {}).get("attivo", True):
        write_firebase(c, b_tx + t_tx, b_acc + t_acc)
    if c.get("file_uscita"):
        out = Path(c["file_uscita"]).expanduser()
        old = load_json(out, {"transactions": [], "accounts": []})
        by_id = {t["id"]: t for t in old.get("transactions", []) if not str(t.get("source", "")).endswith("-pending")}
        for t in b_tx + t_tx:
            by_id[t["id"]] = t
        acc = {a["name"]: a for a in old.get("accounts", [])}
        for a in b_acc + t_acc:
            acc[a["name"]] = a
        out.parent.mkdir(parents=True, exist_ok=True)
        save_json(out, {"kind": "sync", "version": VERSION, "generated": dt.datetime.now().isoformat(timespec="seconds"),
                        "accounts": list(acc.values()),
                        "transactions": sorted(by_id.values(), key=lambda t: (t["date"], t["account"]))})
        print(f"Copia JSON: {out}")
    st = load_json(STATE, {})   # ricarico: fetch_bper può aver aggiornato lo stato
    st["ultima_sync"] = dt.date.today().isoformat()
    save_json(STATE, st)
    print("\nFatto. Apri la web app: i movimenti sono già lì.")


def cmd_stato():
    c = cfg()
    st = load_json(STATE, {})
    print(f"budget-sync {VERSION}")
    print("Firebase uid:", c.get("firebase", {}).get("uid") or "non impostato")
    print("Copia JSON:", c.get("file_uscita") or "disattivata")
    b = st.get("bper")
    print("BPER:", f"collegato, consenso fino al {b['valid_until'][:10]}" if b else "non collegato")
    print("Trade Republic (pytr):", "attivo" if c.get("pytr", {}).get("attivo", True) else "disattivato")
    print("Ultima sincronizzazione:", st.get("ultima_sync", "mai"))


if __name__ == "__main__":
    cmds = {"collega-bper": cmd_collega_bper, "sync": cmd_sync, "stato": cmd_stato, "prova-firebase": cmd_prova_firebase}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        print(__doc__)
        sys.exit(0)
    cmds[sys.argv[1]]()
