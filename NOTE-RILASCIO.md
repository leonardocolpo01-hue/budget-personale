# Note di rilascio

## 2.0 — 26/12/2026
- **Funziona da sola**: la web app gira su GitHub Pages e non richiede più Claude.
- **Database privato su Firebase** (Firestore, regione Milano `europe-west8`). Le regole di sicurezza (`firestore.rules`) permettono di leggere e scrivere solo al tuo account Google.
- **Accesso con Google** e pulsante Esci.
- **Funziona anche offline**: i dati restano nella cache del browser e si sincronizzano quando torna la rete.
- **`budget-sync-2.0.py` scrive direttamente su Firestore**: BPER (Enable Banking) e Trade Republic (pytr) senza importare file. Applica le tue regole di categoria e scarta i doppioni con la stessa logica della web app. Il file JSON di copia diventa facoltativo (`file_uscita`).
- **Scheda Conti**: mostra l'ID utente da mettere in `config.json`.
- **Backup JSON** scaricabile direttamente dal browser.

## 1.0 — 26/12/2026
- Prima versione dentro claude.ai: Panoramica, Movimenti, Budget, Dove risparmiare, Piano, Conti, Importa.
- Importazione di JSON, CSV delle notifiche e CSV generico, con riconoscimento dei doppioni.
- Script `budget-sync-1.0.py` che crea un file JSON da importare.
