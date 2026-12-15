import json
import os
import random
import tkinter as tk
from collections.abc import Callable
from tkinter import filedialog, messagebox

import UI
import utils

# ---------VAR GLOBALI-----------#

domande: list[dict] = []  # tutte le domande del quiz, nell'ordine in cui vengono proposte
indice = -1  # indice della domanda attuale (len(domande) = schermata finale)
punti = 0.0
campo_check_domanda = "isCompleted"
campo_risposte_domanda = "risposte"
campo_ordine_opzioni = "_ordine_opzioni"
campo_esito = "_esito"  # 'corretta', 'parziale', 'errata' (dopo la verifica)
campo_marcata = "_marcata"  # domanda marcata dall'utente
campo_file = "_file"  # nome del file da cui proviene la domanda

elenco_file: list[str] = []  # elenco file con domande scelti
randomizza_domande = True
randomizza_ordine_opzioni = True
mostra_spiegazioni = True
numero_domande: int | None = None  # massimo di domande nel quiz (None = tutte)
PRESET_NUMERO_DOMANDE = [10, 20, 30, 40]

# tipologie di domande accettate
# singola, multiple, aperta, vero_falso
OPZIONI_VERO_FALSO = ["Vero", "Falso"]

# assegnati in main(), prima che venga usato qualsiasi altro widget
root: tk.Tk
scroll: UI.ScrollableFrame  # contenitore scorrevole
app_frame: tk.Frame  # frame dell'app, è scorrevole

pannello: UI.PannelloDomande | None = None  # barra laterale con l'elenco delle domande
pannello_visibile = True
btn_marca: UI.Bottone | None = None  # bottone "marca" della schermata domanda attuale

azioni_tastiera: dict[str, Callable[[], object]] = {}  # tasto -> funzione, aggiornato ad ogni schermata
# ------------------------------#


# ---------------- UTILITA' GRAFICHE ---------------- #


