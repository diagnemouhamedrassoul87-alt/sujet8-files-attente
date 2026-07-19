"""
routes/guichetier.py — UC3 (appeler suivant), UC4 (clôturer), UC5 (ouvrir/
fermer session), + RM04 (annulation automatique après 15 min).

Adapté du travail de Mouhamed Rassoul Diagne (Semaine 3), converti de
Flask-SQLAlchemy vers mysql.connector pour rester cohérent avec
routes/etudiant.py et routes/auth_temp.py (même style de connexion BD,
même modèle current_user issu de Flask-Login).
"""

from flask import Blueprint, jsonify, request, render_template
from flask_login import login_required, current_user
from datetime import datetime, timedelta
from functools import wraps
from config import get_db

guichetier_bp = Blueprint('guichetier', __name__, url_prefix='/guichetier')


def guichetier_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if current_user.role != 'guichetier':
            return jsonify({'erreur': 'Accès interdit'}), 403
        return f(*args, **kwargs)
    return decorated


def annuler_tickets_expires(cursor, db):
    """
    RM04 — Annule automatiquement les tickets 'en_cours' depuis plus de
    15 minutes sans clôture par le guichetier. L'appel du suivant reste
    une action volontaire (UC3) : cette fonction ne fait qu'annuler,
    jamais appeler.
    """
    limite = datetime.now() - timedelta(minutes=15)
    cursor.execute("""
        UPDATE Ticket
        SET statut = 'annule'
        WHERE statut = 'en_cours' AND heure_appel < %s
    """, (limite,))
    db.commit()
    return cursor.rowcount


# -------------------------------------------------------
# Tableau de bord guichetier (Ndeye Maguette) — rendu HTML
# -------------------------------------------------------
@guichetier_bp.route('/dashboard')
@login_required
@guichetier_required
def dashboard():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT s.id_session, g.nom AS guichet_nom, s.id_guichet, s.date_ouverture
        FROM SessionGuichet s
        JOIN Guichet g ON g.id_guichet = s.id_guichet
        WHERE s.id_guichetier = %s AND s.statut = 'ouverte'
    """, (current_user.id_utilisateur,))
    session_active = cursor.fetchone()

    ticket_en_cours = None
    file_attente = []
    nb_tickets_traites = 0
    if session_active:
        cursor.execute("""
            SELECT id_ticket, numero FROM Ticket
            WHERE id_guichet = %s AND statut = 'en_cours' LIMIT 1
        """, (session_active['id_guichet'],))
        ticket_en_cours = cursor.fetchone()

        cursor.execute("""
            SELECT id_ticket, numero FROM Ticket
            WHERE id_guichet = %s AND statut = 'en_attente'
            ORDER BY numero ASC
        """, (session_active['id_guichet'],))
        file_attente = cursor.fetchall()

        cursor.execute("""
            SELECT COUNT(*) AS total FROM Ticket
            WHERE id_guichet = %s AND statut = 'traite'
              AND heure_cloture >= %s
        """, (session_active['id_guichet'], session_active['date_ouverture']))
        nb_tickets_traites = cursor.fetchone()['total']

    cursor.close()
    return render_template(
        'guichetier/dashboard.html',
        session_active=session_active,
        ticket_en_cours=ticket_en_cours,
        file_attente=file_attente,
        nb_tickets_traites=nb_tickets_traites,
    )


# -------------------------------------------------------
# UC5 — Ouvrir une session de guichet
# -------------------------------------------------------
@guichetier_bp.route('/session/ouvrir', methods=['POST'])
@login_required
@guichetier_required
def ouvrir_session():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT id_session FROM SessionGuichet
        WHERE id_guichetier = %s AND statut = 'ouverte'
    """, (current_user.id_utilisateur,))
    if cursor.fetchone():
        cursor.close()
        return jsonify({'erreur': 'Une session est déjà ouverte'}), 400

    id_guichet = request.json.get('id_guichet')
    cursor.execute("""
        INSERT INTO SessionGuichet
          (date_ouverture, statut, id_guichet, id_guichetier)
        VALUES (%s, 'ouverte', %s, %s)
    """, (datetime.now(), id_guichet, current_user.id_utilisateur))
    db.commit()
    id_session = cursor.lastrowid
    cursor.close()

    return jsonify({'message': 'Session ouverte', 'id_session': id_session}), 201


