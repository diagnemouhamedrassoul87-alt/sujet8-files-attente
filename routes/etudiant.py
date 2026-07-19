from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from datetime import datetime
from config import get_db

etudiant_bp = Blueprint('etudiant', __name__, url_prefix='/etudiant')


# -------------------------------------------------------
# UC1 — Prendre un ticket
# -------------------------------------------------------
@etudiant_bp.route('/ticket', methods=['GET', 'POST'])
@login_required
def ticket():
    id_etudiant = current_user.id_utilisateur

    db = get_db()
    cursor = db.cursor(dictionary=True)

    # Vérifier ticket actif (RM01)
    cursor.execute("""
        SELECT t.id_ticket, t.numero, t.statut, g.nom AS guichet_nom
        FROM Ticket t
        JOIN Guichet g ON t.id_guichet = g.id_guichet
        WHERE t.id_etudiant = %s
          AND t.statut IN ('en_attente', 'en_cours')
        LIMIT 1
    """, (id_etudiant,))
    ticket_actif = cursor.fetchone()

    # Guichets ouverts avec nombre d'attente
    cursor.execute("""
        SELECT g.id_guichet, g.nom,
               COUNT(t.id_ticket) AS nb_attente
        FROM Guichet g
        JOIN SessionGuichet s ON s.id_guichet = g.id_guichet
                              AND s.statut = 'ouverte'
        LEFT JOIN Ticket t ON t.id_guichet = g.id_guichet
                           AND t.statut = 'en_attente'
        WHERE g.statut = 'actif'
        GROUP BY g.id_guichet, g.nom
        ORDER BY nb_attente ASC
    """)
    guichets = cursor.fetchall()

    if request.method == 'POST':
        if ticket_actif:
            flash('Vous avez déjà un ticket actif.', 'error')
            return redirect(url_for('etudiant.ticket'))

        if not guichets:
            flash('Aucun guichet disponible pour le moment.', 'error')
            return redirect(url_for('etudiant.ticket'))

        type_paiement = request.form.get('type_paiement')
        if type_paiement not in ('mensualite', 'inscription', 'autres'):
            flash('Type de paiement invalide.', 'error')
            return redirect(url_for('etudiant.ticket'))

        # Guichet le moins chargé (premier de la liste triée)
        guichet_cible = guichets[0]

        # Générer le numéro de ticket (max + 1 dans ce guichet)
        cursor.execute("""
            SELECT COALESCE(MAX(numero), 0) + 1 AS prochain
            FROM Ticket
            WHERE id_guichet = %s
              AND DATE(heure_creation) = CURDATE()
        """, (guichet_cible['id_guichet'],))
        prochain = cursor.fetchone()['prochain']

        cursor.execute("""
            INSERT INTO Ticket
              (numero, statut, heure_creation, id_etudiant, id_guichet, observation)
            VALUES (%s, 'en_attente', %s, %s, %s, %s)
        """, (prochain, datetime.now(), id_etudiant,
              guichet_cible['id_guichet'], type_paiement))
        db.commit()

        flash(f'Ticket n°{prochain} créé avec succès !', 'success')
        return redirect(url_for('etudiant.file'))

    cursor.close()
    return render_template('etudiant/ticket.html',
                           ticket_actif=ticket_actif,
                           guichets=guichets)


# -------------------------------------------------------
# UC2 — Consulter sa position (page HTML)
# -------------------------------------------------------
@etudiant_bp.route('/file')
@login_required
def file():
    id_etudiant = current_user.id_utilisateur

    db = get_db()
    cursor = db.cursor(dictionary=True)

    # Récupérer le ticket actif
    cursor.execute("""
        SELECT t.id_ticket, t.numero, t.statut,
               t.heure_appel, t.observation AS type_paiement,
               g.nom AS guichet_nom, g.id_guichet
        FROM Ticket t
        JOIN Guichet g ON t.id_guichet = g.id_guichet
        WHERE t.id_etudiant = %s
          AND t.statut IN ('en_attente', 'en_cours', 'traite', 'annule')
        ORDER BY t.heure_creation DESC
        LIMIT 1
    """, (id_etudiant,))
    ticket = cursor.fetchone()

    if ticket and ticket['statut'] == 'en_attente':
        # Calculer le rang dans la file
        cursor.execute("""
            SELECT COUNT(*) AS rang
            FROM Ticket
            WHERE id_guichet = %s
              AND statut = 'en_attente'
              AND numero <= %s
        """, (ticket['id_guichet'], ticket['numero']))
        ticket['rang'] = cursor.fetchone()['rang']

        # Nombre total en attente dans le guichet
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM Ticket
            WHERE id_guichet = %s AND statut = 'en_attente'
        """, (ticket['id_guichet'],))
        ticket['total_attente'] = cursor.fetchone()['total']

        # Temps estimé : rang × 5 minutes (valeur par défaut)
        ticket['temps_estime'] = ticket['rang'] * 5

    cursor.close()
    return render_template('etudiant/file.html', ticket=ticket)


# -------------------------------------------------------
# UC2 — API JSON pour le fetch polling
# -------------------------------------------------------
@etudiant_bp.route('/position/<int:id_ticket>')
@login_required
def position_api(id_ticket):
    id_etudiant = current_user.id_utilisateur

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT t.id_ticket, t.numero, t.statut,
               t.heure_appel, g.id_guichet
        FROM Ticket t
        JOIN Guichet g ON t.id_guichet = g.id_guichet
        WHERE t.id_ticket = %s AND t.id_etudiant = %s
    """, (id_ticket, id_etudiant))
    ticket = cursor.fetchone()

    if not ticket:
        return jsonify({'error': 'ticket introuvable'}), 404

    result = {
        'statut': ticket['statut'],
        'rang': None,
        'temps_estime': None,
        'heure_appel': str(ticket['heure_appel']) if ticket['heure_appel'] else None,
    }

    if ticket['statut'] == 'en_attente':
        cursor.execute("""
            SELECT COUNT(*) AS rang
            FROM Ticket
            WHERE id_guichet = %s
              AND statut = 'en_attente'
              AND numero <= %s
        """, (ticket['id_guichet'], ticket['numero']))
        rang = cursor.fetchone()['rang']
        result['rang'] = rang
        result['temps_estime'] = rang * 5

    cursor.close()
    return jsonify(result)
