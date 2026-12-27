# Note di rilascio

## 2.3 — 27/12/2026

- **Condividi con la chat che cerca l'auto** (scheda Piano, in fondo): crea un riepilogo pronto da incollare con
  - liquidità di oggi per conto, welfare e investimenti a parte;
  - fondo emergenza e quanto resta disponibile oltre il fondo;
  - stipendio, entrate e spese medie degli ultimi 3 mesi, margine mensile;
  - entrate e uscite già previste (rate, tasse, tredicesima);
  - liquidità prevista a fine mese per i prossimi 6 mesi;
  - ipotesi auto: anticipo massimo senza toccare il fondo, rata e interessi (oppure l'anticipo possibile mese per mese se non hai scelto il mese).
- Pulsanti **Copia riepilogo** e **Condividi…** (sul telefono apre il menu di condivisione, per esempio verso l'app Claude).
- Campo **Note** per aggiungere contratto, altri finanziamenti o preferenze: viene salvato.
- Il riepilogo non contiene IBAN né altri dati dei conti.
- **Script `budget-sync-2.2.py`**:
  - se BPER risponde "limite di letture superato" (errore 429, PSD2 permette circa 4 letture al giorno), lo script non si ferma più: salta BPER e sincronizza comunque Trade Republic;
  - BPER viene letta al massimo ogni 6 ore (si cambia con `"ore_tra_letture"` nella sezione `enable_banking` di `config.json`); `sync --forza` legge subito.

## 2.2 — 27/12/2026

- **Versione per telefono**:
  - Movimenti: ogni movimento è una scheda con descrizione e importo in alto, data e conto sotto, e la categoria da cambiare con un tocco. Niente più tabella da scorrere di lato.
  - Budget e Conti: ogni riga diventa una scheda con le etichette dei valori.
  - Piano: ogni voce occupa una riga (mese, importo, elimina) con la descrizione sotto.
  - Filtri su due colonne, intestazione più compatta, schede di navigazione scorrevoli con quella attiva sempre visibile.
  - La legenda della ciambella va sotto il grafico.
- Corretto: il modulo "Aggiungi movimento" restava visibile anche quando doveva essere nascosto.

## 2.1 — 26/12/2026

- **Temi**: nuovo menu "Tema" in alto. Sette temi (Chiaro, Scuro, Oceano, Bosco, Tramonto, Notte viola, Grafite) più "Automatico", che segue il tema chiaro/scuro del sistema. La scelta viene salvata nel database, quindi la ritrovi anche sul telefono.
- **Grafici nuovi** (Chart.js):
  - Panoramica: ciambella "Dove vanno i soldi questo mese", barre impilate per categoria degli ultimi 6 mesi con la linea delle entrate, andamento settimanale della liquidità in banca.
  - Piano: saldo previsto a fine mese con la linea del fondo emergenza.
  - Passando sopra un grafico vedi gli importi; ogni categoria ha lo stesso colore in tutti i grafici.
- Corretto il contrasto delle schede e dei pulsanti in alto con i temi a intestazione scura.
- **Script `budget-sync-2.1.py`**:
  - nuovo comando `prova-firebase`: controlla che la chiave e l'ID utente funzionino e dice quanti movimenti trova;
  - i percorsi in `config.json` (chiave Firebase, chiave Enable Banking, cartella pytr) possono essere semplici nomi di file nella cartella dello script.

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
