# Budget personale

Web app per il budget personale: movimenti di tutti i conti, budget mensile, dove risparmiare, piano di cassa a 6 mesi e calcolo dell'auto.

- **Web app**: https://leonardocolpo01-hue.github.io/budget-personale/ (accesso con Google, dati su Firebase Firestore)
- **Sincronizzazione**: `sync/budget-sync-2.0.py` scarica BPER (Enable Banking) e Trade Republic (pytr) e scrive su Firestore.

Questo repository contiene solo codice. Movimenti, saldi, chiavi e `config.json` non vanno mai caricati qui (vedi `.gitignore`).

## Primo avvio
1. Apri la web app e accedi con Google.
2. Scheda **Importa** → carica `budget-dati-iniziali-1.0.json` (il file è sul tuo PC, non qui).

## Script di sincronizzazione
1. `pip install requests pyjwt cryptography firebase-admin` (e `pipx install pytr` per Trade Republic).
2. Firebase console → Impostazioni progetto → Account di servizio → **Genera nuova chiave privata**. Salva il file sul PC, per esempio `C:/budget-sync/chiave-firebase.json`. Non condividerlo con nessuno.
3. Copia `sync/config-esempio.json` in `config.json`. Inserisci l'`uid` che trovi nella scheda Conti della web app e i dati di Enable Banking.
4. `python budget-sync-2.0.py collega-bper`, poi `python budget-sync-2.0.py sync` quando vuoi aggiornare.

Le note di ogni versione sono in [NOTE-RILASCIO.md](NOTE-RILASCIO.md).
