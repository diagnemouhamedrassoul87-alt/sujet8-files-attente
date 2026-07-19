// guichetier.js
// Partie : Ndeye Maguette Diouf - Interface guichetier + gestion sessions guichet
// Adapté pour se brancher sur les routes /guichetier/* partagées du projet
// (routes/guichetier.py, mysql.connector, Flask-Login) au lieu de l'app
// Flask autonome de démo.

const ID_GUICHET_PAR_DEFAUT = 1; // Guichet A — à terme, sélectionnable si plusieurs guichets

function afficherErreur(msg) {
    document.getElementById("msg-erreur").textContent = msg || "";
}

async function ouvrirSession() {
    afficherErreur("");
    const res = await fetch("/guichetier/session/ouvrir", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id_guichet: ID_GUICHET_PAR_DEFAUT }),
    });
    const data = await res.json();
    if (res.ok) {
        const statutEl = document.getElementById("statut-valeur");
        statutEl.textContent = "Ouverte";
        statutEl.classList.remove("gray");
        statutEl.classList.add("green");
        document.getElementById("btn-ouvrir").style.display = "none";
        document.getElementById("btn-fermer").style.display = "inline";
    } else {
        afficherErreur(data.erreur);
    }
}

async function fermerSession() {
    afficherErreur("");
    const res = await fetch("/guichetier/session/fermer", { method: "POST" });
    const data = await res.json();
    if (res.ok) {
        const statutEl = document.getElementById("statut-valeur");
        statutEl.textContent = "Fermée";
        statutEl.classList.remove("green");
        statutEl.classList.add("gray");
        document.getElementById("btn-fermer").style.display = "none";
        document.getElementById("btn-ouvrir").style.display = "inline";
    } else {
        afficherErreur(data.erreur);
    }
}

async function appelerTicket() {
    afficherErreur("");
    const res = await fetch("/guichetier/appeler", { method: "POST" });
    const data = await res.json();
    if (res.ok && data.numero_appele) {
        const box = document.getElementById("numero-en-cours");
        box.textContent = data.numero_appele;
        box.classList.remove("empty");
    } else if (res.ok) {
        afficherErreur(data.message || "Aucun ticket en attente");
    } else {
        afficherErreur(data.erreur);
    }
    rafraichirFile();
}

async function terminerTicket() {
    afficherErreur("");
    const res = await fetch("/guichetier/terminer", { method: "POST" });
    const data = await res.json();
    if (res.ok) {
        const box = document.getElementById("numero-en-cours");
        box.textContent = "Aucun ticket en cours";
        box.classList.add("empty");
        const traites = document.getElementById("nb-traites-stat");
        traites.textContent = parseInt(traites.textContent || "0") + 1;
    } else {
        afficherErreur(data.erreur);
    }
    rafraichirFile();
}

async function rafraichirFile() {
    const res = await fetch("/guichetier/etat");
    if (!res.ok) return;
    const data = await res.json();

    const tbody = document.getElementById("liste-attente");
    tbody.innerHTML = "";
    document.getElementById("nb-attente-stat").textContent = data.file_attente.length;

    if (data.file_attente.length === 0) {
        tbody.innerHTML = '<tr><td colspan="2" style="color:var(--text-muted);">Aucun ticket en attente</td></tr>';
    } else {
        data.file_attente.forEach(t => {
            const tr = document.createElement("tr");
            tr.innerHTML = `<td>${t.numero}</td><td><span class="status-tag waiting">en attente</span></td>`;
            tbody.appendChild(tr);
        });
    }

    // Synchronise aussi le ticket en cours (utile si un autre onglet a appelé/terminé)
    const box = document.getElementById("numero-en-cours");
    if (data.ticket_en_cours) {
        box.textContent = data.ticket_en_cours.numero;
        box.classList.remove("empty");
    } else {
        box.textContent = "Aucun ticket en cours";
        box.classList.add("empty");
    }
}

// Rafraîchit la file toutes les 5 secondes
setInterval(rafraichirFile, 5000);