def nuova_schermata(max_larghezza=None):
    """Pulisce la finestra e ritorna una colonna centrata in cui mettere i contenuti.
    Ritorna anche una lista in cui registrare funzioni(larghezza) per il wrap del testo."""
    global azioni_tastiera
    azioni_tastiera = {}

    UI.pulisci_finestra(app_frame)
    scroll.applica_tema()
    root.configure(bg=UI.C["sfondo"])

    max_larghezza = max_larghezza or UI.larghezza_max_contenuto
    colonna = tk.Frame(app_frame, bg=UI.C["sfondo"])
    colonna.pack(fill="x", pady=(24, 40))

    callback_wrap: list[Callable[[int], object]] = []

    def ridimensiona(_: int | None = None):
        w = scroll.canvas.winfo_width()
        margine = max(20, (w - max_larghezza) // 2)
        colonna.pack_configure(padx=margine)
        larghezza_utile = w - 2 * margine
        for f in callback_wrap:
            f(larghezza_utile)

    scroll.on_resize = ridimensiona
    colonna.after_idle(ridimensiona)
    scroll.torna_in_cima()
    aggiorna_pannello()
    return colonna, callback_wrap


def aggiorna_pannello():
    """Mostra/nasconde la barra laterale e la aggiorna con lo stato delle domande."""
    if pannello is None:
        return
    if not domande or not pannello_visibile:
        pannello.pack_forget()
        return
    if not pannello.winfo_manager():
        pannello.pack(side="left", fill="y", before=scroll)
    stati = [
        (
            d.get(campo_esito) if d.get(campo_check_domanda) else None,
            d.get(campo_marcata, False),
        )
        for d in domande
    ]
    pannello.aggiorna(stati, indice if 0 <= indice < len(domande) else None)


def mostra_nascondi_pannello():
    global pannello_visibile
    pannello_visibile = not pannello_visibile
    aggiorna_pannello()


def testo_marca(dati):
    return "⚑  Marcata" if dati.get(campo_marcata) else "⚑  Marca"


def cambia_marca(i):
    if not 0 <= i < len(domande):
        return
    dati = domande[i]
    dati[campo_marcata] = not dati.get(campo_marcata, False)
    if i == indice and btn_marca is not None and btn_marca.winfo_exists():
        btn_marca.config(
            text=testo_marca(dati),
            fg=UI.C["marcata"] if dati[campo_marcata] else UI.C["testo"],
        )
    aggiorna_pannello()


def titolo_sezione(contenitore, testo):
    tk.Label(
        contenitore,
        text=testo.upper(),
        bg=UI.C["card"],
        fg=UI.C["testo_secondario"],
        font=UI.font_piccolo("bold"),
        anchor="w",
    ).pack(fill="x", pady=(0, 10))


def bottone_tema(contenitore, ridisegna):
    def cambia():
        UI.cambia_tema()
        ridisegna()

    testo = "☾  Scuro" if UI.nome_tema == "chiaro" else "☀  Chiaro"
    return UI.bottone(
        contenitore, testo, cambia, "secondario", UI.font_piccolo(), padx=12, pady=5
    )


def nome_leggibile(percorso):
    nome = os.path.basename(percorso)
    if nome.lower().endswith(".json"):
        nome = nome[:-5]
    return nome.replace("_", " ")


def nome_file_origine(percorso):
    """Nome da mostrare per il file di una domanda, es. "SO / SO domande parziale 1 TEORIA".
    Per i file dentro la cartella delle domande include la sottocartella."""
    cartella = os.path.abspath(utils.config.get("path_domande", "domande/"))
    cartella_file = os.path.dirname(os.path.abspath(percorso))
    nome = nome_leggibile(percorso)
    try:
        rel = os.path.relpath(cartella_file, cartella)
    except ValueError:  # su Windows: dischi diversi
        return nome
    if rel == "." or rel.startswith(".."):
        return nome
    return f"{rel.replace(os.sep, ' / ')} / {nome}"


def conta_domande(percorso):
    try:
        with open(percorso, "r", encoding="utf-8") as f:
            return len(json.load(f))
    except (OSError, json.JSONDecodeError, TypeError):
        return None


def gestisci_tasto(event):
    # ignora i tasti premuti nelle finestre di dialogo (es. conferma)
    try:
        if event.widget.winfo_toplevel() is not root:
            return
    except (AttributeError, tk.TclError):
        return
    # niente scorciatoie mentre si scrive in un campo di testo
    if isinstance(event.widget, (tk.Entry, tk.Text)) and event.keysym not in (
        "Return",
        "KP_Enter",
    ):
        return
    funzione = azioni_tastiera.get(event.keysym)
    if funzione:
        funzione()


# ---------------- SCHERMATA INIZIALE ---------------- #


def genera_schermata_scelta_file():
    global elenco_file
    elenco_file = []

    colonna, callback_wrap = nuova_schermata(760)
    C = UI.C

    # intestazione
    header = tk.Frame(colonna, bg=C["sfondo"])
    header.pack(fill="x", pady=(0, 20))
    bottone_tema(header, genera_schermata_scelta_file).pack(side="right", anchor="n")
    tk.Label(
        header,
        text="Quiz",
        bg=C["sfondo"],
        fg=C["testo"],
        font=UI.font_titolo(14),
        anchor="w",
    ).pack(fill="x")
    tk.Label(
        header,
        text="Scegli i file di domande con cui esercitarti.",
        bg=C["sfondo"],
        fg=C["testo_secondario"],
        font=UI.font_testo(),
        anchor="w",
    ).pack(fill="x")

    # --- card file --- #
    esterno, card_file = UI.card(colonna)
    esterno.pack(fill="x", pady=(0, 16))
    titolo_sezione(card_file, "File di domande")
    tk.Label(
        card_file,
        text="Puoi sceglierne più di uno: verranno uniti.",
        bg=C["card"],
        fg=C["testo_secondario"],
        font=UI.font_info(),
        anchor="w",
    ).pack(fill="x", pady=(0, 10))

    btn_inizia: UI.Bottone | None = None
    scelte: list[tuple[tk.BooleanVar, str]] = []

    def aggiorna_bottone():
        if btn_inizia is not None:
            ok = any(var.get() for var, _ in scelte) or len(elenco_file) > 0
            btn_inizia.set_abilitato(ok)

    cartella_domande = utils.config.get("path_domande", "domande/")
    gruppo_corrente = None
    for file in utils.elenca_file_json(cartella_domande):
        # intestazione per ogni sottocartella (es. SO, DB, ALF)
        gruppo = os.path.relpath(os.path.dirname(file), cartella_domande)
        gruppo = "" if gruppo == "." else gruppo.replace(os.sep, " / ")
        if gruppo != gruppo_corrente:
            gruppo_corrente = gruppo
            if gruppo:
                tk.Label(
                    card_file,
                    text=gruppo,
                    bg=C["card"],
                    fg=C["testo"],
                    font=UI.font_info("bold"),
                    anchor="w",
                ).pack(fill="x", pady=(12 if scelte else 0, 4))

        var = tk.BooleanVar()
        n = conta_domande(file)
        opz = UI.Opzione(
            card_file,
            nome_leggibile(file),
            var,
            multipla=True,
            comando=aggiorna_bottone,
            nota=f"{n} domande" if n is not None else None,
        )
        opz.pack(fill="x", pady=3)
        callback_wrap.append(lambda w, o=opz: o.set_wrap(w - 260))
        scelte.append((var, file))

    if not scelte:
        tk.Label(
            card_file,
            text="Nessun file trovato nella cartella delle domande.",
            bg=C["card"],
            fg=C["errore"],
            font=UI.font_info(),
        ).pack(fill="x", pady=6)

    # file esterni
    riga_esterni = tk.Frame(card_file, bg=C["card"])
    riga_esterni.pack(fill="x", pady=(12, 0))
    lbl_esterni = tk.Label(
        riga_esterni,
        text="",
        bg=C["card"],
        fg=C["testo_secondario"],
        font=UI.font_info(),
        anchor="w",
        justify="left",
    )

    def scegli_file_esterno():
        percorso_file = filedialog.askopenfilename(
            title="Seleziona un file di domande",
            initialdir=os.getcwd(),
            filetypes=[("File JSON", "*.json"), ("Tutti i file", "*.*")],
        )
        if percorso_file and percorso_file not in elenco_file:
            elenco_file.append(percorso_file)
            lbl_esterni.config(
                text="Esterni: " + ", ".join(os.path.basename(f) for f in elenco_file)
            )
            aggiorna_bottone()

    UI.bottone(
        riga_esterni,
        "+  Aggiungi file esterno",
        scegli_file_esterno,
        "secondario",
        UI.font_info("bold"),
        padx=14,
        pady=6,
    ).pack(side="left")
    lbl_esterni.pack(side="left", fill="x", expand=True, padx=12)
    callback_wrap.append(lambda w: lbl_esterni.config(wraplength=max(150, w - 330)))

    # --- card opzioni --- #
    esterno, card_opz = UI.card(colonna)
    esterno.pack(fill="x", pady=(0, 20))
    titolo_sezione(card_opz, "Opzioni")

    var_ordine_domande_random = tk.BooleanVar(value=randomizza_domande)
    var_ordine_opzioni_random = tk.BooleanVar(value=randomizza_ordine_opzioni)
    var_spiegazioni = tk.BooleanVar(value=mostra_spiegazioni)
    UI.Opzione(
        card_opz, "Ordine casuale delle domande", var_ordine_domande_random
    ).pack(fill="x", pady=3)
    UI.Opzione(
        card_opz, "Ordine casuale delle risposte", var_ordine_opzioni_random
    ).pack(fill="x", pady=3)

    def aggiorna_opzione_spiegazioni():
        global mostra_spiegazioni
        mostra_spiegazioni = var_spiegazioni.get()

    opz_spiegazioni = UI.Opzione(
        card_opz, "Mostra le spiegazioni dopo la verifica", var_spiegazioni,
        comando=aggiorna_opzione_spiegazioni,
    )
    opz_spiegazioni.pack(fill="x", pady=3)
    callback_wrap.append(lambda w: opz_spiegazioni.set_wrap(w - 130))

    # numero di domande (vuoto = tutte)
    riga_numero = tk.Frame(card_opz, bg=C["card"])
    riga_numero.pack(fill="x", pady=(12, 3))
    tk.Label(
        riga_numero,
        text="Numero di domande",
        bg=C["card"],
        fg=C["testo"],
        font=UI.font_testo(),
        anchor="w",
    ).pack(side="left")

    var_numero = tk.StringVar(value=str(numero_domande) if numero_domande else "")
    bordo_numero = tk.Frame(riga_numero, bg=C["bordo"])
    bordo_numero.pack(side="left", padx=(12, 8))
    solo_cifre = (root.register(lambda s: s.isdigit() and len(s) <= 5 or s == ""), "%P")
    entry_numero = tk.Entry(
        bordo_numero,
        textvariable=var_numero,
        font=UI.font_testo(),
        width=5,
        relief="flat",
        bd=6,
        bg=C["input_bg"],
        fg=C["testo"],
        insertbackground=C["testo"],
        validate="key",
        validatecommand=solo_cifre,
    )
    entry_numero.pack(padx=1, pady=1)
    entry_numero.bind("<FocusIn>", lambda _: bordo_numero.config(bg=C["primario"]))
    entry_numero.bind("<FocusOut>", lambda _: bordo_numero.config(bg=C["bordo"]))

    for testo, valore in [("Tutte", "")] + [(str(n), str(n)) for n in PRESET_NUMERO_DOMANDE]:
        UI.bottone(
            riga_numero,
            testo,
            lambda v=valore: var_numero.set(v),
            "secondario",
            UI.font_piccolo(),
            padx=10,
            pady=4,
        ).pack(side="left", padx=(0, 6))

    tk.Label(
        card_opz,
        text="Lascia vuoto per usare tutte le domande dei file scelti.",
        bg=C["card"],
        fg=C["testo_secondario"],
        font=UI.font_info(),
        anchor="w",
    ).pack(fill="x")

    def conferma():
        global randomizza_domande, randomizza_ordine_opzioni, mostra_spiegazioni, numero_domande

        # aggiorno elenco file scelti
        for var, file in scelte:
            if var.get():
                elenco_file.append(file)

        if not elenco_file:
            return

        # set var globali per le opzioni del quiz
        randomizza_domande = var_ordine_domande_random.get()
        randomizza_ordine_opzioni = var_ordine_opzioni_random.get()
        mostra_spiegazioni = var_spiegazioni.get()
        testo_numero = var_numero.get().strip()
        numero_domande = int(testo_numero) if testo_numero.isdigit() and int(testo_numero) > 0 else None
        inizio_quiz()

    btn = UI.bottone(
        colonna,
        "Inizia il quiz  →",
        conferma,
        "primario",
        UI.font_testo(2, "bold"),
        padx=28,
        pady=12,
    )
    btn.pack(anchor="e")
    btn_inizia = btn
    aggiorna_bottone()

    azioni_tastiera["Return"] = lambda: btn.abilitato and conferma()
    azioni_tastiera["KP_Enter"] = azioni_tastiera["Return"]


# ---------------- TIPOLOGIE DI DOMANDA ---------------- #


def ordina_opzioni(dati):
    """Mischia le opzioni una volta sola per domanda (così non cambiano ad ogni refresh)"""
    if campo_ordine_opzioni not in dati:
        opzioni = dati["opzioni"]
        # per vero/falso l'ordine resta sempre "Vero", "Falso"
        if randomizza_ordine_opzioni and dati.get("tipologia") != "vero_falso":
            opzioni = utils.randomizza_lista(opzioni)
        dati[campo_ordine_opzioni] = list(opzioni)
    return dati[campo_ordine_opzioni]


def g_risp_multiple(finestra, dati, callback_wrap):
    lista_opzioni = []

    for opzione in ordina_opzioni(dati):
        var = tk.BooleanVar()

        # controllo domanda già validata
        if dati[campo_check_domanda] and opzione in dati[campo_risposte_domanda]:
            var.set(True)

        opz = UI.Opzione(finestra, opzione, var, multipla=True)
        opz.pack(fill="x", pady=4)
        callback_wrap.append(lambda w, o=opz: o.set_wrap(w - 150))
        lista_opzioni.append(opz)

    return lista_opzioni


def g_risp_singola(finestra, dati, callback_wrap):
    lista_opzioni = []

    var = tk.StringVar()
    # Set risposta data precedentemente (se verificata)
    # può avere solo una soluzione, quindi segno la prima
    if dati[campo_check_domanda] and len(dati[campo_risposte_domanda]) > 0:
        var.set(dati[campo_risposte_domanda][0])

    for opzione in ordina_opzioni(dati):
        opz = UI.Opzione(finestra, opzione, var, valore=opzione, multipla=False)
        opz.pack(fill="x", pady=4)
        callback_wrap.append(lambda w, o=opz: o.set_wrap(w - 150))
        lista_opzioni.append(opz)

    return lista_opzioni


def g_risp_aperta(finestra, dati, callback_wrap):
    C = UI.C
    bordo = tk.Frame(finestra, bg=C["bordo"])
    bordo.pack(anchor="w", pady=6)
    entry = tk.Entry(
        bordo,
        font=UI.font_testo(2),
        width=20,
        relief="flat",
        bd=8,
        bg=C["input_bg"],
        fg=C["testo"],
        insertbackground=C["testo"],
        disabledbackground=C["input_bg"],
        disabledforeground=C["testo"],
    )
    entry.pack(padx=1, pady=1)
    entry.bind("<FocusIn>", lambda _: bordo.config(bg=C["primario"]))
    entry.bind("<FocusOut>", lambda _: bordo.config(bg=C["bordo"]))

    # Set risposta data precedentemente (se verificata)
    if dati[campo_check_domanda]:
        entry.insert(0, str(dati[campo_risposte_domanda][0]))
    else:
        entry.after(50, entry.focus_set)

    return entry


def valida_risposte_multiple(dati, soluzioni, lista_opzioni):
    """Ritorna (esito, testo) con esito in 'corretta', 'parziale', 'errata'"""
    global punti
    count_giuste = 0
    errore_commesso = False
    gia_fatta = dati[campo_check_domanda]

    if not gia_fatta:
        dati[campo_risposte_domanda] = []

    for opz in lista_opzioni:
        is_selezionata = opz.selezionata()
        is_corretta = opz.testo in soluzioni

        if is_selezionata and not is_corretta:
            errore_commesso = True
        if is_selezionata and is_corretta:
            count_giuste += 1
        if is_selezionata and not gia_fatta:
            dati[campo_risposte_domanda].append(opz.testo)

        if is_corretta:
            opz.segna("corretta" if is_selezionata else "mancata")
        elif is_selezionata:
            opz.segna("errata")
        else:
            opz.segna("neutra")

    # aggiorna i punti (solo la prima volta)
    if not gia_fatta and not errore_commesso and len(soluzioni) > 0:
        punti += (1 / len(soluzioni)) * count_giuste

    dati[campo_check_domanda] = True

    if errore_commesso or count_giuste == 0:
        return "errata", "Sbagliata"
    if count_giuste == len(soluzioni):
        return "corretta", "Corretta!"
    return "parziale", f"Parzialmente corretta ({count_giuste}/{len(soluzioni)})"


def valida_risposta_singola(dati, soluzioni, lista_opzioni):
    global punti
    risposta_corretta = False
    gia_fatta = dati[campo_check_domanda]

    if not gia_fatta:
        dati[campo_risposte_domanda] = []

    for opz in lista_opzioni:
        is_selezionata = opz.selezionata()
        is_corretta = opz.testo in soluzioni

        if is_selezionata and is_corretta:
            risposta_corretta = True
        if is_selezionata and not gia_fatta:
            dati[campo_risposte_domanda].append(opz.testo)

        if is_corretta:
            opz.segna("corretta" if is_selezionata else "mancata")
        elif is_selezionata:
            opz.segna("errata")
        else:
            opz.segna("neutra")

    if not gia_fatta and risposta_corretta:
        punti += 1

    dati[campo_check_domanda] = True

    if risposta_corretta:
        return "corretta", "Corretta!"
    return "errata", "Sbagliata"


def _numero(testo):
    return float(str(testo).strip().replace(",", "."))


def valida_risposta_aperta(dati, soluzioni, entry):
    global punti

    try:
        risposta = _numero(entry.get())  # recupero il testo inserito
    except ValueError:
        return None, "Inserisci un numero valido"

    # controllo risposta corretta
    isCorretta = risposta in [_numero(x) for x in soluzioni]

    if not dati[campo_check_domanda]:  # controllo risposta mai validata
        dati[campo_risposte_domanda] = [risposta]
        if isCorretta:
            punti += 1

    entry.config(state="disabled")
    dati[campo_check_domanda] = True

    if isCorretta:
        return "corretta", "Corretta!"
    etichetta = "Risposta corretta:" if len(soluzioni) == 1 else "Risposte corrette:"
    return "errata", f"Sbagliata — {etichetta} {'; '.join(soluzioni)}"


# ---------------- SCHERMATA DOMANDA ---------------- #


def genera_schermata(dati, img=None):
    # estrai cose utili per comodità
    domanda = dati["domanda"]
    soluzioni = dati["soluzioni"]
    tipo_domanda = dati["tipologia"]
    C = UI.C

    global btn_marca
    n_totale = len(domande)
    n_attuale = indice + 1

    # se c'è un'immagine grande allargo la colonna
    max_larghezza = UI.larghezza_max_contenuto
    if img is not None:
        max_larghezza = max(max_larghezza, UI.dati_img["larghezza"] + 100)

    colonna, callback_wrap = nuova_schermata(max_larghezza)

    def ridisegna():
        genera_schermata(dati, img)

    # ---- barra superiore ---- #
    barra = tk.Frame(colonna, bg=C["sfondo"])
    barra.pack(fill="x")

    UI.bottone(
        barra,
        "☰",
        mostra_nascondi_pannello,
        "secondario",
        UI.font_piccolo(),
        padx=10,
        pady=5,
    ).pack(side="left", padx=(0, 6))
    UI.bottone(
        barra,
        "⌂  Menu",
        torna_alla_scelta_file,
        "secondario",
        UI.font_piccolo(),
        padx=10,
        pady=5,
    ).pack(side="left", padx=(0, 10))
    tk.Label(
        barra,
        text=f"Domanda {n_attuale} / {n_totale}",
        bg=C["sfondo"],
        fg=C["testo"],
        font=UI.font_testo(0, "bold"),
    ).pack(side="left")

    # controlli (tema, dimensione testo, refresh)
    def cambia_dimensione(delta):
        if UI.dati_testo["dimensione_base"] + delta < 8:
            return
        UI.dati_testo["dimensione_base"] += delta
        segno = 1 if delta > 0 else -1
        UI.dati_img["larghezza"] = max(
            100, UI.dati_img["larghezza"] + segno * UI.dati_img["incremento_dimensione"]
        )
        UI.dati_img["altezza"] = max(
            100, UI.dati_img["altezza"] + segno * UI.dati_img["incremento_dimensione"]
        )
        ridisegna()

    bottone_tema(barra, ridisegna).pack(side="right")
    btn_marca = btn = UI.bottone(
        barra,
        testo_marca(dati),
        lambda: cambia_marca(indice),
        "secondario",
        UI.font_piccolo(),
        padx=10,
        pady=5,
    )
    if dati.get(campo_marcata):
        btn.config(fg=C["marcata"])
    btn.pack(side="right", padx=(0, 6))
    for testo, comando in (
        ("A+", lambda: cambia_dimensione(2)),
        ("A−", lambda: cambia_dimensione(-2)),
        ("↻", ridisegna),
    ):
        UI.bottone(
            barra, testo, comando, "secondario", UI.font_piccolo(), padx=10, pady=5
        ).pack(side="right", padx=(0, 6))

    riga_prog = tk.Frame(colonna, bg=C["sfondo"])
    riga_prog.pack(fill="x", pady=(10, 18))
    lbl_punti = tk.Label(
        riga_prog,
        text="",
        bg=C["primario"],
        fg=C["testo_primario"],
        font=UI.font_info("bold"),
        padx=10,
        pady=2,
    )
    lbl_punti.pack(side="right", padx=(14, 0))
    prog = UI.barra_progresso(riga_prog, n_attuale / n_totale if n_totale else 0)
    prog.pack(side="left", fill="x", expand=True)

    def aggiorna_punti():
        lbl_punti.config(text=f"★ {punti:.2f} punti")

    aggiorna_punti()

    # ---- card domanda ---- #
    esterno, card_domanda = UI.card(colonna, padx=28, pady=24)
    esterno.pack(fill="x")

    descrizione_tipo = {
        "multiple": "Risposta multipla · seleziona tutte le risposte corrette",
        "singola": "Risposta singola",
        "aperta": "Risposta aperta · inserisci un numero",
        "vero_falso": "Vero o falso",
    }.get(tipo_domanda, tipo_domanda)
    titolo_sezione(card_domanda, descrizione_tipo)

    if dati.get(campo_file):
        lbl_file = tk.Label(
            card_domanda,
            text=f"File: {dati[campo_file]}",
            bg=C["card"],
            fg=C["testo_secondario"],
            font=UI.font_piccolo(""),
            justify="left",
            anchor="w",
        )
        lbl_file.pack(fill="x", pady=(0, 10))
        callback_wrap.append(lambda w: lbl_file.config(wraplength=max(200, w - 70)))

    lbl_domanda = tk.Label(
        card_domanda,
        text=domanda,
        bg=C["card"],
        fg=C["testo"],
        font=UI.font_titolo(),
        justify="left",
        anchor="w",
    )
    lbl_domanda.pack(fill="x", pady=(0, 16))
    callback_wrap.append(lambda w: lbl_domanda.config(wraplength=max(200, w - 70)))

    # controllo immagine (e caricamento)
    if img is not None:
        img_w = UI.crea_widget_immagine(
            card_domanda,
            f"{utils.config.get('path_img', 'img/')}{img}",
            UI.dati_img["larghezza"],
            UI.dati_img["altezza"],
        )
        img_w.pack(pady=(0, 16))
        tk.Label(
            card_domanda,
            text=img,
            bg=C["card"],
            fg=C["testo_secondario"],
            font=UI.font_piccolo(""),
        ).pack(pady=(0, 12))

    # CARICA OPZIONI (in base al tipo di domande)
    lista_opzioni: list[UI.Opzione] = []  # per "multiple" e "singola"
    entry: tk.Entry | None = None  # per "aperta"
    match tipo_domanda:
        case "multiple":
            lista_opzioni = g_risp_multiple(card_domanda, dati, callback_wrap)
        case "singola" | "vero_falso":
            lista_opzioni = g_risp_singola(card_domanda, dati, callback_wrap)
        case "aperta":
            entry = g_risp_aperta(card_domanda, dati, callback_wrap)

    # banner esito (nascosto finché non si valida)
    banner = tk.Label(
        card_domanda,
        text="",
        font=UI.font_testo(0, "bold"),
        anchor="w",
        justify="left",
        padx=14,
        pady=10,
    )
    callback_wrap.append(lambda w: banner.config(wraplength=max(200, w - 100)))

    # ---- tasti ---- #
    frame_tasti = tk.Frame(colonna, bg=C["sfondo"])
    frame_tasti.pack(fill="x", pady=(18, 0))

    btn_indietro = UI.bottone(
        frame_tasti, "←  Indietro", carica_domanda_precedente, "secondario"
    )
    btn_indietro.pack(side="left")
    if indice < 1:
        btn_indietro.set_abilitato(False)

    btn_prossima = UI.bottone(
        frame_tasti, "Salta  →", carica_nuova_domanda, "secondario"
    )
    btn_prossima.pack(side="right")

    btn_valida = UI.bottone(frame_tasti, "Verifica", None, "primario")
    btn_valida.pack(side="right", padx=10)

    testo_scorciatoie = "Invio: verifica / prossima   ·   ← →: naviga   ·   1-9: seleziona risposta   ·   M: marca"
    if tipo_domanda == "vero_falso":
        testo_scorciatoie += "   ·   V / F: vero / falso"
    tk.Label(
        colonna,
        text=testo_scorciatoie,
        bg=C["sfondo"],
        fg=C["testo_secondario"],
        font=UI.font_piccolo(""),
    ).pack(pady=(16, 0))

    # LOGICA VALIDA (in base alla tipologia)
    def valida_risposte():
        if dati[campo_check_domanda] and not btn_valida.abilitato:
            return
        match tipo_domanda:
            case "multiple":
                esito, testo = valida_risposte_multiple(dati, soluzioni, lista_opzioni)
            case "singola" | "vero_falso":
                esito, testo = valida_risposta_singola(dati, soluzioni, lista_opzioni)
            case "aperta" if entry is not None:
                esito, testo = valida_risposta_aperta(dati, soluzioni, entry)
            case _:
                return

        colori = {
            "corretta": (C["successo_bg"], C["successo"], "✓  "),
            "parziale": (C["avviso_bg"], C["avviso"], "◐  "),
            "errata": (C["errore_bg"], C["errore"], "✗  "),
            None: (C["errore_bg"], C["errore"], "!  "),
        }
        bg, fg, icona = colori[esito]
        banner.config(text=icona + testo, bg=bg, fg=fg)
        banner.pack(fill="x", pady=(14, 0))

        if esito is None:  # input non valido, si può riprovare
            return

        dati[campo_esito] = esito

        # La spiegazione è facoltativa e compare solo dopo una verifica valida.
        spiegazione = dati.get("spiegazione")
        if mostra_spiegazioni and isinstance(spiegazione, str) and spiegazione.strip():
            box_soluzione = tk.Frame(card_domanda, bg=C["spiegazione_bg"], padx=14, pady=12)
            box_soluzione.pack(fill="x", pady=(10, 0))
            tk.Label(
                box_soluzione, text="Soluzione", bg=C["spiegazione_bg"],
                fg=C["spiegazione_testo"], font=UI.font_testo(0, "bold"),
                anchor="w",
            ).pack(fill="x", pady=(0, 6))
            lbl_spiegazione = tk.Label(
                box_soluzione, text=spiegazione, bg=C["spiegazione_bg"],
                fg=C["spiegazione_testo"], font=UI.font_testo(),
                justify="left", anchor="w",
            )
            lbl_spiegazione.pack(fill="x")

            def wrap_spiegazione(w):
                lbl_spiegazione.config(wraplength=max(100, w - 100))

            callback_wrap.append(wrap_spiegazione)
            wrap_spiegazione(colonna.winfo_width())
            # Se il testo è lungo, mantieni l'esito e l'inizio della soluzione
            # raggiungibili attraverso lo scroll già presente nella schermata.
            scroll.force_scroll_update()

        aggiorna_punti()
        aggiorna_pannello()

        btn_valida.set_abilitato(False)
        btn_prossima.destroy()
        nuovo = UI.bottone(frame_tasti, "Prossima  →", carica_nuova_domanda, "primario")
        nuovo.pack(side="right", before=btn_valida)
        app_frame.focus_set()

    btn_valida.bind(
        "<ButtonRelease-1>",
        lambda _: btn_valida.abilitato and valida_risposte(),
        add="+",
    )

    # scorciatoie da tastiera
    def invio():
        if dati[campo_check_domanda]:
            carica_nuova_domanda()
        else:
            valida_risposte()

    azioni_tastiera["Return"] = invio
    azioni_tastiera["KP_Enter"] = invio
    azioni_tastiera["Right"] = carica_nuova_domanda
    if indice >= 1:
        azioni_tastiera["Left"] = carica_domanda_precedente
    azioni_tastiera["m"] = azioni_tastiera["M"] = lambda: cambia_marca(indice)
    if tipo_domanda in ("multiple", "singola", "vero_falso"):
        for i, opz in enumerate(lista_opzioni[:9]):
            azioni_tastiera[str(i + 1)] = opz.clicca
    if tipo_domanda == "vero_falso" and len(lista_opzioni) == 2:
        azioni_tastiera["v"] = azioni_tastiera["V"] = lista_opzioni[0].clicca
        azioni_tastiera["f"] = azioni_tastiera["F"] = lista_opzioni[1].clicca

    # valida automaticamente (senza dare punti) se la domanda è già stata completata
    if dati[campo_check_domanda]:
        valida_risposte()


# ---------------- SCHERMATA FINALE ---------------- #


def genera_schermata_finale():
    colonna, callback_wrap = nuova_schermata(640)
    C = UI.C

    n_totale = len(domande)
    n_risposte = sum(1 for d in domande if d.get(campo_check_domanda))
    percentuale = (punti / n_totale * 100) if n_totale else 0

    header = tk.Frame(colonna, bg=C["sfondo"])
    header.pack(fill="x", pady=(0, 20))
    bottone_tema(header, genera_schermata_finale).pack(side="right")

    esterno, c = UI.card(colonna, padx=32, pady=32)
    esterno.pack(fill="x")

    tk.Label(
        c, text="Quiz completato!", bg=C["card"], fg=C["testo"], font=UI.font_titolo(8)
    ).pack()
    lbl_sotto = tk.Label(
        c,
        text="Sei arrivato alla fine delle domande.\nPuoi tornare a qualsiasi domanda dal pannello a sinistra.",
        bg=C["card"],
        fg=C["testo_secondario"],
        font=UI.font_testo(),
        justify="center",
    )
    lbl_sotto.pack(pady=(4, 24))
    callback_wrap.append(lambda w: lbl_sotto.config(wraplength=max(150, w - 80)))

    colore = C["successo"] if percentuale >= 60 else C["errore"]
    tk.Label(
        c,
        text=f"{punti:.2f} / {n_totale}",
        bg=C["card"],
        fg=colore,
        font=UI.font_titolo(20),
    ).pack()
    tk.Label(
        c,
        text=f"{percentuale:.0f}%",
        bg=C["card"],
        fg=C["testo_secondario"],
        font=UI.font_titolo(2),
    ).pack()

    prog = UI.barra_progresso(c, percentuale / 100, altezza=10)
    prog.pack(fill="x", pady=20)

    tk.Label(
        c,
        text=f"Domande verificate: {n_risposte}   ·   Saltate: {n_totale - n_risposte}",
        bg=C["card"],
        fg=C["testo_secondario"],
        font=UI.font_info(),
    ).pack()

    tasti = tk.Frame(colonna, bg=C["sfondo"])
    tasti.pack(pady=24)
    UI.bottone(tasti, "Esci", root.destroy, "secondario").pack(side="left", padx=6)
    UI.bottone(tasti, "↺  Ricomincia", ricomincia, "primario").pack(side="left", padx=6)

    azioni_tastiera["Return"] = ricomincia
    azioni_tastiera["KP_Enter"] = ricomincia
    azioni_tastiera["Left"] = carica_domanda_precedente


def torna_alla_scelta_file():
    """Torna alla schermata iniziale, dopo aver chiesto conferma (il progresso va perso)."""
    conferma = messagebox.askyesno(
        "Tornare al menu?",
        "Vuoi tornare alla scelta dei file?\nIl progresso del quiz attuale andrà perso.",
        icon=messagebox.WARNING,
        default=messagebox.NO,
        parent=root,
    )
    if conferma:
        ricomincia()


def ricomincia():
    global domande, indice, punti
    domande = []
    indice = -1
    punti = 0.0
    genera_schermata_scelta_file()


# ---------------- LOGICA ---------------- #


def inizio_quiz():
    inizializza_dati()

    if domande:
        carica_nuova_domanda()
    else:
        messagebox.showwarning(
            "Attenzione", "Nessuna domanda caricata dai file scelti."
        )
        ricomincia()


def valore_vero_falso(valore):
    """Converte una soluzione vero/falso (true/false, "Vero"/"Falso", "V"/"F", ...)
    in "Vero" o "Falso". Ritorna None se il valore non è riconosciuto."""
    if isinstance(valore, bool):
        return "Vero" if valore else "Falso"
    testo = str(valore).strip().lower()
    if testo in ("vero", "v", "true", "t"):
        return "Vero"
    if testo in ("falso", "f", "false"):
        return "Falso"
    return None


def normalizza_vero_falso(item):
    """Opzioni fisse "Vero"/"Falso" e soluzione nel formato del testo delle opzioni."""
    item["opzioni"] = list(OPZIONI_VERO_FALSO)
    soluzioni = [valore_vero_falso(s) for s in item["soluzioni"]]
    item["soluzioni"] = [s for s in soluzioni if s is not None][:1]


def deduci_tipologia(n_opzioni, soluzioni):
    n_soluzioni = len(soluzioni)
    if n_opzioni == 0 and n_soluzioni == 1 and isinstance(soluzioni[0], bool):
        return "vero_falso"
    if n_opzioni > 0 and n_soluzioni > 1:
        return "multiple"
    if n_opzioni > 0 and n_soluzioni == 1:
        return "singola"

    return "aperta"


def inizializza_dati():
    global domande, indice
    domande = []
    indice = -1

    for nome_file in elenco_file:
        try:
            with open(nome_file, "r", encoding="utf-8") as file:
                nuove = json.load(file)
            origine = nome_file_origine(nome_file)
            for d in nuove:
                if isinstance(d, dict):
                    d[campo_file] = origine
            domande += nuove
        except FileNotFoundError:
            messagebox.showerror("Errore", f"File {nome_file} non trovato!")
        except json.JSONDecodeError:
            messagebox.showerror(
                "Errore", f"Il file {nome_file} non è formattato correttamente."
            )

    # aggiungo campo di verifica della risposta a ciascuna domanda, controllo inserimento tipologia
    for item in domande:
        item[campo_check_domanda] = False
        item.pop(campo_ordine_opzioni, None)
        item.pop(campo_esito, None)
        item.pop(campo_marcata, None)
        item.setdefault("opzioni", [])
        # "soluzioni" può essere anche un valore singolo (es. true per vero/falso)
        if not isinstance(item.get("soluzioni"), list):
            item["soluzioni"] = [item["soluzioni"]] if "soluzioni" in item else []

        # controllo esistenza campo tipologia
        if "tipologia" not in item:
            item["tipologia"] = deduci_tipologia(len(item["opzioni"]), item["soluzioni"])

        if item["tipologia"] == "vero_falso":
            normalizza_vero_falso(item)

    # randomizza le domande
    if randomizza_domande:
        domande = utils.randomizza_lista(domande)

    # limita il numero di domande: sottoinsieme casuale, che mantiene l'ordine
    # originale se l'ordine casuale è disattivato
    if numero_domande is not None and numero_domande < len(domande):
        if randomizza_domande:
            domande = domande[:numero_domande]
        else:
            scelti = sorted(random.sample(range(len(domande)), numero_domande))
            domande = [domande[i] for i in scelti]


def vai_a_domanda(i):
    global indice
    if i < 0:
        return
    # domande finite
    if i >= len(domande):
        indice = len(domande)
        genera_schermata_finale()
        return

    indice = i
    dati = domande[indice]
    genera_schermata(dati, dati.get("img"))


def carica_domanda_precedente():
    if indice > 0:
        vai_a_domanda(indice - 1)


def carica_nuova_domanda():
    vai_a_domanda(indice + 1)


"""
    1) carica settings
    2) inizializza pagina di scelta del file
    3) init domande
        - carica
        - mischia le domande
    4) funzione quiz
        - controlla necessità immagine allegata (e controlla che esista)
"""


def main():
    global root, app_frame, scroll, pannello

    UI.init_settings_UI()
    utils.init_config()

    root = tk.Tk()
    root.title("Quiz")

    w = UI.dati_pagina.get("larghezza", 900)
    h = UI.dati_pagina.get("altezza", 750)
    root.geometry(f"{w}x{h}")
    root.minsize(520, 400)

    scroll = UI.ScrollableFrame(root)
    scroll.pack(side="right", fill="both", expand=True)

    pannello = UI.PannelloDomande(root, on_click=vai_a_domanda, on_marca=cambia_marca)

    app_frame = scroll.scrollable_frame
    root.bind_all("<Key>", gestisci_tasto)

    genera_schermata_scelta_file()

    root.mainloop()


if __name__ == "__main__":
    main()
