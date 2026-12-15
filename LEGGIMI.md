# Rassegna di redazione PopVault

La pagina raccoglie ogni ora le notizie di 38 siti esteri (cinema, serie TV, fumetti, anime, videogiochi, tecnologia, giochi da tavolo), mette insieme gli articoli che parlano della stessa notizia e mette in alto quelle riprese da più fonti.

Per ogni notizia la pagina mostra:
- le fonti che ne parlano;
- le immagini;
- il tasto **Leggi in italiano**, che apre l'articolo tradotto da Google;
- il tasto **La prendo io**, che segnala agli altri della redazione chi la sta scrivendo.

Tutto gira gratis su GitHub e Firebase. Non consuma i tuoi messaggi con Claude e non serve tenere acceso il PC.

---

## Cosa ti serve

- un account **GitHub** gratuito (github.com);
- un account **Google**, per Firebase (serve solo per "La prendo io");
- circa 20 minuti, una volta sola.

---

## 1. Metti i file su GitHub

1. Entra su github.com e premi **New repository** (il + in alto a destra).
2. Come nome scrivi `rassegna-popvault` e scegli **Public**: GitHub Pages è gratis solo per i repository pubblici. Premi **Create repository**.
3. Nella pagina che si apre premi **uploading an existing file**.
4. Trascina dentro **tutto il contenuto** della cartella `rassegna-popvault` (non la cartella stessa): `build.py`, `fonti.json`, `requirements.txt`, `modello.html` e la cartella `.github`.
   - Su Windows la cartella `.github` può risultare nascosta: in Esplora file vai su **Visualizza → Mostra → Elementi nascosti**.
   - Se `.github` non si carica, premi **Add file → Create new file** e come nome scrivi `.github/workflows/rassegna.yml` (con le barre). Poi incolla il contenuto del file `rassegna.yml` e salva.
5. Premi **Commit changes**.

## 2. Accendi la pagina

1. Nel repository vai su **Settings → Pages**.
2. Alla voce **Source** scegli **GitHub Actions**.

## 3. Scegli la password di redazione

1. Vai su **Settings → Secrets and variables → Actions** e premi **New repository secret**.
2. Nome: `RASSEGNA_PASSWORD`. Valore: la password che darai ai colleghi. Salva.

La password non viene mai scritta nei file. Per cambiarla, modifica questo secret: al giro successivo tutti dovranno inserire quella nuova.

## 4. Il database per "La prendo io" (Firebase)

1. Vai su console.firebase.google.com ed entra con il tuo account Google.
2. Premi **Crea un progetto**, chiamalo `rassegna-popvault` e disattiva Google Analytics: non serve.
3. Nel menu a sinistra apri **Build → Realtime Database** e premi **Crea database**.
4. Come posizione scegli **Belgio (europe-west1)**, poi **Avvia in modalità bloccata**.
5. Apri la scheda **Regole**, cancella quello che c'è e incolla il contenuto del file `firebase-regole.json`. Premi **Pubblica**.
6. Torna alla scheda **Dati** e copia l'indirizzo in alto. È fatto così: `https://rassegna-popvault-default-rtdb.europe-west1.firebasedatabase.app`
7. Su GitHub crea un secondo secret, come al punto 3: nome `FIREBASE_URL`, valore l'indirizzo appena copiato.

Il piano gratuito di Firebase (Spark) basta e avanza: i segni occupano pochi KB e quelli più vecchi di tre giorni si cancellano da soli.

## 5. Primo giro

1. Nel repository apri la scheda **Actions**. Se te lo chiede, premi il tasto verde per attivare i workflow.
2. A sinistra scegli **Rassegna**, poi **Run workflow → Run workflow**.
3. Dopo un paio di minuti la pagina è online su:
   `https://TUO-NOME-UTENTE.github.io/rassegna-popvault/`

Da qui in poi si aggiorna da sola ogni ora, dalle 8 alle 22. Se la pagina resta aperta, quando arriva un aggiornamento compare in alto l'avviso **Ci sono notizie nuove**.

---

## Come si usa

- Ognuno al primo accesso scrive il proprio nome e la password. Il dispositivo se li ricorda.
- **La prendo io**: gli altri vedono "Renato la sta scrivendo". Se dopo 6 ore la notizia non è segnata come fatta, torna libera.
- **Fatta**: la notizia viene barrata per tutti.
- **Lascia** e **Annulla** tolgono il segno.
- Per cambiare nome o uscire, tocca "Sei …" in alto a destra.
- La pagina si ricorda l'ultima sezione aperta. Roberto può tenere fissa Videogiochi, tu Film o Serie TV.

## Aggiungere o togliere siti

Apri `fonti.json` su GitHub, premi la matita e modifica l'elenco. Ogni fonte ha:
- `nome`;
- `url`, l'indirizzo del feed RSS;
- `sezione`, quella in cui finisce di solito;
- `mista: true` se il sito tratta più argomenti. In quel caso la sezione viene decisa articolo per articolo, guardando l'indirizzo e le categorie.

Puoi aggiungere anche siti italiani, se hanno un feed RSS. Le sezioni possibili sono `film`, `serie-tv`, `fumetti`, `anime-manga`, `videogiochi`, `tecnologia` e `giochi-da-tavolo`.

IGN e Anime News Network non ci sono, perché bloccano le letture automatiche dei loro feed.

## Da sapere

- **Il blocco della password è leggero.** Tiene fuori chi capita sulla pagina per caso, ma i titoli sono comunque dentro il codice della pagina. Sono notizie pubbliche, quindi va bene. Non metterci mai niente di riservato.
- **Pausa dopo 60 giorni.** Se nel repository non cambia nulla per 60 giorni, GitHub sospende gli aggiornamenti automatici e ti manda una email. Basta aprire **Actions → Rassegna** e premere **Enable workflow**.
- **Nessun articolo copiato.** La pagina mostra titoli, sommari e immagini dei feed con il link all'articolo originale.
- **Per aggiornarla subito:** **Actions → Rassegna → Run workflow**.
