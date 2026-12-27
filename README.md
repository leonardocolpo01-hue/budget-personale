# Budget personale

Web app per il budget personale: movimenti di tutti i conti, budget mensile, dove risparmiare, piano di cassa a 6 mesi e calcolo dell'auto.

- **Web app**: https://leonardocolpo01-hue.github.io/budget-personale/ (accesso con Google, dati su Firebase Firestore)
- **Sincronizzazione**: `sync/budget-sync-2.2.py` scarica BPER (Enable Banking) e Trade Republic (pytr) e scrive su Firestore.

Questo repository contiene solo codice. Movimenti, saldi, chiavi e `config.json` non vanno mai caricati qui (vedi `.gitignore`).

## Primo avvio
1. Apri la web app e accedi con Google.
2. Scheda **Importa** → carica `budget-dati-iniziali-1.0.json` (il file è sul tuo PC, non qui).

## Script di sincronizzazione
1. Crea sul PC una cartella, per esempio `C:\budget-sync`, e mettici `budget-sync-2.2.py` e `config.json` (copia di `sync/config-esempio.json`).
2. Metti nella stessa cartella la chiave dell'account di servizio Firebase, rinominata `chiave-firebase.json`. Non condividerla con nessuno.
3. In `config.json` sostituisci `INCOLLA-QUI-L-ID-UTENTE-DALLA-SCHEDA-CONTI` con l'ID utente che la web app mostra in fondo alla scheda Conti.
4. `pip install requests pyjwt cryptography firebase-admin`, poi `python budget-sync-2.2.py prova-firebase`.
5. Per BPER: compila `app_id` di Enable Banking, metti la chiave `.pem` nella cartella come `chiave-enable-banking.pem`, poi `python budget-sync-2.2.py collega-bper`.
6. Per Trade Republic: `pipx install pytr` e `pytr login`. Poi `python budget-sync-2.2.py sync` quando vuoi aggiornare.

I percorsi in `config.json` possono essere solo nomi di file: lo script li cerca nella sua cartella.

Le note di ogni versione sono in [NOTE-RILASCIO.md](NOTE-RILASCIO.md).