# -------------------------------------------------------
# UC5 — Fermer une session de guichet
# -------------------------------------------------------
@guichetier_bp.route('/session/fermer', methods=['POST'])
@login_required
@guichetier_required
def fermer_session():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT id_session, id_guichet FROM SessionGuichet
        WHERE id_guichetier = %s AND statut = 'ouverte'
    """, (current_user.id_utilisateur,))
    session_row = cursor.fetchone()
    if not session_row:
        cursor.close()
        return jsonify({'erreur': 'Aucune session ouverte'}), 400

    # Contrainte UC5 : pas de fermeture si un ticket est encore en_cours
    cursor.execute("""
        SELECT id_ticket FROM Ticket
        WHERE id_guichet = %s AND statut = 'en_cours'
    """, (session_row['id_guichet'],))
    if cursor.fetchone():
        cursor.close()
        return jsonify({'erreur': 'Clôturez le ticket en cours avant de fermer la session'}), 400

    cursor.execute("""
        UPDATE SessionGuichet
        SET statut = 'fermee', date_fermeture = %s
        WHERE id_session = %s
    """, (datetime.now(), session_row['id_session']))
    db.commit()
    cursor.close()

    return jsonify({'message': 'Session fermée'})


# -------------------------------------------------------
# UC3 — Appeler le prochain étudiant
# -------------------------------------------------------
@guichetier_bp.route('/appeler', methods=['POST'])
@login_required
@guichetier_required
def appeler_suivant():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    # RM04 : purge d'abord les tickets expirés avant d'appeler le suivant
    annuler_tickets_expires(cursor, db)

    cursor.execute("""
        SELECT id_session, id_guichet FROM SessionGuichet
        WHERE id_guichetier = %s AND statut = 'ouverte'
    """, (current_user.id_utilisateur,))
    session_row = cursor.fetchone()
    if not session_row:
        cursor.close()
        return jsonify({'erreur': 'Aucune session ouverte pour ce guichet'}), 400

    cursor.execute("""
        SELECT id_ticket, numero FROM Ticket
        WHERE id_guichet = %s AND statut = 'en_attente'
        ORDER BY numero ASC
        LIMIT 1
    """, (session_row['id_guichet'],))
    ticket = cursor.fetchone()
    if not ticket:
        cursor.close()
        return jsonify({'message': 'Aucun ticket en attente'}), 200

    cursor.execute("""
        UPDATE Ticket
        SET statut = 'en_cours', heure_appel = %s
        WHERE id_ticket = %s
    """, (datetime.now(), ticket['id_ticket']))
    db.commit()
    cursor.close()

    return jsonify({'numero_appele': ticket['numero'], 'statut': 'en_cours'})


# -------------------------------------------------------
# UC4 — Clôturer un passage
# -------------------------------------------------------
@guichetier_bp.route('/cloturer/<int:id_ticket>', methods=['POST'])
@login_required
@guichetier_required
def cloturer_passage(id_ticket):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT statut FROM Ticket WHERE id_ticket = %s", (id_ticket,))
    ticket = cursor.fetchone()
    if not ticket:
        cursor.close()
        return jsonify({'erreur': 'Ticket introuvable'}), 404
    if ticket['statut'] != 'en_cours':
        cursor.close()
        return jsonify({'erreur': "Ce ticket n'est pas en cours"}), 400

    observation = (request.json or {}).get('observation', '')
    cursor.execute("""
        UPDATE Ticket
        SET statut = 'traite', heure_cloture = %s, observation = %s
        WHERE id_ticket = %s
    """, (datetime.now(), observation, id_ticket))
    db.commit()
    cursor.close()

    return jsonify({'message': 'Passage clôturé', 'statut': 'traite'})


# -------------------------------------------------------
# Affichage file en cours (écran public, UC2 temps réel)
# -------------------------------------------------------
@guichetier_bp.route('/file-en-cours', methods=['GET'])
def file_en_cours():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT numero, id_guichet FROM Ticket WHERE statut = 'en_cours'
    """)
    tickets = cursor.fetchall()
    cursor.close()
    return jsonify(tickets)


# -------------------------------------------------------
# État du guichet courant — pour le dashboard de Ndeye Maguette
# (file d'attente + ticket en cours, sans exposer les id_ticket au JS)
# -------------------------------------------------------
@guichetier_bp.route('/etat', methods=['GET'])
@login_required
@guichetier_required
def etat_guichet():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT id_guichet FROM SessionGuichet
        WHERE id_guichetier = %s AND statut = 'ouverte'
    """, (current_user.id_utilisateur,))
    session_row = cursor.fetchone()
    id_guichet = session_row['id_guichet'] if session_row else None

    file_attente = []
    ticket_en_cours = None

    if id_guichet:
        cursor.execute("""
            SELECT id_ticket, numero FROM Ticket
            WHERE id_guichet = %s AND statut = 'en_attente'
            ORDER BY numero ASC
        """, (id_guichet,))
        file_attente = cursor.fetchall()

        cursor.execute("""
            SELECT id_ticket, numero FROM Ticket
            WHERE id_guichet = %s AND statut = 'en_cours'
            LIMIT 1
        """, (id_guichet,))
        ticket_en_cours = cursor.fetchone()

    cursor.close()
    return jsonify({
        'session_ouverte': session_row is not None,
        'file_attente': file_attente,
        'ticket_en_cours': ticket_en_cours,
    })


# -------------------------------------------------------
# UC4 (variante) — Terminer le ticket en cours du guichet courant
# sans avoir à connaître son id_ticket côté client (pour dashboard.html)
# -------------------------------------------------------
@guichetier_bp.route('/terminer', methods=['POST'])
@login_required
@guichetier_required
def terminer_ticket_courant():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT id_guichet FROM SessionGuichet
        WHERE id_guichetier = %s AND statut = 'ouverte'
    """, (current_user.id_utilisateur,))
    session_row = cursor.fetchone()
    if not session_row:
        cursor.close()
        return jsonify({'erreur': 'Aucune session ouverte'}), 400

    cursor.execute("""
        SELECT id_ticket FROM Ticket
        WHERE id_guichet = %s AND statut = 'en_cours'
        LIMIT 1
    """, (session_row['id_guichet'],))
    ticket = cursor.fetchone()
    if not ticket:
        cursor.close()
        return jsonify({'erreur': 'Aucun ticket en cours'}), 400

    cursor.execute("""
        UPDATE Ticket
        SET statut = 'traite', heure_cloture = %s
        WHERE id_ticket = %s
    """, (datetime.now(), ticket['id_ticket']))
    db.commit()
    cursor.close()

    return jsonify({'message': 'Ticket terminé'})
